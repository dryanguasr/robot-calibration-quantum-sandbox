"""Genera un índice trazable de los archivos de una campaña."""

import hashlib
import json
from pathlib import Path
from statistics import mean
from urllib.parse import quote

from .cli import STAGES


def result_tables(root):
    def read(path):
        return json.loads((root / path).read_text(encoding="utf-8"))

    lines = []
    if (root / "calibration/summary.json").is_file():
        methods = read("calibration/summary.json")["methods"]
        lines += ["## Calibración clásica", "",
                  "RMSE medio por robot frente a la pose física simulada.", "",
                  "| Método | Predicción (mm) | Compensación (mm) |",
                  "| --- | ---: | ---: |"]
        for method, row in methods.items():
            prediction = row["test_physical_position_rmse_mm"]["mean"]
            compensation = row["compensation_physical_position_rmse_mm"]["mean"]
            lines.append(f"| {method} | {prediction:.3f} | {compensation:.3f} |")
        lines.append("")
    if (root / "quantum/summary.json").is_file():
        quantum = read("quantum/summary.json")
        lines += ["## Selección de poses", "",
                  "Cada fila resume los robots con solución factible para ese presupuesto.", "",
                  "| Poses | Método | Factibles/intentos | Brecha media de logdet | RMSE físico medio (mm) |",
                  "| ---: | --- | ---: | ---: | ---: |"]
        for k, block in quantum["a2"].items():
            for method, row in block["methods"].items():
                if row["valid"]:
                    lines.append(f"| {k} | {method} | {row['valid']}/{row['attempts']} | "
                                 f"{row['logdet_gap']['mean']:.4f} | {row['physical_rmse_mm']['mean']:.3f} |")
                else:
                    lines.append(f"| {k} | {method} | 0/{row['attempts']} | — | — |")
        lines.append("")
    if (root / "security/primitives.json").is_file():
        data = read("security/primitives.json")
        lines += ["## Firmas digitales", "", f"Backend registrado: {data['backend']}.", "",
                  "| Firma | Operación | Repeticiones | Mediana (µs) | P95 (µs) |",
                  "| --- | --- | ---: | ---: | ---: |"]
        for row in data["operations"]:
            if row["operation"] in ("sign", "verify"):
                lines.append(f"| {row['algorithm']} | {row['operation']} | {row['n']} | "
                             f"{row['median_us']:.1f} | {row['p95_us']:.1f} |")
        lines.append("")
    if (root / "integrated/runs.json").is_file():
        records = read("integrated/runs.json")
        lines += ["## Trayectoria de prueba integrada", "",
                  "| Parámetros aplicados en la simulación | RMSE medio de posición (mm) |",
                  "| --- | ---: |"]
        for key, label in (("nominal", "Nominales"), ("calibrated", "Calibrados"),
                           ("changed_offline", "Modificados, ensayo contrafactual")):
            average = mean(r["counterfactual_quasistatic"][key]["position_rmse_mm"] for r in records)
            lines.append(f"| {label} | {average:.3f} |")
        lines.append("")
    return lines


def fingerprint(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_report(root):
    root = Path(root)
    if not root.is_dir():
        raise FileNotFoundError(f"No existe el directorio de campaña {root}")
    manifest = root / "campaign.json"
    stages = json.loads(manifest.read_text(encoding="utf-8"))["stages"] if manifest.exists() else {}
    lines = ["# Índice de resultados", "",
             "Cada huella SHA-256 corresponde a los bytes del archivo enlazado.", ""]
    if manifest.exists():
        lines += ["[Entorno, comandos y tiempos de la campaña](campaign.json)", ""]
    if (root / "audit.json").exists():
        lines += ["[Verificación de datos compartidos entre módulos](audit.json)", ""]
    lines.extend(result_tables(root))
    for name in STAGES:
        lines += [f"## {name}", ""]
        if name in stages:
            code = stages[name]["exit_code"]
            lines += [f"Código de salida: `{code}`." if code is not None else
                      "Etapa omitida por una dependencia fallida.", ""]
        files = sorted(p for p in (root / name).rglob("*") if p.is_file()
                       and "__pycache__" not in p.parts)
        if not files:
            lines += ["Sin archivos de resultados en esta carpeta.", ""]
            continue
        lines += ["| Archivo | Bytes | SHA-256 |", "| --- | ---: | --- |"]
        for path in files:
            relative = path.relative_to(root).as_posix()
            lines.append(f"| [{path.name}]({quote(relative)}) | {path.stat().st_size} "
                         f"| `{fingerprint(path)}` |")
        lines.append("")
    target = root / "index.md"
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target
