"""Run the classical benchmark against grouped trajectories of independent robots."""

import argparse
import hashlib
import json
import os
import platform
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

import numpy as np
import scipy

from .model import (
    ANGLE_SCALE_RAD, METHODS, OFFSET_LIMIT_RAD, POSITION_SCALE_M,
    OffsetProblem, fit_offsets, metrics, observability, predict,
)
from .design import evaluate_designs
from .replay import execute_trajectory, replay_compensation


def split_indices(observed, max_per_split=96, *, full_test=False):
    groups = np.asarray(observed["group"])
    split = np.asarray(observed["split"])
    if set(np.unique(split)) != {"train", "validation", "test"}:
        raise ValueError("Expected train, validation and test trajectories")
    if any(len(np.unique(split[groups == g])) != 1 for g in np.unique(groups)):
        raise ValueError("A trajectory crosses dataset partitions")
    if "q_cmd" in observed:
        configurations = {name: {tuple(row) for row in observed["q_cmd"][split == name]}
                          for name in ("train", "validation", "test")}
        if any(configurations[a] & configurations[b] for a, b in (("train", "test"), ("train", "validation"),
                                                                   ("validation", "test"))):
            raise ValueError("An identical commanded pose crosses dataset partitions")
    finite = np.isfinite(observed["q_enc"]).all(axis=1) & np.isfinite(observed["T_measured"]).all(axis=(1, 2))
    indices = {}
    for name in ("train", "validation", "test"):
        rows = np.flatnonzero((split == name) & finite)
        if len(rows) == 0:
            raise ValueError(f"Empty usable partition: {name}")
        if name == "test" and full_test:
            indices[name] = rows
        else:
            indices[name] = rows[np.linspace(0, len(rows) - 1, min(max_per_split, len(rows)), dtype=int)]
    return indices


def training_digest(observed, rows):
    digest = hashlib.sha256()
    for key in ("q_enc", "T_measured", "pose_covariance"):
        if key not in observed:
            continue
        digest.update(key.encode("ascii"))
        digest.update(np.ascontiguousarray(observed[key][rows], dtype="<f8").tobytes())
    return digest.hexdigest()


def repeatability(observed, truth):
    distances = []
    clusters = 0
    test = observed["split"] == "test"
    for group in np.unique(observed["group"][test]):
        rows = np.flatnonzero(test & (observed["group"] == group))
        _, inverse, counts = np.unique(observed["q_cmd"][rows], axis=0, return_inverse=True, return_counts=True)
        for joint_configuration in np.flatnonzero(counts >= 2):
            positions = truth["T_true"][rows[inverse == joint_configuration], :3, 3]
            distances.extend(np.linalg.norm(positions - positions.mean(axis=0), axis=1) * 1000)
            clusters += 1
    return {"repeated_configurations": clusters, "total_visits": len(distances),
            "rms_radius_mm": float(np.mean(np.square(distances))**.5) if distances else None}


