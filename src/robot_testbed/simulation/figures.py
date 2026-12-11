"""Figuras de validación del robot sintético y sus mediciones."""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import PowerNorm
import numpy as np

from .kinematics import joint_points, make_geometry
from .model import scenario_for
from .plant import PlantConfig, simulate_commands


INK = "#263747"
TEAL = "#087e83"
OCHRE = "#ad5722"
PURPLE = "#74528e"


def _trace(observed):
    # La misma trayectoria de prueba permite comparar ambas figuras sin elegir
    # una ejecución por la magnitud del error.
    selection = (observed["split"] == "test") & (observed["family"] == "sinusoid")
    groups = np.unique(observed["group"][selection])
    if not len(groups):
        raise ValueError("La figura requiere una trayectoria sinusoidal de prueba.")
    return np.flatnonzero(observed["group"] == groups[0])


def _spatial_axes(ax, coordinates):
    lower = coordinates.min(axis=0)
    upper = coordinates.max(axis=0)
    radius = 0.55 * max(np.max(upper - lower), 1.0)
    x, y, z = (upper + lower) / 2
    ax.set(xlabel="x (mm)", ylabel="y (mm)", zlabel="z (mm)",
           xlim=(x - radius, x + radius), ylim=(y - radius, y + radius),
           zlim=(z - radius, z + radius))
    ax.set_box_aspect((1, 1, 1))
    ax.view_init(elev=23, azim=-63)
    ax.tick_params(labelsize=8, pad=0)


