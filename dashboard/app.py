"""Panel local para explorar el simulador y los resultados de los pilotos."""

import argparse
import base64
import io
import json
import sys
from dataclasses import replace
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "src"))
STAGES = ("simulation", "calibration", "quantum", "security", "integrated")
RESULTS = ROOT / "results"
BLUE, ORANGE = "#276880", "#ad4e24"


def picture(fig):
    data = io.BytesIO()
    FigureCanvasAgg(fig).print_png(data)
    return base64.b64encode(data.getvalue()).decode("ascii")


def figure():
    return Figure(figsize=(10, 4.8), dpi=100, constrained_layout=True)


def choice(params, name, values, default):
    value = params.get(name, str(default))
    if value not in values:
        raise ValueError(f"Valor inválido de {name}")
    return value


def integer(params, name, minimum, maximum, default):
    value = int(params.get(name, default))
    if not minimum <= value <= maximum:
        raise ValueError(f"{name} fuera de rango")
    return value


def simulator(params):
    from robot_testbed.simulation.kinematics import JOINT_LIMITS, fk, joint_points, make_geometry
    from robot_testbed.simulation.model import SCENARIOS
    from robot_testbed.simulation.plant import PlantConfig, simulate_commands
    from robot_testbed.simulation.sensors import measure_poses, sense_encoders

    scenario = SCENARIOS[choice(params, "profile", SCENARIOS, "L2")]
    seed = integer(params, "seed", 20261, 20290, 20261)
    mode = choice(params, "mode", ("manual", "sine", "reversal"), "sine")
    q = np.deg2rad([integer(params, f"j{i}", -100, 100, d)
                    for i, d in enumerate((10, -30, 45, 0, 20, 0))])
    time = np.arange(81) * 0.05
    phase = np.sin(2*np.pi*time/time[-1])
    if mode == "reversal":
        phase = (2/np.pi) * np.arcsin(phase)
    if mode == "manual":
        phase.fill(0)
    commands = np.clip(q + phase[:, None] * np.deg2rad([16, -9, 8, 12, 9, 7]), *JOINT_LIMITS.T)
    config = PlantConfig()
    effects = {"backlash": "backlash_rad", "hysteresis": "hysteresis_rad",
               "thermal": "thermal_rad_per_k", "coupling": "coupling_rad"}
    config = replace(config, **{field: 0.0 for name, field in effects.items()
                               if params.get(name, "1") == "0"})
    geometry = make_geometry(seed, scenario.geometry * (params.get("geometry", "1") == "1"))
    plant = simulate_commands(seed, commands, scenario.transmission, dt=.05,
                              dynamic=mode != "manual", config=config)
    real_q = plant["q_true"]
    enc = sense_encoders(seed, plant["q_motor"], real_q, scenario.encoder, dynamic=mode != "manual")
    nominal, physical = fk(commands), fk(real_q, geometry)
    measured = measure_poses(seed, physical, scenario.metrology)["T_measured"]
    error = 1000 * np.linalg.norm(nominal[:, :3, 3] - physical[:, :3, 3], axis=1)
    sample = integer(params, "sample", 0, len(time)-1, 40)
    fig = figure()
    ax = fig.add_subplot(121, projection="3d")
    for points, label, color in [(joint_points(commands[sample]), "Nominal", BLUE),
                                 (joint_points(real_q[sample], geometry), "Físico simulado", ORANGE)]:
        ax.plot(*(1000*points.T), "o-", color=color, ms=4, label=label)
    ax.plot(*(1000*physical[:, :3, 3].T), color=ORANGE, alpha=.45)
    ax.set(xlabel="x [mm]", ylabel="y [mm]", zlabel="z [mm]")
    ax.set_box_aspect((1, 1, 1))
    ax.set_xlim(-550, 550)
    ax.set_ylim(-550, 550)
    ax.set_zlim(-230, 870)
    ax.view_init(elev=24, azim=integer(params, "azimuth", -180, 180, -50))
    ax.legend(fontsize=8)
    error_ax = fig.add_subplot(222)
    error_ax.plot(time, error, color=ORANGE, label="Error físico")
    error_ax.plot(time, 1000*np.linalg.norm(measured[:, :3, 3] - physical[:, :3, 3], axis=1),
                  color=BLUE, label="Error de medición")
    error_ax.legend(fontsize=8)
    error_ax.set(ylabel="Error TCP [mm]", xlabel="Tiempo virtual [s]")
    joint_ax = fig.add_subplot(224)
    joint_ax.plot(time, np.rad2deg(real_q[:, 0]), color=ORANGE, label="Eje físico")
    joint_ax.plot(time, np.rad2deg(enc["q_enc"][:, 0]), "--", color=BLUE, label="Encoder")
    joint_ax.set(xlabel="Tiempo virtual [s]", ylabel="J1 [°]")
    joint_ax.legend(fontsize=8)
    return {"image": picture(fig), "metrics": {"RMSE del TCP [mm]": np.mean(error**2)**.5,
            "Error en la muestra [mm]": error[sample], "Tiempo de la muestra [s]": time[sample]}}


