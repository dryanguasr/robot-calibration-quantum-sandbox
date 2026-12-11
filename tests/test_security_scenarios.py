"""Recorre el CLI y contrasta las decisiones publicadas con el estado activo."""

import csv
import json
import os
from pathlib import Path
import subprocess
import sys


def _read_csv(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def test_security_cli_smoke_preserves_state_and_uses_available_channels(tmp_path):
    out = tmp_path / "evidence"
    src = Path(__file__).resolve().parents[1] / "src"
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(src), env.get("PYTHONPATH")]))
    run = subprocess.run(
        [sys.executable, "-m", "robot_testbed.security", "--profile", "smoke", "--out", str(out)],
        cwd=tmp_path, env=env, capture_output=True, text=True, timeout=120,
    )
    assert run.returncode == 0, run.stdout + run.stderr

    summary = json.loads((out / "artifacts.json").read_text(encoding="utf-8"))
    events = _read_csv(out / "artifact_events.csv")
    assert summary["seeds"] == [20261] and summary["unexpected"] == 0
    assert summary["cases"] == len(events)
    assert {r["seed"] for r in events} <= {"20261"}
    algorithms = {r["algorithm"] for r in events}
    unavailable = set()
    for item in summary["blocked"]:
        assert item["reason"]
        unavailable.update(item["algorithms"] if "algorithms" in item else [item["algorithm"]])
    assert algorithms.isdisjoint(unavailable)
    assert algorithms | unavailable == {"Ed25519", "ML-DSA-65"}
    for algorithm in algorithms:
        version, digest = 0, None
        rows = [r for r in events if r["algorithm"] == algorithm]
        assert {"changed_after_signing", "rollback_after_restart", "valid_initial", "valid_next"} <= {
            r["case"] for r in rows
        }
        for row in rows:
            assert row["check_passed"] == "True" and row["reason"] == row["expected_reason"]
            if row["case"] in ("valid_initial", "valid_next"):
                assert row["accepted"] == "True" and row["state_preserved"] == "False"
                assert int(row["active_version"]) == version + 1
                assert len(row["active_sha256"]) == 64 and row["active_sha256"] != digest
                version, digest = version + 1, row["active_sha256"]
            else:
                assert row["accepted"] == "False" and row["state_preserved"] == "True"
                assert int(row["active_version"]) == version and row["active_sha256"] == digest
        assert version == 2

    groups = json.loads((out / "transport.json").read_text(encoding="utf-8"))["summary"]
    treatments = {
        "S1": ("X25519", "Ed25519"),
        "S2": ("X25519MLKEM768", "Ed25519"),
        "S3": ("X25519", "ML-DSA-65"),
        "S4": ("X25519MLKEM768", "ML-DSA-65"),
    }
    updates = _read_csv(out / "channel_updates.csv")
    assert sorted(row["treatment"] for row in updates) == ["S0", *treatments]
    for row in updates:
        name = row["treatment"]
        if name == "S0":
            assert row["outcome"] == "observed_only"
            continue
        group, algorithm = treatments[name]
        if group not in groups or algorithm in unavailable:
            assert row["outcome"] == "blocked", row
        else:
            assert row["outcome"] == "applied", row
            for field in ("valid_accepted", "modified_rejected", "state_preserved"):
                assert row[field] == "True", row