def run_seed(seed, profile, fk, make_dataset, execute, trajectories):
    observed, truth = make_dataset(seed, profile="L2")
    indices = split_indices(observed, full_test=True)
    train, val, test = (indices[s] for s in ("train", "validation", "test"))
    q, measured = observed["q_enc"], observed["T_measured"]
    start = perf_counter()
    covariance = observed.get("pose_covariance")
    problem = OffsetProblem(fk, q[train], measured[train], covariance[train] if covariance is not None else None)
    prep_s = perf_counter() - start
    diagnostic = observability(problem)
    if diagnostic["rank"] != 6:
        raise ValueError(f"All six offsets are not identifiable on training trajectories for seed {seed}")
    groups = observed["group"]
    test_members = {group: test[groups[test] == group] for group in np.unique(groups[test])}
    if set(test_members) != {path.group for path in trajectories}:
        raise ValueError("The test design and archived observation groups differ")
    replay_design = {}
    for path in trajectories:
        members = test_members[path.group]
        samples = observed["sample_index"][members]
        if (np.any(samples < 0) or np.any(samples >= len(path.commands))
                or not np.array_equal(observed["q_cmd"][members], path.commands[samples])):
            raise ValueError(f"The test commands differ from the replay design in {path.group}")
        replay_design[path.group] = {
            "family": path.family, "dynamic": path.dynamic, "dt_s": path.dt, "load_kg": path.load,
            "n_commands": len(path.commands), "observed_sample_indices": samples.tolist(),
        }
    physical_test = truth["T_true"][test]
    test_groups = groups[test]
    test_modes = observed["mode"][test]
    estimates = []
    for method in METHODS:
        fit = fit_offsets(problem, method, seed)
        validation_poses = predict(fk, q[val], fit.offsets)
        start = perf_counter()
        predictions = predict(fk, q[test], fit.offsets)
        inference_s = perf_counter() - start
        compensation, compensation_groups, compensation_modes = replay_compensation(
            seed, fit.offsets, trajectories, fk, execute)
        estimates.append({
            "method": method, "offsets_rad": fit.offsets.tolist(),
            "fit_time_s": fit.duration_s, "residual_calls": fit.calls,
            "converged": fit.converged, "stop": fit.status, "starts": fit.starts,
            "validation_measured": metrics(validation_poses, measured[val]),
            "test_physical": metrics(predictions, physical_test),
            "test_physical_by_trajectory": {
                group: metrics(predictions[test_groups == group], physical_test[test_groups == group])
                for group in test_members
            },
            "test_physical_by_mode": {
                mode: metrics(predictions[test_modes == mode], physical_test[test_modes == mode])
                for mode in np.unique(test_modes)
            },
            "inference_time_s": inference_s, "compensation_physical": compensation,
            "compensation_physical_by_trajectory": compensation_groups,
            "compensation_physical_by_mode": compensation_modes,
        })
    sensitivity = []
    for case, sample in (("half_training", train[::2]), ("added_outliers", train)):
        readings = measured[sample].copy()
        if case == "added_outliers":
            readings[::10, 0, 3] += .010
        changed = OffsetProblem(fk, q[sample], readings, covariance[sample] if covariance is not None else None)
        for method in ("trf", "soft_l1"):
            alternate = fit_offsets(changed, method, seed)
            sensitivity.append({
                "case": case, "method": method, "n_train": len(sample),
                "test_physical": metrics(predict(fk, q[test], alternate.offsets), truth["T_true"][test]),
                "converged": alternate.converged,
            })
    return {
        "seed": seed, "profile": profile, "robot_profile": "L2", "prepare_time_s": prep_s,
        "training_sha256": training_digest(observed, train), "observability": diagnostic,
        "rows": {s: a.tolist() for s, a in indices.items()},
        "compensation_design": replay_design,
        "groups": {s: np.unique(groups[ix]).tolist() for s, ix in indices.items()},
        "estimates": estimates, "training_sensitivity": sensitivity,
        "metrology_covariance_used": covariance is not None,
        "repeatability_at_matching_test_commands": repeatability(observed, truth),
        "pose_selection": evaluate_designs(fk, observed, train, test, truth["T_true"][test], seed),
    }


def summary(runs):
    keys = ("position_rmse_mm", "orientation_rmse_deg")
    data = {}
    for method in METHODS:
        results = [next(e for e in run["estimates"] if e["method"] == method) for run in runs]
        row = {}
        for split in ("test_physical", "compensation_physical"):
            for key in keys:
                row[f"{split}_{key}"] = describe([e[split][key] for e in results])
            by_mode = f"{split}_by_mode"
            row[by_mode] = {
                mode: {key: describe([e[by_mode][mode][key] for e in results]) for key in keys}
                for mode in results[0][by_mode]
            }
        row["total_converged"] = sum(e["converged"] for e in results)
        data[method] = row
    improvement = [
        run["estimates"][0]["test_physical"]["position_rmse_mm"]
        - next(e for e in run["estimates"] if e["method"] == "soft_l1")["test_physical"]["position_rmse_mm"]
        for run in runs
    ]
    rng = np.random.default_rng(90103)
    reps = rng.choice(improvement, (5000, len(improvement)), replace=True).mean(axis=1)
    compensation_improvements = {}
    for mode in ("all", *runs[0]["estimates"][0]["compensation_physical_by_mode"]):
        values = []
        for run in runs:
            nominal, robust = (next(e for e in run["estimates"] if e["method"] == method)
                               for method in ("nominal", "soft_l1"))
            def compensation_error(estimate):
                if mode == "all":
                    return estimate["compensation_physical"]["position_rmse_mm"]
                return estimate["compensation_physical_by_mode"][mode]["position_rmse_mm"]

            values.append(compensation_error(nominal) - compensation_error(robust))
        resamples = rng.choice(values, (5000, len(values)), replace=True).mean(axis=1)
        compensation_improvements[mode] = {
            "nominal_minus_soft_l1_rmse_mm": values,
            "mean_mm": float(np.mean(values)),
            "bootstrap_95pct_mean_mm": np.percentile(resamples, [2.5, 97.5]).tolist() if len(values) > 1 else None,
        }
    return {
        "methods": data, "paired_nominal_minus_soft_l1_rmse_mm": improvement,
        "paired_mean_mm": float(np.mean(improvement)),
        "bootstrap_95pct_mean_mm": np.percentile(reps, [2.5, 97.5]).tolist() if len(improvement) > 1 else None,
        "compensation_improvement_by_mode": compensation_improvements,
    }


