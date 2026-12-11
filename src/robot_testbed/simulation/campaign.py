"""Campaña pareada de cinco niveles. Solo se archivan los datasets completos L2."""

from dataclasses import asdict
from datetime import datetime, timezone
import csv
from pathlib import Path
from time import perf_counter
from uuid import uuid4
import warnings

import numpy as np

from ..cli import environment, save_json
from ..reporting import fingerprint
from .datasets import collect_dataset, valid_rows
from .kinematics import GeometryNoise, JOINT_LIMITS, NOMINAL
from .metrics import BOOTSTRAP_RESAMPLES, BOOTSTRAP_SEED, summarize_levels, summarize_run
from .model import SCENARIOS
from .plant import PlantConfig
from .sensors import BENCH_ENCODER, DYNAMIC_ENCODER, OPTICAL_METROLOGY
from .sensitivity import isolated_sensitivity
from .trajectories import DESIGN_SEED, trajectory_plan


def _write_dataset(out, seed, observed, truth):
    folder = out / "datasets" / str(seed)
    (folder / "evaluation").mkdir(parents=True, exist_ok=True)
    paths = (folder / "observed.npz", folder / "evaluation" / "truth.npz")
    for path, arrays in zip(paths, (observed, truth)):
        np.savez_compressed(path, **arrays)
    return {
        "seed": seed, "profile": "L2",
        "sha256": {path.relative_to(out).as_posix(): fingerprint(path) for path in paths},
        "samples": len(observed["q_enc"]),
        "by_split": {split: int(np.sum(observed["split"] == split))
                     for split in ("train", "validation", "test")},
    }


def _configuration():
    return {
        "design_seed": DESIGN_SEED,
        "scenarios": {key: asdict(value) for key, value in SCENARIOS.items()},
        "nominal_geometry": {key: value.tolist() for key, value in vars(NOMINAL).items()},
        "joint_limits_rad": JOINT_LIMITS.tolist(), "geometry_noise": asdict(GeometryNoise()),
        "plant_config": asdict(PlantConfig()), "encoder_config": asdict(BENCH_ENCODER),
        "dynamic_encoder_latency_s": DYNAMIC_ENCODER.latency_s,
        "dynamic_encoder_jitter_s": DYNAMIC_ENCODER.jitter_s,
        "bootstrap_resamples": BOOTSTRAP_RESAMPLES, "bootstrap_seed": BOOTSTRAP_SEED,
        "metrology_config": asdict(OPTICAL_METROLOGY),
        "trajectories": [{"group": t.group, "split": t.split, "family": t.family, "dt_s": t.dt,
                          "load_kg": t.load, "dynamic": t.dynamic, "n": len(t.commands)}
                         for t in trajectory_plan()],
        "units": {"length": "m", "angle": "rad", "time": "s", "mass": "kg", "temperature": "K"},
        "observation_policy": "encoder_valid & metrology_valid, pose completa",
    }


def run_campaign(profile, out, robots=None):
    sizes = {"smoke": 1, "pilot": 5, "full": 30}
    if robots is not None and (profile != "full" or robots < sizes["full"]):
        raise ValueError("--robots solo se admite en full con un mínimo de 30.")
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    seeds = list(range(20261, 20261 + (robots or sizes[profile])))
    started = perf_counter()
    source_dir = Path(__file__).parent
    manifest = {
        "run_id": uuid4().hex, "started_utc": datetime.now(timezone.utc).isoformat(),
        "profile": profile, "seeds": seeds, "environment": environment(),
        "module_sha256": {p.name: fingerprint(p) for p in sorted(source_dir.glob("*.py"))},
        "configuration": _configuration(), "datasets": [], "warnings": [], "status": "running",
    }
    save_json(out / "manifest.json", manifest)
    rows = []
    try:
        with warnings.catch_warnings(record=True) as messages:
            warnings.simplefilter("once")
            for seed in seeds:
                for level in SCENARIOS:
                    observed, truth = collect_dataset(seed, level)
                    rows.append(summarize_run(seed, level, observed, truth))
                    if level == "L2":
                        aligned = valid_rows(observed, truth)
                        manifest["datasets"].append(_write_dataset(out, seed, *aligned))
                        if seed == seeds[0]:
                            from .figures import make_figures

                            make_figures(out, *aligned)
                print(f"Robot {seed}: cinco severidades evaluadas.", flush=True)
            with (out / "metrics.csv").open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
            save_json(out / "summary.json", summarize_levels(rows))
            save_json(out / "backlash_sensitivity.json", isolated_sensitivity(seeds))
            manifest["warnings"] = sorted({f"{w.category.__name__}: {w.message}" for w in messages})
        manifest["status"] = "completed"
    except Exception as exc:
        manifest.update(status="failed", error=f"{type(exc).__name__}: {exc}")
        raise
    finally:
        manifest["wall_time_s"] = perf_counter() - started
        save_json(out / "manifest.json", manifest)