@lru_cache(maxsize=2)
def data_for(seed):
    from robot_testbed.simulation import make_dataset
    return make_dataset(seed, profile="L2")


def calibration(params):
    from robot_testbed.simulation import fk
    from robot_testbed.calibration.model import METHODS, OffsetProblem, fit_offsets, observability
    from robot_testbed.calibration.__main__ import split_indices

    seed = integer(params, "seed", 20261, 20290, 20261)
    n = integer(params, "poses", 6, 96, 24)
    method = choice(params, "method", METHODS, "svd")
    observed, truth = data_for(seed)
    splits = split_indices(observed)
    train = splits["train"]
    train = train[np.linspace(0, len(train)-1, min(n,len(train)), dtype=int)]
    q_test = observed["q_enc"][splits["test"]]
    target = truth["T_true"][splits["test"], :3, 3]
    problem = OffsetProblem(fk, observed["q_enc"][train], observed["T_measured"][train])
    diagnostic = observability(problem)
    fitted = fit_offsets(problem, method, seed)
    fig = figure()
    map_ax, cdf = fig.subplots(1, 2)
    rms = {}
    for label, correction, color in [("Nominal", np.zeros(6), BLUE),
                                     (f"Ajuste ({method})", fitted.offsets, ORANGE)]:
        error = np.linalg.norm(fk(q_test + correction)[:, :3, 3] - target, axis=1) * 1000
        rms[label + " [mm]"] = np.mean(error**2)**.5
        cdf.plot(np.sort(error), np.arange(1,len(error)+1)/len(error), label=label, color=color)
    points = map_ax.scatter(target[:, 0]*1000, target[:, 1]*1000, c=error, cmap="viridis", s=20)
    fig.colorbar(points, ax=map_ax, label="Error tras el ajuste [mm]")
    map_ax.set(xlabel="x [mm]", ylabel="y [mm]", aspect="equal")
    cdf.set(xlabel="Error cartesiano [mm]", ylabel="Fracción de poses de prueba")
    cdf.legend()
    rms.update({"Rango observado": diagnostic["rank"], "Poses de ajuste": len(train),
                "Evaluaciones de residuo": fitted.calls, "Convergencia": "Sí" if fitted.converged else "No"})
    return {"metrics": rms, "image": picture(fig)}


