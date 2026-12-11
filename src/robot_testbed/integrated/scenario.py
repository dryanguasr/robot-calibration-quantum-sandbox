"""Métricas de pose y escenario virtual común a las políticas de actualización."""

import hashlib
from pathlib import Path

import numpy as np


def trajectory(seed, simulation_dir=None):
    from robot_testbed.calibration.__main__ import split_indices, training_digest
    from robot_testbed.simulation import fk, make_dataset

    dataset = None if simulation_dir is None else Path(simulation_dir) / "datasets" / str(seed) / "observed.npz"
    if dataset is not None and dataset.is_file():
        with np.load(dataset, allow_pickle=False) as stored:
            observed = {key: stored[key] for key in stored.files}
        if not np.all(observed["seed"] == seed) or not np.all(observed["profile"] == "L2"):
            raise ValueError(f"El dataset guardado no pertenece al escenario L2-{seed}.")
        source = "stored_npz"
    else:
        observed, _ = make_dataset(seed, profile="L2")
        source = "regenerated"
    split = np.asarray(observed["split"]).astype(str)
    groups = np.asarray(observed["group"])
    test_groups = np.unique(groups[split == "test"])
    if not len(test_groups) or np.intersect1d(test_groups, groups[split != "test"]).size:
        raise ValueError("Se requieren trayectorias de prueba independientes.")
    group = test_groups[0]
    keep = (groups == group) & (split == "test")
    q = np.asarray(observed["q_cmd"][keep], dtype=float)
    if len(q) < 2 or q.shape[1:] != (6,) or len(set(observed["robot_id"][keep])) != 1:
        raise ValueError("Trayectoria de prueba insuficiente o incompatible.")
    return {
        "q": q,
        "target": np.stack([fk(row) for row in q]),
        "group": str(group),
        "sha256": hashlib.sha256(q.astype("<f8").tobytes()).hexdigest(),
        "robot_id": str(observed["robot_id"][keep][0]),
        "source": source,
        "observed_training_sha256": training_digest(observed, split_indices(observed)["train"]),
    }


def altered_offsets(offsets):
    """Cambio en rango para la prueba de integridad de un artefacto sintético."""
    changed = np.asarray(offsets, dtype=float).copy()
    changed[0] += -0.025 if changed[0] > 0 else 0.025
    return changed


def pose_errors(actual, target):
    actual = np.asarray(actual)
    target = np.asarray(target)
    if actual.shape != target.shape or actual.ndim != 3 or actual.shape[1:] != (4, 4):
        raise ValueError("Se esperan dos series de poses homogéneas del mismo tamaño.")
    position = np.linalg.norm(actual[:, :3, 3] - target[:, :3, 3], axis=1)
    cos_angle = (np.einsum("nij,nij->n", actual[:, :3, :3], target[:, :3, :3]) - 1) / 2
    angle = np.arccos(np.clip(cos_angle, -1.0, 1.0))
    return {
        "position_rmse_mm": float(1000 * np.mean(position**2) ** 0.5),
        "position_p95_mm": float(1000 * np.percentile(position, 95)),
        "orientation_rmse_deg": float(np.rad2deg(np.mean(angle**2) ** 0.5)),
    }


def physical_metrics(seed, path, offsets):
    from robot_testbed.simulation import evaluate_commands

    commands = path["q"] - np.asarray(offsets)
    actual = evaluate_commands(seed, commands, profile="L2")
    return pose_errors(actual, path["target"])


def timed_targets(path, ticks):
    """Segmento suave entre dos poses contiguas de prueba con movimiento."""
    q = path["q"]
    steps = np.flatnonzero(np.linalg.norm(np.diff(q, axis=0), axis=1) > 1e-5)
    if not len(steps):
        raise ValueError("La trayectoria de prueba elegida es estacionaria.")
    i = steps[0]
    u = np.linspace(0, 1, ticks)[:, None]
    return q[i] + (3 * u**2 - 2 * u**3) * (q[i+1] - q[i])


def dynamic_metrics(seed, delivered, desired, hz):
    from robot_testbed.simulation.kinematics import fk, make_geometry
    from robot_testbed.simulation.model import scenario_for
    from robot_testbed.simulation.plant import simulate_commands

    scenario = scenario_for("L2")
    state = simulate_commands(seed, delivered, scenario.transmission, dynamic=True,
                              dt=1 / hz, load=0.3)
    actual = fk(state["q_true"], make_geometry(seed, scenario.geometry))
    metrics = pose_errors(actual, fk(desired))
    metrics["joint_tracking_rmse_deg"] = float(np.rad2deg(np.mean((state["q_true"] - desired)**2)**.5))
    return metrics
