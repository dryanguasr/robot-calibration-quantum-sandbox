"""Campaña reproducible de identificación y diseño de experimentos."""

from datetime import datetime, timezone
from hashlib import sha256
from importlib.metadata import PackageNotFoundError, version
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
from tempfile import NamedTemporaryFile
from time import perf_counter
from uuid import uuid4

import numpy as np

from .identification import run_identification
from .selection import run_selection
from .solvers import Qubo, solve


REALIZATIONS = {"smoke": 1, "pilot": 5, "full": 30}
FIRST_SEED = 20261


def write_json(path, value):
    """Publica un JSON válido mediante reemplazo atómico en el mismo directorio."""
    payload = json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2)
    with NamedTemporaryFile("w", dir=path.parent, encoding="utf-8", delete=False) as stream:
        temp = Path(stream.name)
        stream.write(payload + "\n")
    temp.replace(path)


def environment():
    packages = {}
    for package in ("numpy", "scipy", "matplotlib", "qiskit", "qiskit-aer", "pennylane"):
        try:
            packages[package] = version(package)
        except PackageNotFoundError:
            packages[package] = None
    try:
        commit = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], stderr=subprocess.DEVNULL, text=True
        ).strip()
    except (FileNotFoundError, subprocess.CalledProcessError):
        commit = None
    cpu = platform.processor() or platform.machine()
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.exists():
        for line in cpuinfo.read_text().splitlines():
            if line.startswith("model name"):
                cpu = line.partition(":")[2].strip()
                break
    ram = None
    if hasattr(os, "sysconf"):
        ram = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    source_dir = Path(__file__).resolve().parents[1]
    sources = {
        str(path.relative_to(source_dir)): sha256(path.read_bytes()).hexdigest()
        for package in ("quantum", "simulation") for path in sorted((source_dir / package).glob("*.py"))
    }
    return {
        "packages": packages, "platform": platform.platform(), "cpu": cpu,
        "logical_cpus": os.cpu_count(), "system_ram_bytes": ram,
        "python": sys.version.split()[0], "executable": sys.executable,
        "git_head": commit, "source_sha256": sources, "numerical_threads": {
            name: os.environ.get(name) for name in
            ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS")
        },
    }


def dataset_record(observed):
    split = np.asarray(observed["split"])
    group = np.asarray(observed["group"])
    groups = {str(part): set(group[split == part].tolist()) for part in np.unique(split)}
    required = {"train", "validation", "test"}
    if set(groups) != required or sum(map(len, groups.values())) != len(set.union(*groups.values())):
        raise ValueError("Las trayectorias deben estar separadas en train/validation/test.")
    digest = sha256()
    for key in ("q_enc", "T_measured", "group", "split"):
        data = np.asarray(observed[key])
        digest.update(f"{key} {data.dtype} {data.shape}\n".encode())
        if data.dtype.kind in "OUS":
            digest.update(json.dumps(data.tolist(), ensure_ascii=False).encode())
        else:
            digest.update(np.ascontiguousarray(data).tobytes())
    return {"observed_sha256": digest.hexdigest(), "groups": {
        name: sorted(items) for name, items in groups.items()
    }, "rows": {name: int(np.sum(split == name)) for name in groups}}


def evaluation_truth(observed, truth):
    """Expone solo las poses físicas de test al código de métricas."""
    test = np.asarray(observed["split"]) == "test"
    poses = np.asarray(truth["T_true"])
    held_out = np.full(poses.shape, np.nan)
    held_out[test] = poses[test]
    return {"T_true": held_out}


def qaoa_depth_study(selection, seed, profile):
    """Repite la misma instancia y semilla; elige la primera k por protocolo."""
    case = selection["instances"][0]
    qubo = Qubo(**case["qubo"])
    n, k = case["n"], case["k"]
    # Referencia independiente: probabilidad por extracción uniforme, incluidos empates.
    bits = (np.arange(2**n)[:, None] >> np.arange(n)) & 1
    energies = qubo.energy(bits)
    feasible = bits.sum(axis=1) == k
    scale = abs(qubo.constant) + np.abs(qubo.matrix).sum() + np.abs(qubo.linear).sum()
    tolerance = 64 * np.finfo(float).eps * max(scale, 1e-300)
    optima = feasible & (np.abs(energies - case["exact_energy"]) <= tolerance)
    uniform_optimal = float(optima.mean())
    if not optima.any():
        raise ValueError("La energía de referencia no corresponde a un óptimo factible.")
    records = []
    depths = (1,) if profile == "smoke" else (1, 2, 3)
    shots_list = (128,) if profile == "smoke" else (128, 512)
    for depth in depths:
        for shots in shots_list:
            result = solve(
                qubo, "qaoa", seed=seed, budget=32, shots=shots, depth=depth,
                optimizer="COBYLA", feasible_k=k, exact_energy=case["exact_energy"],
            )
            records.append({
                "seed": seed, "n": n, "k": k, "p": depth, "shots": shots,
                "uniform_probability_optimal": uniform_optimal,
                "uniform_probability_feasible": float(feasible.mean()),
                "uniform_probability_any_optimum": float(1. - (1. - uniform_optimal)**shots),
                "uniform_feasible_probability_any_optimum": float(
                    1. - (1. - optima.sum() / feasible.sum())**shots
                ),
                "optimal_feasible_strings": int(optima.sum()),
                "energy": result.energy, "bits": result.bits.tolist(), **result.metrics,
            })
    return records


def run(profile="pilot", out=Path("results/quantum")):
    """Comparte un dataset L2 por semilla y escribe resultados en el directorio indicado."""
    from robot_testbed.simulation import fk, make_dataset
    from .summary import summarize, make_figure

    start = perf_counter()
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    seeds = list(range(FIRST_SEED, FIRST_SEED + REALIZATIONS[profile]))
    metadata = {
        "run_id": str(uuid4()), "started_utc": datetime.now(timezone.utc).isoformat(),
        "profile": profile, "seeds": seeds, "severity": "L2", **environment(),
    }
    a1, a2, depths, datasets = [], [], [], []
    for seed in seeds:
        before = perf_counter()
        observed, truth = make_dataset(seed, profile="L2")
        preparation_s = perf_counter() - before
        held_out = evaluation_truth(observed, truth)
        test = np.asarray(observed["split"]) == "test"
        physical_bytes = np.ascontiguousarray(held_out["T_true"][test]).tobytes()
        datasets.append({
            "seed": seed, "generation_s": preparation_s, **dataset_record(observed),
            "test_physical_sha256": sha256(physical_bytes).hexdigest(),
        })
        a1.extend(run_identification(seed, observed, fk, profile=profile, truth=held_out))
        selection = run_selection(observed, fk, seed, profile=profile, truth=held_out)
        a2.append(selection)
        if seed == seeds[0]:
            depths = qaoa_depth_study(selection, seed, profile)
        print(f"Semilla {seed} completada ({perf_counter()-before:.2f} s)", flush=True)
    summary = summarize(a1, a2)
    make_figure(a1, a2, out / "pilot_comparison.png")
    for filename, data in (
        ("a1_identification.json", a1), ("a2_selection.json", a2),
        ("qaoa_depth.json", depths), ("summary.json", summary),
    ):
        write_json(out / filename, data)
    metadata.update(datasets=datasets, elapsed_s=perf_counter()-start,
                    ended_utc=datetime.now(timezone.utc).isoformat())
    write_json(out / "manifest.json", metadata)
    return summary
