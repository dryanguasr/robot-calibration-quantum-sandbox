"""Dos tareas nuevas para la planta L2 con compensación soft-L1 ya publicada."""

from dataclasses import asdict
from functools import lru_cache
import hashlib
import json
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation

from robot_testbed.simulation.kinematics import (
    JOINT_LIMITS,
    NOMINAL,
    _frames,
    inverse_kinematics,
    make_geometry,
)
from robot_testbed.simulation.model import scenario_for
from robot_testbed.simulation.plant import PlantConfig, simulate_commands
from controller import MAX_CORRECTION_RAD, command_with_lead


SEED = 20261
FREQUENCY_HZ = 72
FLOOR_M = 0.0
PAYLOAD_KG = 0.30
DOWN = np.diag([1.0, -1.0, -1.0])
DEMO_DIR = Path(__file__).resolve().parent
ROOT = DEMO_DIR.parents[1]
OFFSETS = ROOT / "results/full-20261211/calibration/offsets.json"


def _ease(t):
    t = np.clip(t, 0, 1)
    return t**3 * (10 - 15*t + 6*t**2)


def _mix(t, start, end, a, b):
    alpha = _ease((t - start) / (end - start))
    return np.asarray(a) + alpha[..., None] * (np.asarray(b) - a)


def _scenario(kind, t):
    if kind == "tracking":
        angle = 2 * np.pi * _ease((t - 0.50) / 6.70)
        position = np.column_stack((
            0.322 + 0.048 * np.sin(angle),
            0.098 * np.sin(2 * angle),
            0.154 + 0.018 * (1 - np.cos(angle)),
        ))
        phase = np.select(
            [t < 0.50, t < 7.20],
            ["Estabilización", "Seguimiento de figura ocho"],
            default="Asentamiento",
        )
        return position, phase, np.full(len(t), 0.052), None

    size = 0.042
    pickup = np.array([0.305, -0.151, FLOOR_M + size / 2])
    drop = np.array([0.337, 0.119, FLOOR_M + size / 2])
    grasp = pickup + np.array([0.0, 0.0, 0.005])
    lower = drop + np.array([0.0, 0.0, 0.015])
    high_pick = np.array([pickup[0], pickup[1], 0.145])
    high_drop = np.array([drop[0], drop[1], 0.145])
    start = np.array([0.264, -0.174, 0.178])
    finish = np.array([0.312, 0.173, 0.178])
    actions = [
        (0.00, 0.85, start, high_pick, "Aproximación"),
        (0.85, 1.95, high_pick, grasp, "Descenso al agarre"),
        (1.95, 2.95, grasp, grasp, "Agarre"),
        (2.95, 4.05, grasp, high_pick, "Elevación"),
        (4.05, 5.55, high_pick, high_drop, "Transferencia"),
        (5.55, 6.75, high_drop, lower, "Descenso al destino"),
        (6.75, 7.85, lower, lower, "Liberación"),
        (7.85, 8.85, lower, finish, "Retirada"),
        (8.85, 10.0, finish, finish, "Asentamiento"),
    ]
    position = np.empty((len(t), 3))
    phase = np.empty(len(t), dtype="U30")
    for begin, end, a, b, title in actions:
        active = (t >= begin) & (t < end)
        position[active] = _mix(t[active], begin, end, a, b)
        phase[active] = title
    jaw_width = (0.075 - 0.033 * _ease((t-2.27)/0.42)
                 + 0.033 * _ease((t-7.19)/0.42))
    return position, phase, jaw_width, (pickup, drop, size)


def _solve(positions):
    command = np.empty((len(positions), 6))
    last = np.zeros(6)
    target = np.eye(4)
    target[:3, :3] = DOWN
    for i, point in enumerate(positions):
        if i and np.array_equal(point, positions[i-1]):
            command[i] = last
            continue
        target[:3, 3] = point
        result = inverse_kinematics(target, last)
        if not result.success:
            raise RuntimeError(f"Objetivo fuera del espacio alcanzable en el paso {i}: {result.message}")
        last = result.x
        command[i] = last
    return command


