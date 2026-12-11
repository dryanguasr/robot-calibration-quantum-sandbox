"""Ejecuta las primitivas, el canal TCP/TLS y las pruebas de actualizaciones."""

import argparse
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import os
from pathlib import Path
import platform
import subprocess
import sys
import time
from uuid import uuid4

from .primitives import run_primitives
from .scenarios import run_artifacts, run_channel_updates, seeds, write_json
from .transport import run_transport


def _commit():
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=Path(__file__).parent,
                                       text=True, stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def _memory():
    try:
        import psutil
        return psutil.virtual_memory().total
    except ImportError:
        if hasattr(os, "sysconf"):
            return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
        return None


def _cpu_model():
    if sys.platform == "win32":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
                return winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
        except OSError:
            pass
    elif sys.platform.startswith("linux"):
        try:
            for line in Path("/proc/cpuinfo").read_text().splitlines():
                if line.startswith("model name"):
                    return line.partition(":")[2].strip()
        except OSError:
            pass
    return platform.processor()


def run(profile, out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    root = Path(__file__).resolve().parent
    digest = hashlib.sha256()
    measured_sources = sorted(p for p in root.glob("*.py") if p.name != "figures.py")
    for path in measured_sources:
        digest.update(path.name.encode() + b"\0" + path.read_bytes())
    manifest = dict(
        run_id=str(uuid4()), profile=profile, started_utc=datetime.now(timezone.utc).isoformat(),
        status="running", seeds=list(seeds(profile)), git_commit=_commit(),
        security_source_sha256=digest.hexdigest(), measured_files=[p.name for p in measured_sources],
        python=sys.version, executable=sys.executable,
        os=platform.platform(), processor=_cpu_model(), logical_cpus=os.cpu_count(),
        ram_bytes=_memory(), command=[sys.executable, "-m", "robot_testbed.security", "--profile", profile,
                                     "--out", str(out)], storage="SQLite local con synchronous=FULL",
        dependencies={},
    )
    for name in ("numpy", "scipy", "matplotlib", "psutil"):
        try:
            manifest["dependencies"][name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            pass
    manifest_path = out / "run.json"
    write_json(manifest_path, manifest)
    start = time.perf_counter()
    try:
        primitives = run_primitives(profile, out)
        transport = run_transport(profile, out)
        artifacts = run_artifacts(profile, out)
        updates = run_channel_updates(profile, out, transport)
        errors = (sum(batch["failures"] for batch in primitives["batches"]) + len(primitives["warmup_errors"])
                  + sum(error["stage"] != "setup" for error in transport["errors"])
                  + artifacts["unexpected"] + updates["failed"])
        blocked = (bool(primitives["unavailable"]) or bool(artifacts["blocked"])
                   or any(e["stage"] == "setup" for e in transport["errors"]) or updates["blocked"] > 0)
        manifest.update(status="failed" if errors else ("partial" if blocked else "passed"),
                        primitive_algorithms=len(primitives["sizes"]), transport_groups=list(transport["summary"]),
                        artifact_cases=artifacts["cases"], unexpected=errors, channel_updates=updates)
    except Exception as exc:
        manifest.update(status="failed", error=f"{type(exc).__name__}: {exc}")
        raise
    finally:
        manifest.update(elapsed_s=time.perf_counter() - start, finished_utc=datetime.now(timezone.utc).isoformat())
        write_json(manifest_path, manifest)
    return manifest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=("smoke", "pilot", "full"), default="smoke")
    parser.add_argument("--out", type=Path, default=Path("results/security"))
    args = parser.parse_args(argv)
    result = run(args.profile, args.out)
    print(f"{result['status']} — {result['primitive_algorithms']} algoritmos, "
          f"{result['artifact_cases']} decisiones. {args.out / 'run.json'}")
    return int(result["status"] == "failed")


if __name__ == "__main__":
    raise SystemExit(main())
