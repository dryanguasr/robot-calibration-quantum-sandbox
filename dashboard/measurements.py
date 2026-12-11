"""Tablas del visor construidas desde archivos de campaña efectivamente escritos."""

import csv
import json


def load(files, name):
    return json.loads(files[name].read_text(encoding="utf-8")) if name in files else {}


def table(title, columns, rows):
    return {"title": title, "columns": columns, "rows": list(rows)}


def security(files):
    primitives = load(files, "primitives.json")
    artifacts = load(files, "artifacts.json")
    metrics, tables = {}, []
    if artifacts:
        metrics = {"Backend": artifacts["backend"], "Aceptaciones": artifacts["accepted"],
                   "Rechazos": artifacts["rejected"], "Decisiones inesperadas": artifacts["unexpected"]}
    if primitives:
        tables.append(table("Latencia por operación", ["Algoritmo", "Operación", "n", "Mediana [µs]", "P95 [µs]"],
            ([r["algorithm"], r["operation"], r["n"], r["median_us"], r["p95_us"]] for r in primitives["operations"])))
        tables.append(table("Tamaño de los datos criptográficos", ["Algoritmo", "Clave pública DER [B]", "Firma [B]", "Encapsulado [B]"],
            ([name, r["public_spki_der_bytes"], r.get("signature_bytes"), r.get("ciphertext_bytes")]
             for name, r in primitives["sizes"].items())))
    if "transport_sessions.csv" in files:
        with files["transport_sessions.csv"].open(encoding="utf8", newline="") as stream:
            sessions = sorted({tuple(row[k] for k in ("protocol", "group", "cipher", "signature", "verified_host"))
                               for row in csv.DictReader(stream)})
        tables.append(table("Sesiones de loopback observadas",
                            ["Protocolo", "Grupo negociado", "Cifrado", "Firma", "Host verificado"], sessions))
    if "artifact_events.csv" in files:
        with files["artifact_events.csv"].open(encoding="utf8", newline="") as stream:
            counts = {}
            for row in csv.DictReader(stream):
                key = tuple(row[k] for k in ("case", "reason", "accepted"))
                counts[key] = counts.get(key, 0) + 1
        tables.append(table("Decisiones de activación", ["Caso", "Motivo", "Aceptado", "Eventos"],
                            ([*key, value] for key, value in sorted(counts.items()))))
    return {"tables": tables, "metrics": metrics}


def integrated(files):
    runs = load(files, "runs.json")
    if not runs:
        return {}
    counterfactuals, timing = [], []
    for run in runs:
        for key, metrics in run["counterfactual_quasistatic"].items():
            counterfactuals.append([run["seed"], key, metrics["position_rmse_mm"], metrics["orientation_rmse_deg"]])
        for setting in run["settings"]:
            for item in setting["rows"]:
                base = [run["seed"], setting["config"]["link"], item["algorithm"]]
                if "blocked" in item:
                    timing.append([*base, None, None, None, item["blocked"]])
                else:
                    timing.append([*base, item["timing"]["wake_lag_p95_ms"], item["timing"]["deadlines_missed"],
                                   item["dynamic"]["position_rmse_mm"], "Ejecutado"])
    return {"metrics": {"Robots": len(runs), "Tratamientos por robot (con enlaces)": len(timing)//len(runs)},
            "tables": [table("Error cuasiestático sobre la misma trayectoria",
                             ["Semilla", "Parámetros", "RMSE del TCP [mm]", "RMSE angular [°]"], counterfactuals),
                       table("Reproducción temporizada",
                             ["Semilla", "Enlace", "Firma", "P95 retardo al despertar [ms]",
                              "Plazos incumplidos", "RMSE dinámico [mm]", "Estado"], timing)]}


def overview(stage, files):
    return security(files) if stage == "security" else integrated(files)
