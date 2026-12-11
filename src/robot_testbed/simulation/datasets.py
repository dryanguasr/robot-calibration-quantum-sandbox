"""Adquisición por trayectoria y separación entre observaciones y estados ocultos."""

from collections import defaultdict

import numpy as np

from .kinematics import fk, make_geometry
from .model import scenario_for
from .plant import simulate_commands
from .sensors import measure_poses, sense_encoders
from .trajectories import trajectory_plan


def simulate_trajectory(seed, profile, trajectory, *, stream=0, geometry=None,
                        plant_config=None, encoder_config=None, metrology_config=None):
    """Simula una trayectoria completa antes de descartar muestras de adquisición."""
    levels = scenario_for(profile)
    if geometry is None:
        geometry = make_geometry(seed, levels.geometry)
    commands = trajectory.commands
    n = len(commands)
    dt = trajectory.dt
    plant = simulate_commands(seed, commands, levels.transmission, dynamic=trajectory.dynamic,
                              dt=dt, load=trajectory.load, config=plant_config)
    physical = fk(plant["q_true"], geometry)
    enc = sense_encoders(seed, plant["q_motor"], plant["q_true"], levels.encoder,
                         stream=stream, dt=dt, dynamic=trajectory.dynamic, config=encoder_config)
    met = measure_poses(seed, physical, levels.metrology, stream=stream, config=metrology_config)
    velocity = np.diff(commands, axis=0, prepend=commands[:1]) / dt
    observed = {
        "seed": np.full(n, seed), "robot_id": np.full(n, f"synthetic-{seed}"),
        "profile": np.full(n, profile), "group": np.full(n, trajectory.group),
        "split": np.full(n, trajectory.split), "family": np.full(n, trajectory.family),
        "mode": np.full(n, "dynamic" if trajectory.dynamic else "quasistatic"),
        "sample_index": np.arange(n), "timestamp": dt * np.arange(n),
        "dt": np.full(n, dt), "load": np.full(n, trajectory.load),
        "temperature": plant["temperature"], "q_cmd": commands, "q_enc": enc["q_enc"],
        "velocity": velocity, "direction": np.sign(velocity).astype(np.int8),
        "T_nominal": fk(commands), "T_measured": met["T_measured"],
        "pose_covariance": met["pose_covariance"], "encoder_time": enc["encoder_time"],
        "encoder_valid": enc["encoder_valid"], "encoder_frozen": enc["encoder_frozen"],
        "metrology_valid": met["metrology_valid"], "orientation_valid": met["orientation_valid"],
        "valid": enc["encoder_valid"] & met["metrology_valid"],
    }
    truth = {
        "T_true": physical, "q_true": plant["q_true"], "q_motor": plant["q_motor"],
        "encoder_count_error": enc["encoder_count_error"], "q_drive": plant["q_drive"],
    }
    return observed, truth


def collect_dataset(seed: int, profile: str = "L2"):
    """Devuelve el registro bruto con huecos y máscaras por instrumento."""
    levels = scenario_for(profile)
    geometry = make_geometry(seed, levels.geometry)
    obs_blocks, truth_blocks = defaultdict(list), defaultdict(list)
    for stream, trajectory in enumerate(trajectory_plan()):
        obs, truth = simulate_trajectory(seed, profile, trajectory, stream=stream, geometry=geometry)
        for key, value in obs.items():
            obs_blocks[key].append(value)
        for key, value in truth.items():
            truth_blocks[key].append(value)
    return ({key: np.concatenate(blocks) for key, blocks in obs_blocks.items()},
            {key: np.concatenate(blocks) for key, blocks in truth_blocks.items()})


def valid_rows(observed, truth):
    """Filtra los dos lados con la misma máscara y conserva índices de adquisición."""
    mask = observed["valid"]
    return ({key: value[mask] for key, value in observed.items()},
            {key: value[mask] for key, value in truth.items()})


def make_dataset(seed: int, profile: str = "L2"):
    """API de calibración de pose completa. Las filas devueltas son válidas y finitas."""
    return valid_rows(*collect_dataset(seed, profile))
