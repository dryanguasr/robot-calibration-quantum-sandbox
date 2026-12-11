"""Puntos de entrada del banco y registro de campañas locales."""

import argparse
from datetime import datetime, timezone
from importlib import metadata
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
from time import perf_counter
from uuid import uuid4


STAGES = ("simulation", "calibration", "quantum", "security", "integrated")
PROFILES = ("smoke", "pilot", "full")


def save_json(path, record):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    temporary.write_text(json.dumps(record, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
                         encoding="utf-8")
    temporary.replace(path)


def git_value(*args):
    try:
        result = subprocess.run(["git", *args], capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return None
    return result.stdout.strip()


def environment():
    versions = {}
    for name in ("numpy", "scipy", "matplotlib", "pytest", "cryptography", "qiskit",
                 "qiskit-aer", "pennylane"):
        try:
            versions[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            continue
    cpu = platform.processor() or platform.machine()
    ram = None
    if Path("/proc/cpuinfo").exists():
        cpu = next((s.partition(":")[2].strip() for s in
                    Path("/proc/cpuinfo").read_text().splitlines() if s.startswith("model name")), cpu)
    if Path("/proc/meminfo").exists():
        ram = int(Path("/proc/meminfo").read_text().splitlines()[0].split()[1]) * 1024
    status = git_value("status", "--porcelain")
    return {"os": platform.platform(), "python": sys.version, "cpu": cpu, "ram_bytes": ram,
            "packages": versions, "commit": git_value("rev-parse", "HEAD"),
            "working_tree_dirty": bool(status) if status is not None else None}


def export_dataset(seed, severity, out):
    import numpy as np
    from .simulation import make_dataset

    observed, truth = make_dataset(seed, severity)
    for name, data in (("observed", observed), ("evaluation/truth", truth)):
        arrays = {key: np.asarray(value) for key, value in data.items()}
        if any(value.dtype.hasobject for value in arrays.values()):
            raise ValueError("La exportación requiere arrays sin objetos de Python")
        path = out / f"{name}.npz"
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(path, **arrays)
    save_json(out / "dataset.json", {"seed": seed, "severity": severity,
              "n_samples": len(observed["q_enc"]), "units": {"length": "m", "angle": "rad"},
              "observed": "observed.npz", "truth_for_evaluation": "evaluation/truth.npz"})


def validate(out):
    import numpy as np
    from .simulation import fk, make_dataset
    from .simulation.validation import validate_simulator

    kinematics = validate_simulator()
    observed, truth = make_dataset(20261, "L0")
    nominal = np.stack([fk(q) for q in observed["q_enc"]])
    difference = np.max(np.abs(nominal - truth["T_true"]))
    groups = {split: set(observed["group"][observed["split"] == split])
              for split in ("train", "validation", "test")}
    disjoint = (all(groups.values()) and groups["train"].isdisjoint(groups["validation"])
                and groups["train"].isdisjoint(groups["test"])
                and groups["validation"].isdisjoint(groups["test"]))
    passed = bool(np.isfinite(difference) and difference < 1e-9 and disjoint)
    report = {"passed": passed, "profile": "L0", "seed": 20261, "kinematics": kinematics,
              "max_abs_pose_matrix_error": float(difference), "groups_disjoint": disjoint,
              "groups_per_split": {key: len(value) for key, value in groups.items()}}
    save_json(out / "validation.json", report)
    print(json.dumps(report, ensure_ascii=False))
    return 0 if passed else 1


def run_stage(name, profile, out, calibration_dir=None):
    python = os.getenv(f"ROBOT_TESTBED_{name.upper()}_PYTHON", sys.executable)
    command = [python, "-m", f"robot_testbed.{name}", "--profile", profile, "--out", str(out)]
    if name == "integrated" and calibration_dir is not None:
        command.extend(["--calibration-dir", str(calibration_dir)])
    started = perf_counter()
    try:
        status = subprocess.run(command, check=False).returncode
        message = None
    except OSError as exc:
        status, message = 1, str(exc)
    return {"command": command, "exit_code": status, "error": message,
            "wall_time_s": perf_counter() - started}


def report(root):
    from .reporting import write_report

    path = write_report(root)
    print(path)


def campaign(profile, root):
    # A unique default path also keeps independent campaigns from sharing timing logs.
    root.mkdir(parents=True, exist_ok=True)
    occupied = [name for name in (*STAGES, "campaign.json") if (root / name).exists()]
    if occupied:
        raise ValueError(f"Este directorio ya contiene resultados ({', '.join(occupied)}). "
                         "Elige otra carpeta con --out para preservar las ejecuciones previas.")
    started = perf_counter()
    manifest = {"id": uuid4().hex, "started_utc": datetime.now(timezone.utc).isoformat(),
                "profile": profile, "environment": environment(), "stages": {}}
    save_json(root / "campaign.json", manifest)
    prerequisites = {"calibration": ("simulation",), "quantum": ("simulation",),
                     "integrated": ("calibration", "security")}
    for stage in STAGES:
        failed = [other for other in prerequisites.get(stage, ())
                  if manifest["stages"][other]["exit_code"] != 0]
        if failed:
            entry = {"exit_code": None, "error": "Faltan etapas requeridas: " + ", ".join(failed)}
        else:
            print(f"Ejecutando {stage} ({profile})", flush=True)
            entry = run_stage(stage, profile, root / stage, root / "calibration")
        manifest["stages"][stage] = entry
        save_json(root / "campaign.json", manifest)
    complete = all(entry["exit_code"] == 0 for entry in manifest["stages"].values())
    if complete:
        from .audit import audit
        checks = audit(root)
        save_json(root / "audit.json", checks)
        manifest["data_verified"] = checks["passed"]
        manifest["security_status"] = json.loads((root / "security/run.json").read_text(encoding="utf-8"))["status"]
        complete = checks["passed"] and manifest["security_status"] == "passed"
    manifest["wall_time_s"] = perf_counter() - started
    manifest["finished_utc"] = datetime.now(timezone.utc).isoformat()
    save_json(root / "campaign.json", manifest)
    report(root)
    return int(not complete)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Banco experimental de calibración robótica 6R")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("run", *STAGES):
        sub = commands.add_parser(name)
        sub.add_argument("--profile", choices=PROFILES, default="smoke")
        sub.add_argument("--out", type=Path)
        if name == "integrated":
            sub.add_argument("--calibration-dir", type=Path)
    sub = commands.add_parser("validate", help="Comprobar el caso ideal y las particiones")
    sub.add_argument("--out", type=Path, default=Path("runs/validation"))
    sub = commands.add_parser("dataset", help="Exportar observaciones y verdad por separado")
    sub.add_argument("--seed", type=int, default=20261)
    sub.add_argument("--severity", choices=("L0", "L1", "L2", "L3", "L4"), default="L2")
    sub.add_argument("--out", type=Path, required=True)
    sub = commands.add_parser("report", help="Generar un índice de las mediciones guardadas")
    sub.add_argument("--out", type=Path, required=True, help="Directorio con resultados")
    sub = commands.add_parser("audit", help="Verificar que los pilotos usaron los mismos datos")
    sub.add_argument("--out", type=Path, required=True, help="Directorio con los pilotos conjuntos")
    args = parser.parse_args(argv)
    if args.command == "dataset":
        export_dataset(args.seed, args.severity, args.out)
    elif args.command == "validate":
        return validate(args.out)
    elif args.command == "report":
        report(args.out)
    elif args.command == "audit":
        from .audit import audit
        record = audit(args.out)
        save_json(args.out / "audit.json", record)
        print(f"{sum(r['passed'] for r in record['robots'])}/{len(record['robots'])} robots verificados")
        return int(not record["passed"])
    else:
        out = args.out or Path("runs") / f"{args.command}-{args.profile}-{uuid4().hex[:8]}"
        if args.command == "run":
            return campaign(args.profile, out)
        return run_stage(args.command, args.profile, out, getattr(args, "calibration_dir", None))["exit_code"]
    return 0