def quantum(params):
    records = json.loads((RESULTS/"quantum"/"a2_selection.json").read_text(encoding="utf8"))
    record = records[integer(params, "run", 0, len(records)-1, 0)]
    instances = record["instances"]
    case = instances[integer(params, "case", 0, len(instances)-1, 0)]
    methods = [m for m in record["methods"] if m["k"] == case["k"]]
    method = choice(params, "solver", [m["method"] for m in methods], "exact")
    chosen = next(m for m in methods if m["method"] == method)
    matrix = np.asarray(case["qubo"]["matrix"])
    linear = np.asarray(case["qubo"]["linear"])
    # Para z=(1-s)/2, la diagonal de Q se combina primero con el término lineal.
    couplings = np.triu(matrix + matrix.T, 1)
    coefficients = linear + matrix.diagonal()
    h = -coefficients/2 - (couplings + couplings.T).sum(axis=1)/4
    fig = Figure(figsize=(10, 7), dpi=100, constrained_layout=True)
    (heat, spins), (space, history) = fig.subplots(2, 2)
    field = heat.imshow(matrix + np.diag(linear), cmap="coolwarm")
    fig.colorbar(field, ax=heat, label="Coeficiente")
    heat.set(xlabel="Variable binaria", ylabel="Variable binaria", title="Matriz QUBO")
    spins.bar(np.arange(len(h)), h, color=BLUE)
    spins.set(xlabel="Espín", ylabel="Campo hᵢ", title="Hamiltoniano de Ising")
    from robot_testbed.simulation import fk
    dataset = RESULTS/"simulation"/"datasets"/str(record["seed"])/"observed.npz"
    if dataset.is_file():
        with np.load(dataset, allow_pickle=False) as observed:
            q = observed["q_enc"][record["candidates"]]
    else:
        observed, _ = data_for(record["seed"])
        q = observed["q_enc"][record["candidates"]]
    points = 1000 * fk(q)[:, :2, 3]
    selected = chosen["candidate_indices"]
    space.scatter(*points.T, color=BLUE, label="Candidatas")
    space.scatter(*points[selected].T, facecolors="none", edgecolor=ORANGE, s=110, label="Elegidas")
    for i, (x, y) in enumerate(points):
        space.annotate(str(i), (x,y), xytext=(3,3), textcoords="offset points", fontsize=8)
    space.set(xlabel="TCP nominal x [mm]", ylabel="TCP nominal y [mm]")
    space.legend(fontsize=8)
    records_a1 = RESULTS/"quantum"/"a1_identification.json"
    if records_a1.exists():
        for entry in json.loads(records_a1.read_text(encoding="utf8")):
            if entry["seed"] != record["seed"] or entry["robot"] != "6R" or not entry["history"]:
                continue
            trace = entry["history"]
            loss = [trace[0]["original_before_m2"]] + [min(row["original_before_m2"], row["original_proposal_m2"])
                                                      for row in trace]
            history.plot(np.arange(len(loss)), np.sqrt(loss)*1000, "o-", label=entry["method"], ms=3)
    history.set(xlabel="Iteración A1", ylabel="RMSE de entrenamiento [mm]", title="Ajuste de offsets 6R")
    if history.lines:
        history.legend(fontsize=8)
    else:
        history.text(.5,.5,"Sin traza A1 disponible", ha="center", transform=history.transAxes)
    depth_path = RESULTS/"quantum"/"qaoa_depth.json"
    depth = json.loads(depth_path.read_text(encoding="utf8")) if depth_path.is_file() else []
    tables = []
    matching = [r for r in depth if r["seed"] == record["seed"] and r["k"] == case["k"]]
    if matching:
        tables.append({"title":"Profundidad del circuito QAOA en esta instancia",
                       "columns":["p","Shots","Compuertas","P(factible)","P(óptimo)","Tiempo simulado en CPU [s]"],
                       "rows":[[r["p"], r["shots"], sum(r["gate_counts"].values()), r["probability_feasible"],
                                r["probability_optimal"],r["simulator_s"]] for r in matching]})
    return {"metrics": {"Semilla": record["seed"], "Qubits lógicos": case["n"],
            "Presupuesto k": case["k"], "Poses elegidas (índices del conjunto)": str(chosen["candidate_indices"]),
            "Factible": "Sí" if chosen["feasible"] else "No", "Brecha logdet": chosen.get("logdet_gap"),
            "Tiempo del solver [s]": chosen["solver_s"]}, "image": picture(fig), "tables": tables,
            "options": {"run": len(records), "case": len(instances), "solver": [m["method"] for m in methods]}}


def files_for(stage):
    if stage not in STAGES:
        raise ValueError("Sección desconocida")
    directory = RESULTS / stage
    return {item.name: item for item in directory.glob("*")
            if item.is_file() and not item.is_symlink() and item.suffix in (".json", ".png", ".csv", ".svg")}


class Handler(BaseHTTPRequestHandler):
    def send_data(self, data, mime):
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        url = urlparse(self.path)
        params = {k: v[-1] for k, v in parse_qs(url.query).items()}
        static = {"/": ("index.html", "text/html"), "/style.css": ("style.css", "text/css"),
                  "/ui.js": ("ui.js", "text/javascript")}
        try:
            if url.path in static:
                file, mime = static[url.path]
                return self.send_data((HERE/file).read_bytes(), mime + "; charset=utf-8")
            stage = params.get("stage", "simulation")
            files = files_for(stage)
            if url.path == "/file" and params.get("name") in files:
                path = files[params["name"]]
                mime = {".json":"application/json", ".png":"image/png", ".svg":"image/svg+xml", ".csv":"text/csv"}
                return self.send_data(path.read_bytes(), mime[path.suffix])
            if url.path != "/view":
                return self.send_error(404)
            result = {"files": sorted(files)}
            if stage == "simulation":
                result.update(simulator(params))
            elif stage == "calibration":
                result.update(calibration(params))
            elif stage == "quantum" and "a2_selection.json" in files:
                result.update(quantum(params))
            elif stage in ("security", "integrated"):
                from measurements import overview
                result.update(overview(stage, files))
            self.send_data(json.dumps(result, allow_nan=False).encode(), "application/json")
        except (ValueError, KeyError, IndexError) as exc:
            self.send_error(400, explain=str(exc))
        except (ModuleNotFoundError, FileNotFoundError) as exc:
            self.send_error(503, explain=str(exc))


def main():
    global RESULTS
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default=8765, type=int)
    parser.add_argument("--results", default=RESULTS, type=Path)
    args = parser.parse_args()
    RESULTS = args.results.resolve()
    with HTTPServer(("127.0.0.1", args.port), Handler) as server:
        print(f"Panel en http://127.0.0.1:{server.server_port}", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
