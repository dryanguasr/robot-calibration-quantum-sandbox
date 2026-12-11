"""Dibuja la comparación integrada a partir de una campaña ya almacenada."""

import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def plot(directory):
    runs = json.loads((directory / "runs.json").read_text(encoding="utf-8"))
    fig, (pose, timing) = plt.subplots(1, 2, figsize=(10, 4.2), layout="constrained")
    for run in runs:
        measured = run["counterfactual_quasistatic"]
        pose.plot([0, 1, 2], [measured[k]["position_rmse_mm"] for k in
                  ("nominal", "calibrated", "changed_offline")], marker="o",
                  alpha=.8, label=str(run["seed"]))
        for setting in run["settings"]:
            if setting["config"]["link"] == "local":
                apply_time = {
                    row["algorithm"]: next(e["apply_ms"] for e in row["timing"]["management"]
                                           if e["fixture"] == "renewal")
                    for row in setting["rows"] if "blocked" not in row and row["algorithm"] != "idle"}
                if "Ed25519" in apply_time and "ML-DSA-65" in apply_time:
                    timing.plot([0, 1], [apply_time["Ed25519"], apply_time["ML-DSA-65"]],
                                marker="o", alpha=.8)
    pose.set_xticks([0, 1, 2], ["Nominal", "Calibrada", "Alterada¹"])
    pose.set(ylabel="RMSE de posición (mm)", title="Trayectoria de prueba cuasiestática")
    timing.set_xticks([0, 1], ["Ed25519", "ML-DSA-65"])
    timing.set(ylabel="Tiempo de aplicación (ms)", title="Renovación válida con enlace local")
    for axis in (pose, timing):
        axis.grid(axis="y", alpha=.3)
        axis.set_ylim(bottom=0)
    if len(runs) <= 10:
        pose.legend(title="Semilla", fontsize=8)
    fig.supxlabel("¹ Efecto físico hipotético de aplicar en el simulador el offset alterado.", fontsize=9)
    fig.savefig(directory / "comparison.png", dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("results/integrated"))
    plot(parser.parse_args().out)
