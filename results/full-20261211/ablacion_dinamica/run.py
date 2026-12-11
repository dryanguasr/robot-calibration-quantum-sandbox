"""Retira por separado dos mecanismos de la planta L2 en las trayectorias de prueba."""

from dataclasses import asdict, replace
from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import platform
from time import perf_counter

import numpy as np
import scipy

from robot_testbed.calibration.model import metrics
from robot_testbed.simulation.kinematics import fk, make_geometry
from robot_testbed.simulation.plant import PlantConfig, simulate_commands


BOOTSTRAP_SEED = 20411
BOOTSTRAP_DRAWS = 10000
METHODS = ("nominal", "soft_l1")
MODEL_FACTORS = ("base_l2", "sin_retardo_orden", "sin_holgura")
METRICS = ("position_rmse_mm", "orientation_rmse_deg")
LABELS = {
    "base_l2": "L2 original",
    "sin_retardo_orden": "Sin retardo de la orden",
    "sin_holgura": "Sin holgura",
}


def read_json(path):
    payload = path.read_bytes()
    return json.loads(payload), sha256(payload).hexdigest()


def archived_commands(simulation, manifest, runs):
    """Reconstruye las secuencias completas con el índice de muestra de cada NPZ."""
    paths = {
        item["group"]: item for item in manifest["configuration"]["trajectories"]
        if item["dynamic"] and item["split"] == "test"
    }
    commands = {group: np.full((path["n"], 6), np.nan) for group, path in paths.items()}
    for dataset in manifest["datasets"]:
        seed = dataset["seed"]
        path = f"datasets/{seed}/observed.npz"
        payload = (simulation / path).read_bytes()
        if sha256(payload).hexdigest() != dataset["sha256"][path]:
            raise ValueError(f"Huella incorrecta en {path}")
        with np.load(BytesIO(payload), allow_pickle=False) as observed:
            for group, planned in paths.items():
                members = (observed["group"] == group) & (observed["split"] == "test")
                indices = observed["sample_index"][members]
                samples = observed["q_cmd"][members]
                design = runs[seed]["compensation_design"][group]
                if (indices.tolist() != design["observed_sample_indices"]
                        or design["n_commands"] != planned["n"]
                        or design["dt_s"] != planned["dt_s"] or design["load_kg"] != planned["load_kg"]):
                    raise ValueError(f"El diseño del replay original difiere en {seed}/{group}")
                repeats = np.isfinite(commands[group][indices, 0])
                if not np.array_equal(commands[group][indices[repeats]], samples[repeats]):
                    raise ValueError(f"Consignas discordantes para {seed}/{group}")
                commands[group][indices] = samples
    if not commands or any(not np.isfinite(q).all() for q in commands.values()):
        raise ValueError("Los NPZ deben aportar todas las consignas del diseño dinámico común")
    return paths, commands


def replay(seed, offsets, geometry, severity, paths, commands, targets, config):
    reached = {}
    for group, path in paths.items():
        state = simulate_commands(seed, commands[group] - offsets, severity, dynamic=True,
                                  dt=path["dt_s"], load=path["load_kg"], config=config)
        reached[group] = fk(state["q_true"], geometry)
    return {
        "all_dynamic": metrics(np.concatenate(list(reached.values())),
                               np.concatenate(list(targets.values()))),
        **{group: metrics(poses, targets[group]) for group, poses in reached.items()},
    }