def _score(ideal, actual):
    error = 1000 * np.linalg.norm(actual[:, :3, 3] - ideal[:, :3, 3], axis=1)
    relative = actual[:, :3, :3] @ ideal[:, :3, :3].transpose(0, 2, 1)
    angle = np.rad2deg(Rotation.from_matrix(relative).magnitude())
    return {
        "position_rmse_mm": float(np.sqrt(np.mean(error**2))),
        "position_p95_mm": float(np.percentile(error, 95)),
        "position_max_mm": float(np.max(error)),
        "orientation_rmse_deg": float(np.sqrt(np.mean(angle**2))),
    }


def _carry(t, actual, pickup, drop, size):
    """Agarre en ventana geométrica, transporte rígido y caída vertical al soltar."""
    close = int(np.searchsorted(t, 2.69))
    release = int(np.searchsorted(t, 7.28))
    rotation, position = actual[close, :3, :3], actual[close, :3, 3]
    local = rotation.T @ (pickup - position)
    lateral = np.linalg.norm(local[:2])
    approach_deg = np.rad2deg(np.arccos(np.clip(-rotation[2, 2], -1, 1)))
    held = bool(lateral <= 0.012 and abs(local[2] - 0.005) <= 0.012 and approach_deg <= 10)
    path = np.broadcast_to(pickup, (len(t), 3)).copy()
    if held:
        moving = actual[close:release+1]
        path[close:release+1] = moving[:, :3, 3] + moving[:, :3, :3] @ local
        path[release:] = path[release]
        elapsed = t[release:] - t[release]
        path[release:, 2] = np.maximum(FLOOR_M + size/2, path[release, 2] - 4.905 * elapsed**2)
    return path, {
        "grasp_success": held,
        "grasp_lateral_error_mm": float(lateral * 1000),
        "grasp_tilt_deg": float(approach_deg),
        "release_height_mm": float((path[release, 2] - FLOOR_M - size/2) * 1000) if held else None,
        "placement_xy_error_mm": float(np.linalg.norm(path[-1, :2] - drop[:2]) * 1000),
        "final_center_m": path[-1].tolist(),
    }


def _matrices(q, geometry):
    return np.stack(list(_frames(q, geometry)), axis=1)


def _resample(t, source_t, values):
    return np.column_stack([np.interp(t, source_t, col) for col in values.T])


def _validated_lead(commands, offsets):
    source = DEMO_DIR / "controller.py"
    selection = DEMO_DIR / "data/selection.json"
    validation = selection.read_bytes()
    lead = float(json.loads(validation)["selected_advance_s"])
    compensated, diagnostics = command_with_lead(
        commands, offsets, dt=1/FREQUENCY_HZ, lead_s=lead,
    )
    return compensated, {
        "advance_s": lead,
        "method": "avance causal con diferencia hacia atrás de la referencia articular",
        "max_dynamic_correction_rad": MAX_CORRECTION_RAD,
        "selection_source": selection.relative_to(ROOT).as_posix(),
        "selection_sha256": hashlib.sha256(validation).hexdigest(),
        "controller_source": source.relative_to(ROOT).as_posix(),
        "controller_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        **diagnostics,
    }


