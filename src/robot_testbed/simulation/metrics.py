"""Errores del simulador e incertidumbre entre realizaciones independientes."""

from collections import defaultdict

import numpy as np
from scipy.spatial.transform import Rotation

from .kinematics import fk


BOOTSTRAP_SEED = 20261
BOOTSTRAP_RESAMPLES = 5000
REFERENCE_PROFILE = "L1"
MODES = ("quasistatic", "dynamic")


def _position_errors(pose, physical):
    return 1000 * np.linalg.norm(pose[:, :3, 3] - physical[:, :3, 3], axis=1)


def _orientation_errors(pose, physical):
    if not len(pose):
        return np.empty(0)
    relative = pose[:, :3, :3] @ physical[:, :3, :3].swapaxes(-1, -2)
    return np.rad2deg(Rotation.from_matrix(relative).magnitude())


def _error_summary(prefix, position_mm, orientation_deg):
    stats = {}
    for quantity, unit, values in (
        ("position", "mm", position_mm),
        ("orientation", "deg", orientation_deg),
    ):
        stats[f"{prefix}_{quantity}_rmse_{unit}"] = (
            float(np.sqrt(np.mean(values**2))) if len(values) else None
        )
        stats[f"{prefix}_{quantity}_p95_{unit}"] = (
            float(np.percentile(values, 95)) if len(values) else None
        )
    return stats


def summarize_run(seed, profile, observed, truth):
    """Resume una realización y severidad con escalares serializables a JSON.

    El seguimiento compara FK(q_cmd) con T_true en todas las filas físicas.
    La predicción compara FK(q_enc) con T_true donde el encoder es válido.
    El error metrológico, que incluye sesgo y cuantización si se configuran,
    compara T_measured con T_true donde el instrumento reporta cada magnitud.
    """
    physical = truth["T_true"]
    commanded = observed["T_nominal"]
    if not np.isfinite(physical).all() or not np.isfinite(commanded).all():
        raise ValueError("Se requieren poses físicas y comandadas finitas.")

    q_enc = observed["q_enc"]
    encoder_mask = observed["encoder_valid"] & np.isfinite(q_enc).all(axis=1)
    measured = observed["T_measured"]
    metrology_mask = observed["metrology_valid"] & np.isfinite(measured[:, :3, 3]).all(axis=1)
    orientation_mask = (
        observed.get("orientation_valid", metrology_mask)
        & metrology_mask
        & np.isfinite(measured[:, :3, :3]).all(axis=(1, 2))
    )
    row = {
        "seed": int(seed), "profile": profile, "n_raw": len(physical),
        "n_valid": int(np.count_nonzero(observed["valid"])),
        "n_encoder_valid": int(np.count_nonzero(encoder_mask)),
        "n_metrology_valid": int(np.count_nonzero(metrology_mask)),
        "n_orientation_valid": int(np.count_nonzero(orientation_mask)),
    }

    tracking_mm = _position_errors(commanded, physical)
    tracking_deg = _orientation_errors(commanded, physical)
    row.update(_error_summary("tracking", tracking_mm, tracking_deg))
    for mode in MODES:
        mask = observed["mode"] == mode
        row[f"n_{mode}"] = int(np.count_nonzero(mask))
        row.update(_error_summary(f"tracking_{mode}", tracking_mm[mask], tracking_deg[mask]))

    predicted = fk(q_enc[encoder_mask])
    row.update(_error_summary(
        "nominal_encoder",
        _position_errors(predicted, physical[encoder_mask]),
        _orientation_errors(predicted, physical[encoder_mask]),
    ))
    row.update(_error_summary(
        "metrology",
        _position_errors(measured[metrology_mask], physical[metrology_mask]),
        _orientation_errors(measured[orientation_mask], physical[orientation_mask]),
    ))
    return row


def _describe(values):
    sample = np.asarray(values, dtype=float)
    n = len(sample)
    if not n:
        return dict.fromkeys(("mean", "sd", "median", "q25", "q75", "iqr", "bootstrap_mean_ci95")) | {"n": 0}
    q25, median, q75 = np.percentile(sample, [25, 50, 75]).tolist()
    interval = None
    if n > 1:
        resampled = np.random.default_rng(BOOTSTRAP_SEED).choice(
            sample, size=(BOOTSTRAP_RESAMPLES, n), replace=True
        )
        interval = np.percentile(resampled.mean(axis=1), [2.5, 97.5]).tolist()
    return {
        "n": n, "mean": float(sample.mean()), "sd": float(sample.std(ddof=1)) if n > 1 else None,
        "median": median, "q25": q25, "q75": q75, "iqr": q75 - q25,
        "bootstrap_mean_ci95": interval,
    }


def summarize_levels(rows):
    """Agrega por severidad con peso igual por semilla y deltas pareados frente a L1.

    Cada fila del resultado identifica una métrica y su perfil. Para los deltas
    físicos, se resta el valor de L1 al del perfil actual dentro de cada semilla.
    El IC percentil del promedio se estima por remuestreo de robots completos.
    """
    by_profile = defaultdict(dict)
    metrics = set()
    for row in rows:
        profile, seed = row["profile"], row["seed"]
        if seed in by_profile[profile]:
            raise ValueError(f"Realización duplicada: {profile}, semilla {seed}.")
        by_profile[profile][seed] = row
        metrics.update(row.keys() - {"profile", "seed"})

    reference = by_profile.get(REFERENCE_PROFILE, {})
    summaries = []
    for profile, robots in sorted(by_profile.items()):
        available_seeds = sorted(robots)
        for metric in sorted(metrics):
            values = [robots[seed][metric] for seed in available_seeds if robots[seed].get(metric) is not None]
            summaries.append({
                "profile": profile, "metric": metric, "reference_profile": None,
                "paired_seeds": None, **_describe(values),
            })
            if profile == REFERENCE_PROFILE or not metric.startswith("tracking_"):
                continue
            paired_seeds = [
                seed for seed in available_seeds
                if robots[seed].get(metric) is not None and reference.get(seed, {}).get(metric) is not None
            ]
            if paired_seeds:
                deltas = [robots[seed][metric] - reference[seed][metric] for seed in paired_seeds]
                summaries.append({
                    "profile": profile, "metric": metric, "reference_profile": REFERENCE_PROFILE,
                    "paired_seeds": paired_seeds, **_describe(deltas),
                })
    return summaries