def analyze(rows, groups):
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    draws = rng.integers(0, len(rows), size=(BOOTSTRAP_DRAWS, len(rows)))

    def summary(samples):
        x = np.asarray(samples)
        boot = np.mean(x[draws], axis=1)
        return {
            "mean": float(np.mean(x)), "median": float(np.median(x)),
            "sd": float(np.std(x, ddof=1)),
            "bootstrap_mean_ci95": np.percentile(boot, [2.5, 97.5]).tolist(),
        }

    def values(group, option, method, measure):
        return np.asarray([row["treatments"][option][method][group][measure] for row in rows])

    output = {}
    for group in groups:
        output[group] = {}
        for option in MODEL_FACTORS:
            measures = {}
            for measure in METRICS:
                nominal = values(group, option, "nominal", measure)
                fitted = values(group, option, "soft_l1", measure)
                baseline = {m: values(group, "base_l2", m, measure) for m in METHODS}
                measures[measure] = {
                    "nominal": summary(nominal), "soft_l1": summary(fitted),
                    "benefit_soft_l1": summary(nominal - fitted),
                    "benefit_ablation_nominal": summary(baseline["nominal"] - nominal),
                    "benefit_ablation_soft_l1": summary(baseline["soft_l1"] - fitted),
                }
            output[group][option] = measures
    return output


