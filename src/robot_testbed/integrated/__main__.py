"""Compara el replay del mismo robot bajo firmas Ed25519 y ML-DSA-65."""

import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

import numpy as np

from robot_testbed.security.native import BackendUnavailable, CryptoBackend

from .protection import prepare_receiver
from .scenario import altered_offsets, dynamic_metrics, physical_metrics, timed_targets, trajectory
from .timing import paced_replay

ALGORITHMS = ("Ed25519", "ML-DSA-65")


def calibrated_inputs(directory, seeds):
    offsets = json.loads((directory / "offsets.json").read_text(encoding="utf-8"))
    runs = json.loads((directory / "runs.json").read_text(encoding="utf-8"))
    records = {r["seed"]: r for r in runs}
    selected = {}
    for seed in seeds:
        if str(seed) not in offsets or seed not in records:
            raise ValueError(f"Falta calibración de la semilla {seed} en {directory}")
        run = records[seed]
        estimate = next(r for r in run["estimates"] if r["method"] == "soft_l1")
        values = np.asarray(offsets[str(seed)], dtype=float)
        if (not estimate["converged"] or values.shape != (6,) or not np.isfinite(values).all()
                or not np.array_equal(values, estimate["offsets_rad"])):
            raise ValueError(f"La calibración almacenada no concuerda con el ajuste soft_l1: {seed}")
        selected[seed] = values.tolist(), run["training_sha256"]
    return selected


def treatments(seed, config, backend, params, path):
    offsets, dataset_hash = params
    desired = timed_targets(path, config["ticks"])
    # El orden de las condiciones cambia por robot para reducir sesgo por orden de ejecución.
    algorithms = list(np.random.default_rng(seed).permutation(["idle", *ALGORITHMS]))
    rows = []
    for algorithm in algorithms:
        with tempfile.TemporaryDirectory(prefix="robot-integrated-") as directory:
            store = None
            if algorithm == "idle":
                active = offsets
                def verify():
                    return []
            else:
                try:
                    store, verify = prepare_receiver(Path(directory), backend, str(algorithm),
                                                      seed, offsets, dataset_hash, path["robot_id"])
                except BackendUnavailable as exc:
                    rows.append({"algorithm": str(algorithm), "blocked": str(exc)})
                    continue
                active = store.current()["offsets_rad"]
            timed, delivered = paced_replay(desired - active, config, verify, seed)
            if store and (store.current()["version"] != 2 or store.current()["offsets_rad"] != active):
                raise RuntimeError("La última calibración válida no se conservó.")
            rows.append({
                "algorithm": str(algorithm), "timing": timed,
                "active_offsets_rad": active, "dynamic": dynamic_metrics(
                    seed, delivered, desired, config["control_hz"]),
                "quasistatic": physical_metrics(seed, path, active),
            })
    return rows


def summarize(runs):
    contrasts = []
    for run in runs:
        for setting in run["settings"]:
            pair = {row["algorithm"]: row for row in setting["rows"] if "blocked" not in row}
            if not all(name in pair for name in ALGORITHMS):
                continue
            classic, pq = (pair[name] for name in ALGORITHMS)
            def apply_ms(row):
                return next(event["apply_ms"] for event in row["timing"]["management"]
                            if event["fixture"] == "renewal")
            contrasts.append({
                "seed": run["seed"], "link": setting["config"]["link"],
                "apply_delta_ms": apply_ms(pq) - apply_ms(classic),
                "p95_lag_delta_ms": pq["timing"]["wake_lag_p95_ms"] - classic["timing"]["wake_lag_p95_ms"],
                "missed_delta": pq["timing"]["deadlines_missed"] - classic["timing"]["deadlines_missed"],
                "dynamic_position_delta_mm": pq["dynamic"]["position_rmse_mm"] - classic["dynamic"]["position_rmse_mm"],
            })
    aggregate = {}
    for link in sorted({c["link"] for c in contrasts}):
        by_link = [c for c in contrasts if c["link"] == link]
        aggregate[link] = {}
        for field in ("apply_delta_ms", "p95_lag_delta_ms", "missed_delta", "dynamic_position_delta_mm"):
            values = np.array([c[field] for c in by_link])
            sampled = np.random.default_rng(20261).choice(values, size=(2000, len(values)), replace=True)
            aggregate[link][field] = {"mean": float(values.mean()),
                "median": float(np.median(values)),
                "bootstrap_mean_95": None if len(values) == 1 else np.percentile(
                    sampled.mean(axis=1), [2.5, 97.5]).tolist()}
    return {"robots": len(runs), "paired_contrasts_pq_minus_classic": contrasts, "by_link": aggregate}


