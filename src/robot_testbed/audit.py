"""Contraste de los datos efectivamente consumidos en las campañas de cada rama."""

import hashlib
import json

import numpy as np

from .calibration.__main__ import training_digest
from .quantum.campaign import dataset_record
from .reporting import fingerprint


def audit(root):
    def read(path):
        return json.loads((root / path).read_text(encoding="utf-8"))

    def by_seed(records):
        grouped = {row["seed"]: row for row in records}
        if len(grouped) != len(records):
            raise ValueError("Hay identificadores de robot duplicados")
        return grouped

    seeds = read("simulation/manifest.json")["seeds"]
    calibration = by_seed(read("calibration/runs.json"))
    optimization = by_seed(read("quantum/manifest.json")["datasets"])
    integrated = by_seed(read("integrated/runs.json"))
    security_seeds = read("security/run.json")["seeds"]
    same_seeds = (set(seeds) == set(calibration) == set(optimization) == set(integrated)
                  == set(security_seeds))
    expected_files = read("integrated/manifest.json")["calibration_input_sha256"]
    calibration_files = {name: fingerprint(root / "calibration" / name) == expected_files[name]
                         for name in ("offsets.json", "runs.json")}
    records = []
    for seed in seeds:
        if any(seed not in part for part in (calibration, optimization, integrated)):
            records.append({"seed": seed, "passed": False, "message": "Falta una rama"})
            continue
        fit, design, replay = calibration[seed], optimization[seed], integrated[seed]
        path = root / "simulation" / "datasets" / str(seed) / "observed.npz"
        with np.load(path, allow_pickle=False) as data:
            rows = np.asarray(fit["rows"]["train"], dtype=int)
            test = (data["split"] == "test") & (data["group"] == replay["test_group"])
            commands = np.ascontiguousarray(data["q_cmd"][test], dtype="<f8")
            sample_digest = hashlib.sha256(commands.tobytes()).hexdigest()
            train_hash = training_digest(data, rows)
            checks = {
                "fit_and_signed_train_hash": train_hash == fit["training_sha256"] == replay["training_sha256"],
                "train_rows_belong_to_train": bool(len(rows) and np.all(data["split"][rows] == "train")),
                "quantum_observations_and_groups": dataset_record(data)["observed_sha256"] == design["observed_sha256"],
                "replay_test_commands": bool(len(commands)) and sample_digest == replay["trajectory_sha256"],
            }
        records.append({"seed": seed, "passed": all(checks.values()), "checks": checks})
    return {"passed": bool(records) and same_seeds and all(calibration_files.values())
            and all(r["passed"] for r in records), "same_seeds": same_seeds,
            "integrated_calibration_inputs": calibration_files, "robots": records}