def write_report(directory, data):
    def decimal(value):
        return f"{value:.3f}".replace(".", ",")

    def estimate(record):
        bounds = " a ".join(decimal(v) for v in record["bootstrap_mean_ci95"])
        return f"{decimal(record['mean'])} [{bounds}]"

    n = len(data["rows"])
    rmse = "position_rmse_mm"
    lines = [
        "# Ablación diagnóstica de movimiento",
        "",
        f"Se reprodujeron las dos trayectorias dinámicas de prueba de los {n} robots L2 "
        "con los offsets originales soft-L1 y con offsets nulos. Las órdenes completas "
        "se reconstruyeron mediante los índices de las observaciones archivadas. La misma "
        "semilla, carga y cadencia se aplicaron a cada par. El protocolo fijó los tratamientos "
        "antes de calcular las métricas de prueba.",
        "",
        "Cada ablación pone a cero una sola entrada de PlantConfig. La referencia usa 7 ms "
        "de retardo nominal de la orden y 6 mrad de ancho nominal de holgura antes del factor "
        "por articulación. El retardo de realimentación de 2 ms se conserva. Los cambios de "
        "estado mecánico pueden repercutir en términos acoplados que usan ese estado.",
        "",
        "| Planta | RMSE nominal (mm) | RMSE soft-L1 (mm) | Mejora soft-L1 (mm) | "
        "Mejora por ablación con soft-L1 (mm) |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for option, result in data["summary"]["all_dynamic"].items():
        values = result[rmse]
        ablation = "—" if option == "base_l2" else estimate(values["benefit_ablation_soft_l1"])
        lines.append(
            f"| {LABELS[option]} | {decimal(values['nominal']['mean'])} "
            f"| {decimal(values['soft_l1']['mean'])} | {estimate(values['benefit_soft_l1'])} "
            f"| {ablation} |"
        )
    lines.extend([
        "",
        "Una diferencia positiva indica menor RMSE. Los intervalos del 95 % remuestrean "
        "10.000 conjuntos de robots emparejados. Los fotogramas de cada trayectoria "
        "se mantienen juntos.",
        "",
        "| Trayectoria | L2 original (mm) | Sin retardo (mm) | Sin holgura (mm) |",
        "| --- | ---: | ---: | ---: |",
    ])
    for group, options in data["summary"].items():
        if group != "all_dynamic":
            row = [decimal(options[key][rmse]["soft_l1"]["mean"]) for key in MODEL_FACTORS]
            lines.append(f"| `{group}` | " + " | ".join(row) + " |")
    lines.extend([
        "",
        "Los contrastes estiman efectos de una intervención dentro de este simulador. "
        "Conservar los offsets aísla la evaluación y evita adaptar el ajuste a la prueba. "
        "Los dos efectos pueden interactuar. El error residual recoge la dinámica, la "
        "geometría y la carga bajo el mismo diseño de consignas. La frecuencia natural "
        "del servo quedó en 20 rad/s. Un barrido de esa entrada modificaría simultáneamente "
        "las ganancias proporcional, derivativa e integral y requiere un protocolo aparte.",
        "",
        "El JSON conserva las métricas por robot y trayectoria, la configuración y los intervalos. "
        "Se cotejó cada condición base con las métricas originales de calibración para "
        "comprobar que la reconstrucción reprodujera el mismo replay. [Datos y trazabilidad](results.json)",
        "",
        "Para reproducir desde la raíz del proyecto:",
        "",
        "```sh",
        "env PYTHONPATH=src OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 "
        "python3 runs/full-20261211/ablacion_dinamica/run.py",
        "```",
    ])
    (directory / "resultado.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    started = perf_counter()
    directory = Path(__file__).resolve().parent
    campaign = directory.parent
    simulation = campaign / "simulation"
    calibration = campaign / "calibration"
    manifest, simulation_hash = read_json(simulation / "manifest.json")
    saved_runs, runs_hash = read_json(calibration / "runs.json")
    saved_offsets, offsets_hash = read_json(calibration / "offsets.json")
    runs = {item["seed"]: item for item in saved_runs}
    seeds = sorted(runs)
    if (len(seeds) != len(saved_runs) or seeds != list(range(20261, 20291))
            or seeds != sorted(record["seed"] for record in manifest["datasets"])):
        raise ValueError("La ablación requiere las 30 realizaciones canónicas archivadas")
    paths, commands = archived_commands(simulation, manifest, runs)
    targets = {group: fk(commands[group]) for group in paths}
    config = PlantConfig(**manifest["configuration"]["plant_config"])
    variants = {
        "base_l2": config,
        "sin_retardo_orden": replace(config, drive_delay_s=0.0),
        "sin_holgura": replace(config, backlash_rad=0.0),
    }
    severity = manifest["configuration"]["scenarios"]["L2"]
    rows = []
    for seed in seeds:
        geometry = make_geometry(seed, severity["geometry"])
        stored = {item["method"]: item for item in runs[seed]["estimates"]}
        offsets = {"nominal": np.zeros(6), "soft_l1": np.asarray(saved_offsets[str(seed)])}
        for method in METHODS:
            if not np.array_equal(offsets[method], stored[method]["offsets_rad"]):
                raise ValueError(f"Offsets discordantes con el ajuste {seed}/{method}")
        treatments = {
            option: {
                method: replay(seed, offsets[method], geometry, severity["transmission"],
                               paths, commands, targets, variant)
                for method in METHODS
            }
            for option, variant in variants.items()
        }
        for method in METHODS:
            by_group = {"all_dynamic": stored[method]["compensation_physical_by_mode"]["dynamic"],
                        **stored[method]["compensation_physical_by_trajectory"]}
            for group, result in treatments["base_l2"][method].items():
                if result["n"] != by_group[group]["n"] or not np.allclose(
                        [result[m] for m in METRICS], [by_group[group][m] for m in METRICS],
                        atol=1e-7, rtol=0):
                    raise ValueError(f"El replay base cambió para {seed}/{method}/{group}")
        rows.append({"seed": seed, "treatments": treatments})
    data = {
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "elapsed_s": perf_counter() - started,
        "environment": {"python": platform.python_version(), "os": platform.platform(),
                        "numpy": np.__version__, "scipy": scipy.__version__},
        "source_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
        "inputs_sha256": {"simulation/manifest.json": simulation_hash,
                          "calibration/runs.json": runs_hash, "calibration/offsets.json": offsets_hash},
        "commands_sha256": {key: sha256(value.astype("<f8").tobytes()).hexdigest()
                            for key, value in commands.items()},
        "paired_bootstrap": {"seed": BOOTSTRAP_SEED, "draws": BOOTSTRAP_DRAWS, "unit": "robot"},
        "test_trajectories": paths,
        "scenario_l2": severity,
        "plant_config": {key: asdict(value) for key, value in variants.items()},
        "base_replay_matches_archived_metrics": True,
        "rows": rows,
        "summary": analyze(rows, ("all_dynamic", *paths)),
    }
    (directory / "results.json").write_text(json.dumps(data, indent=2, allow_nan=False) + "\n",
                                            encoding="utf-8")
    write_report(directory, data)
    print(f"{len(rows)} robots, {len(paths)} trayectorias, {len(variants)} configuraciones")


if __name__ == "__main__":
    main()
