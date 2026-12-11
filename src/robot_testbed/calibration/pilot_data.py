"""Carga y verifica los datasets L2 archivados por el simulador."""

import hashlib
from io import BytesIO
import json
from pathlib import Path

import numpy as np


class PilotData:
    """Fuente de datos con la misma interfaz que el generador del simulador."""

    def __init__(self, simulation_dir):
        self.directory = Path(simulation_dir)
        payload = (self.directory / "manifest.json").read_bytes()
        manifest = json.loads(payload)
        if manifest.get("status") != "completed" or not manifest.get("run_id"):
            raise ValueError("Se requiere el manifiesto de una campaña de simulación completada")
        self.run_id = manifest["run_id"]
        self.manifest_sha256 = hashlib.sha256(payload).hexdigest()
        records = manifest["datasets"]
        self.datasets = {entry["seed"]: entry for entry in records}
        if len(self.datasets) != len(records):
            raise ValueError("El manifiesto contiene semillas de dataset duplicadas")
        self.consulted = {}

    @property
    def provenance(self):
        return {
            "kind": "archived_simulation",
            "simulation_dir": str(self.directory),
            "run_id": self.run_id,
            "manifest_sha256": self.manifest_sha256,
            "datasets": [self.consulted[seed] for seed in sorted(self.consulted)],
        }

    def __call__(self, seed, profile="L2"):
        if seed not in self.datasets or profile != "L2":
            raise ValueError(f"No se archivó el dataset de la semilla {seed} para {profile}")
        record = self.datasets[seed]
        if record["profile"] != profile:
            raise ValueError(f"Perfil de dataset inesperado para la semilla {seed}")
        folder = f"datasets/{seed}"
        paths = (f"{folder}/observed.npz", f"{folder}/evaluation/truth.npz")
        hashes = record["sha256"]
        observed, truth = (self._load(path, hashes.get(path)) for path in paths)
        n = record["samples"]
        shapes = {"q_cmd": (n, 6), "q_enc": (n, 6), "T_measured": (n, 4, 4),
                  "group": (n,), "split": (n,), "seed": (n,), "profile": (n,)}
        truth_shapes = {"q_true": (n, 6), "T_true": (n, 4, 4)}
        if (n < 1 or not self._aligned(observed, shapes, n)
                or not self._aligned(truth, truth_shapes, n)):
            raise ValueError(f"Datos observados y verdad sin alinear para la semilla {seed}")
        if not (np.all(observed["seed"] == seed) and np.all(observed["profile"] == profile)):
            raise ValueError(f"La semilla o el perfil del dataset no coincide para {seed}")
        self.consulted[seed] = {"seed": seed, "profile": profile, "samples": n,
                                "sha256": {path: hashes[path] for path in paths}}
        return observed, truth

    def _load(self, path, expected_hash):
        if expected_hash is None:
            raise ValueError(f"El manifiesto no registra la huella del archivo {path}")
        payload = (self.directory / path).read_bytes()
        if hashlib.sha256(payload).hexdigest() != expected_hash:
            raise ValueError(f"La huella SHA-256 no coincide para {path}")
        with np.load(BytesIO(payload), allow_pickle=False) as arrays:
            return {name: arrays[name] for name in arrays.files}

    @staticmethod
    def _aligned(arrays, shapes, n):
        return (all(name in arrays and arrays[name].shape == shape for name, shape in shapes.items())
                and all(values.shape[:1] == (n,) for values in arrays.values()))