def _workspace(out, observed, truth, trace, seed, error_mm):
    figure = plt.figure(figsize=(12, 5.4), constrained_layout=True)
    try:
        ax = figure.add_subplot(121, projection="3d")
        mid = trace[len(trace) // 2]
        geometry = make_geometry(seed, scenario_for("L2").geometry)
        nominal = 1000 * joint_points(observed["q_cmd"][mid])
        actual = 1000 * joint_points(truth["q_true"][mid], geometry)
        ax.plot(*actual.T, color=TEAL, lw=3.5, marker="o", ms=4.2, label="Físico")
        ax.plot(*nominal.T, color=INK, lw=1.5, ls="--", marker="+", ms=7,
                label="Nominal comandado")
        _spatial_axes(ax, np.vstack((nominal, actual)))
        ax.set_title("Configuración en la trayectoria de prueba", loc="left")
        ax.legend(loc="upper left", fontsize=8)

        cloud = figure.add_subplot(122, projection="3d")
        xyz = 1000 * truth["T_true"][:, :3, 3]
        # Se conserva el máximo. La escala de raíz cuadrada distingue errores
        # pequeños cuando coinciden trayectorias dinámicas y asentadas.
        norm = PowerNorm(gamma=0.5, vmin=0, vmax=max(float(np.max(error_mm)), 1e-9))
        points = cloud.scatter(*xyz.T, c=error_mm, norm=norm, cmap="viridis",
                               s=11, alpha=0.9, depthshade=False, edgecolors="none")
        _spatial_axes(cloud, xyz)
        cloud.set_title("Posiciones físicas del TCP", loc="left")
        colorbar = figure.colorbar(points, ax=cloud, shrink=0.60, pad=0.08)
        colorbar.set_label("Error de posición frente a la orden (mm)")
        figure.suptitle(f"Espacio de trabajo del brazo 6R · L2 · semilla {seed}",
                        fontsize=15, fontweight="bold", color=INK)
        figure.savefig(out / "workspace.png", dpi=180, bbox_inches="tight")
    finally:
        plt.close(figure)


def _backlash_cycle(ax, seed):
    # Ensayo cuasiestático de la junta 2. Todos los demás términos que
    # modifican q_true en este régimen se fijan en cero.
    cfg = PlantConfig(deadband_rad=0, deadband_asymmetry_rad=0, hysteresis_rad=0,
                      gear_error=0, coupling_rad=0, compliance_rad_per_nm=0,
                      thermal_rad_per_k=0)
    half = 100
    stops = np.array([-0.018, 0.018, -0.018, 0.018])
    command = np.zeros((3 * half + 1, 6))
    command[:, 1] = np.interp(np.arange(len(command)), np.arange(4) * half, stops)
    state = simulate_commands(seed, command, "L2", dynamic=False, dt=0.02, config=cfg)
    motor = np.rad2deg(state["q_motor"][:, 1])
    delta = np.rad2deg(state["q_true"][:, 1] - state["q_motor"][:, 1])
    # Primer tramo de precarga. El ciclo completo empieza en el máximo.
    ax.plot(motor[half:2 * half + 1], delta[half:2 * half + 1],
            color=OCHRE, lw=2, label="Giro decreciente")
    ax.plot(motor[2 * half:], delta[2 * half:], color=TEAL, lw=2,
            ls="--", label="Giro creciente")
    ax.set(xlabel="Ángulo del motor, junta 2 (°)", ylabel="Salida física − motor (°)")
    ax.set_title("Ciclo cuasiestático con holgura aislada", loc="left")
    ax.legend(fontsize=8, loc="center")


def _response(out, observed, truth, trace, seed, error_mm):
    figure, axes = plt.subplots(2, 2, figsize=(12.5, 8), constrained_layout=True)
    try:
        time = observed["timestamp"][trace] - observed["timestamp"][trace[0]]
        commanded = observed["q_cmd"][trace]
        actual = truth["q_true"][trace]
        ax = axes[0, 0]
        for values, color, style, marker, label in (
                (commanded, INK, "--", "", "Orden"),
                (truth["q_motor"][trace], OCHRE, ":", "", "Motor"),
                (actual, TEAL, "-", "", "Salida física"),
                (observed["q_enc"][trace], PURPLE, "None", ".", "Encoder")):
            ax.plot(time, np.rad2deg(values[:, 1]), color=color, ls=style, marker=marker,
                    ms=4, lw=1.8, label=label)
        ax.set(xlabel="Tiempo desde el inicio (s)", ylabel="Ángulo de la junta 2 (°)")
        ax.set_title("Seguimiento de una orden sinusoidal", loc="left")
        ax.legend(ncol=2, fontsize=8)
        _backlash_cycle(axes[0, 1], seed)

        ax = axes[1, 0]
        colors = [INK, TEAL, OCHRE, PURPLE, "#50834a", "#ba5263"]
        for j, color in enumerate(colors):
            ax.plot(time, np.rad2deg(actual[:, j] - commanded[:, j]), color=color,
                    lw=1.6, ls="-" if j < 3 else "--", label=f"J{j + 1}")
        ax.set(xlabel="Tiempo desde el inicio (s)", ylabel="Físico − orden (°)")
        ax.set_title("Error de seguimiento por junta", loc="left")
        ax.legend(ncol=3, fontsize=8)
        ax = axes[1, 1]
        measured = observed["T_measured"][trace, :3, 3]
        true_positions = truth["T_true"][trace, :3, 3]
        metrology_mm = 1000 * np.linalg.norm(measured - true_positions, axis=-1)
        ax.plot(time, error_mm[trace], color=TEAL, lw=2, label="Físico frente a nominal")
        ax.plot(time, metrology_mm, color=OCHRE, ls="--", lw=1.8,
                label="Medido frente a físico")
        ax.set(xlabel="Tiempo desde el inicio (s)", ylabel="Distancia entre posiciones (mm)")
        ax.set_title("Seguimiento del TCP y error de metrología", loc="left")
        ax.legend(fontsize=8)
        for ax in axes.flat:
            ax.grid(color="#c8d0d7", alpha=0.65, lw=0.6)
            ax.set_axisbelow(True)
            ax.spines[["right", "top"]].set_visible(False)
        figure.suptitle(f"Respuesta del brazo 6R · L2 · semilla {seed}",
                        color=INK, fontsize=15, fontweight="bold")
        figure.savefig(out / "response.png", dpi=180, bbox_inches="tight")
    finally:
        plt.close(figure)


def make_figures(out, observed, truth):
    """Escribe las dos figuras a partir de una realización L2 completa y alineada."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    trace = _trace(observed)
    seed = int(np.asarray(observed["seed"]).flat[0])
    physical = truth["T_true"][:, :3, 3]
    commanded = observed["T_nominal"][:, :3, 3]
    error_mm = 1000 * np.linalg.norm(physical - commanded, axis=-1)
    with plt.rc_context({"font.family": "DejaVu Sans", "font.size": 10,
                         "text.color": INK, "axes.labelcolor": INK,
                         "axes.titlecolor": INK, "axes.titlesize": 11,
                         "axes.titleweight": "bold", "legend.framealpha": 0.90}):
        _workspace(out, observed, truth, trace, seed, error_mm)
        _response(out, observed, truth, trace, seed, error_mm)