@lru_cache(maxsize=2)
def _simulate(kind):
    duration = 7.8 if kind == "tracking" else 9.6
    t = np.arange(int(np.ceil(duration * FREQUENCY_HZ))) / FREQUENCY_HZ
    position, _, _, props = _scenario(kind, t)
    commands = _solve(position)
    raw_offsets = OFFSETS.read_bytes()
    offsets = np.asarray(json.loads(raw_offsets)[str(SEED)])
    corrected = commands - offsets
    lower, upper = JOINT_LIMITS.T
    if np.any((corrected < lower) | (corrected > upper)):
        raise RuntimeError("La compensación supera un límite articular.")

    level = scenario_for("L2")
    config = PlantConfig()
    geometry = make_geometry(SEED, level.geometry)
    options = dict(dynamic=True, dt=1 / FREQUENCY_HZ, load=PAYLOAD_KG, config=config)
    before = simulate_commands(SEED, commands, level.transmission, **options)["q_true"]
    static = simulate_commands(SEED, corrected, level.transmission, **options)["q_true"]
    dynamic = None
    if kind == "tracking":
        feedforward, dynamic = _validated_lead(commands, offsets)
        after = simulate_commands(SEED, feedforward, level.transmission, **options)["q_true"]
    else:
        after = static
    ideal_pose = _matrices(commands, NOMINAL)[:, -1]
    before_pose = _matrices(before, geometry)[:, -1]
    after_pose = _matrices(after, geometry)[:, -1]
    metrics = {
        "scenario": "L2",
        "control_frequency_hz": FREQUENCY_HZ,
        "simulation_duration_s": duration,
        "payload_kg": PAYLOAD_KG,
        "seed": SEED,
        "plant_config": asdict(config),
        "offset_file": OFFSETS.relative_to(ROOT).as_posix(),
        "offset_file_sha256": hashlib.sha256(raw_offsets).hexdigest(),
        "static_offsets_rad": offsets.tolist(),
        "before": _score(ideal_pose, before_pose),
        "after": _score(ideal_pose, after_pose),
        "treatment_before": "Sin calibración",
        "treatment_after": "Calibración + avance causal" if dynamic else "Calibración estática",
    }
    if dynamic is not None:
        metrics["static_only"] = _score(ideal_pose, _matrices(static, geometry)[:, -1])
        metrics["dynamic_compensation"] = dynamic
    objects = (None, None)
    if props is not None:
        b_object, b_grasp = _carry(t, before_pose, *props)
        a_object, a_grasp = _carry(t, after_pose, *props)
        metrics["before"].update(b_grasp)
        metrics["after"].update(a_grasp)
        metrics["pick_geometry"] = {
            "max_lateral_error_mm": 12,
            "max_axial_error_mm": 12,
            "max_tilt_deg": 10,
            "object_size_mm": 42,
            "grasp_t_s": 2.69,
            "release_t_s": 7.28,
            "placement_measurement": "distancia horizontal entre el centro final y el destino",
            "model": "agarre geométrico; transporte rígido; caída vertical sin rebote ni colisiones de dedos",
        }
        objects = (b_object, a_object)
    return t, duration, geometry, commands, before, after, objects, metrics


def build_demo(kind: str, fps: int = 24):
    """Devuelve la cronología de vídeo y las poses simuladas de la herramienta."""
    if kind not in {"tracking", "pick"}:
        raise ValueError("La tarea debe ser tracking o pick.")
    if not isinstance(fps, int) or fps <= 0:
        raise ValueError("fps debe ser un entero positivo.")
    physical_t, duration, geometry, desired_q, before_q, after_q, objects, metrics = _simulate(kind)
    t = np.arange(int(np.ceil(duration * fps))) / fps
    _, phase, jaw, props = _scenario(kind, t)
    targets = _matrices(_resample(t, physical_t, desired_q), NOMINAL)
    before = _matrices(_resample(t, physical_t, before_q), geometry)
    after = _matrices(_resample(t, physical_t, after_q), geometry)
    pickup, drop, size = props if props is not None else (None, None, None)
    b_obj, a_obj = (
        _resample(t, physical_t, value) if value is not None else None for value in objects
    )
    return {
        "t": t,
        "target": targets[:, -1],
        "before": before[:, -1],
        "after": after[:, -1],
        "frames_target": targets,
        "frames_before": before,
        "frames_after": after,
        "phase": phase.tolist(),
        "jaw": jaw,
        "floor_z": FLOOR_M,
        "seed": SEED,
        "pickup": pickup,
        "drop": drop,
        "object_before": b_obj,
        "object_after": a_obj,
        "object_size": size,
        "treatment_before": metrics["treatment_before"],
        "treatment_after": metrics["treatment_after"],
        "metrics": metrics,
    }