def describe(values):
    return {
        "mean": float(np.mean(values)), "sd": float(np.std(values, ddof=1)) if len(values) > 1 else None,
        "median": float(np.median(values)), "quartiles": np.percentile(values, [25, 75]).tolist(),
    }


def make_figure(runs, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, 3, figsize=(11, 3.8))
    for ax, mode, title in zip(axes, (None, "quasistatic", "dynamic"),
                               ("Predicción en prueba", "Compensación asentada", "Compensación dinámica")):
        for run in runs:
            by_name = {
                e["method"]: (e["test_physical"] if mode is None else e["compensation_physical_by_mode"][mode])
                ["position_rmse_mm"]
                for e in run["estimates"]
            }
            ax.plot([0, 1], [by_name["nominal"], by_name["soft_l1"]], "o-",
                    alpha=.72, label=str(run["seed"]))
        ax.set_xticks([0, 1], ["Nominal", "Soft-L1"])
        ax.set_title(title)
        ax.grid(axis="y", alpha=.25)
    axes[0].set_ylabel("RMSE de posición (mm)")
    if len(runs) <= 5:
        axes[-1].legend(title="Semilla", fontsize="small")
    fig.tight_layout()
    fig.savefig(path, dpi=140)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=["smoke", "pilot", "full"], default="pilot")
    parser.add_argument("--out", type=Path, default=Path("results/calibration"))
    parser.add_argument("--simulation-dir", type=Path, help="Read archived L2 data and verify SHA-256 hashes")
    args = parser.parse_args()
    from robot_testbed.simulation import fk, make_dataset
    from robot_testbed.simulation.trajectories import trajectory_plan

    if args.simulation_dir is not None:
        from .pilot_data import PilotData

        make_dataset = PilotData(args.simulation_dir)
    trajectories = tuple(path for path in trajectory_plan() if path.split == "test")

    args.out.mkdir(parents=True, exist_ok=True)
    count = {"smoke": 1, "pilot": 5, "full": 30}[args.profile]
    started = datetime.now(timezone.utc).isoformat()
    start = perf_counter()
    runs = []
    for seed in range(20261, 20261 + count):
        runs.append(run_seed(seed, args.profile, fk, make_dataset, execute_trajectory, trajectories))
    offsets = {str(r["seed"]): next(e for e in r["estimates"] if e["method"] == "soft_l1")["offsets_rad"]
               for r in runs}
    for name, value in (("offsets.json", offsets), ("runs.json", runs), ("summary.json", summary(runs))):
        (args.out / name).write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    make_figure(runs, args.out / "comparison.png")
    try:
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True, stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.CalledProcessError):
        commit = None
    host = {"platform": platform.platform(), "processor": platform.processor(), "visible_cpus": os.cpu_count()}
    if platform.system() == "Linux":
        import resource
        host["process_peak_rss_bytes"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024
        host["ram_bytes"] = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
        cpu_info = Path("/proc/cpuinfo").read_text().splitlines()
        host["processor"] = next((s.partition(":")[2].strip() for s in cpu_info if s.startswith("model name")), host["processor"])
    metadata = {
        "started_utc": started, "elapsed_s": perf_counter() - start, "git_base": commit,
        "source_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                          for p in Path(__file__).parent.glob("*.py")},
        "python": platform.python_version(), "numpy": np.__version__, "scipy": scipy.__version__,
        **host, "profile": args.profile,
        "seeds": [r["seed"] for r in runs], "position_scale_m": POSITION_SCALE_M,
        "angle_scale_rad": ANGLE_SCALE_RAD, "trf_limit_rad": OFFSET_LIMIT_RAD,
        "selection": "fixed_soft_l1",
        "dataset_source": getattr(make_dataset, "provenance", {"type": "simulation"}),
        "prediction": "all_valid_test_observations",
        "compensation": "complete_test_trajectories_original_mode_cadence_payload",
    }
    (args.out / "manifest.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    print(f"{len(runs)} robots, {len(METHODS)} methods; outputs in {args.out}")


if __name__ == "__main__":
    main()