def run(args):
    n = {"smoke": 1, "pilot": 5, "full": 30}[args.profile]
    ticks = {"smoke": 24, "pilot": 50, "full": 150}[args.profile]
    seeds = list(range(20261, 20261 + n))
    configs = [dict(link="local", packet_bytes=96, bandwidth_kbps=10000, latency_ms=0.2, jitter_ms=0.1)]
    if args.profile != "smoke":
        configs.append(dict(link="limited", packet_bytes=1024, bandwidth_kbps=512, latency_ms=3, jitter_ms=1))
    for cfg in configs:
        cfg.update(ticks=ticks, control_hz=args.control_hz, telemetry_hz=args.telemetry_hz)
    offsets = calibrated_inputs(args.calibration_dir, seeds)
    simulation_dir = args.simulation_dir or args.calibration_dir.parent / "simulation"
    backend = CryptoBackend()
    start_utc = datetime.now(timezone.utc).isoformat()
    start = perf_counter()
    runs = []
    for seed in seeds:
        path = trajectory(seed, simulation_dir)
        fitted, training_hash = offsets[seed]
        train_matches = path["observed_training_sha256"] == training_hash
        if path["source"] == "stored_npz" and not train_matches:
            raise ValueError(f"Las observaciones guardadas no coinciden con el entrenamiento del robot {seed}.")
        changed = altered_offsets(fitted)
        runs.append({"seed": seed, "robot_id": path["robot_id"], "test_group": path["group"], "trajectory_sha256": path["sha256"],
            "training_sha256": training_hash, "trajectory_source": path["source"],
            "observed_training_sha256": path["observed_training_sha256"],
            "training_hash_matches": train_matches, "quasistatic_points": len(path["q"]),
            "counterfactual_quasistatic": {
                "nominal": physical_metrics(seed, path, np.zeros(6)),
                "calibrated": physical_metrics(seed, path, fitted),
                "changed_offline": physical_metrics(seed, path, changed)},
            "settings": [{"config": cfg, "rows": treatments(seed, cfg, backend, offsets[seed], path)}
                         for cfg in configs]})
    try:
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True,
                                         stderr=subprocess.DEVNULL).strip()
    except (subprocess.CalledProcessError, OSError):
        commit = None
    meta = {"profile": args.profile, "seeds": seeds, "start_utc": start_utc,
            "elapsed_s": perf_counter() - start, "python": sys.version, "platform": platform.platform(),
            "processor": platform.processor(), "cpus": os.cpu_count(), "numpy": np.__version__,
            "openssl": backend.version, "git_base": commit, "configs": configs,
            "source_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                              for p in sorted(Path(__file__).parent.glob("*.py"))},
            "calibration_input_sha256": {name: hashlib.sha256((args.calibration_dir / name).read_bytes()).hexdigest()
                                         for name in ("offsets.json", "runs.json")}}
    args.out.mkdir(parents=True, exist_ok=True)
    for name, value in (("manifest", meta), ("runs", runs), ("summary", summarize(runs))):
        (args.out / f"{name}.json").write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"{len(runs)} robots y {len(configs)} condiciones de enlace en {args.out}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=("smoke", "pilot", "full"), default="pilot")
    parser.add_argument("--out", type=Path, default=Path("results/integrated"))
    parser.add_argument("--calibration-dir", type=Path, default=Path("results/calibration"))
    parser.add_argument("--simulation-dir", type=Path, help="Carpeta de simulación que contiene datasets/<semilla>/observed.npz")
    parser.add_argument("--control-hz", type=float, default=100.0)
    parser.add_argument("--telemetry-hz", type=float, default=25.0)
    args = parser.parse_args()
    if not (np.isfinite(args.control_hz) and 0 < args.telemetry_hz <= args.control_hz):
        parser.error("Las frecuencias deben ser positivas, con telemetría hasta la frecuencia del control.")
    run(args)


if __name__ == "__main__":
    main()
