"""Acoplamiento de la planta y el modelo geométrico. Todas las unidades son SI."""

from dataclasses import dataclass

import numpy as np

from .kinematics import fk, make_geometry


@dataclass(frozen=True)
class Scenario:
    geometry: float
    transmission: float
    encoder: float
    metrology: float


SCENARIOS = {
    "L0": Scenario(0, 0, 0, 0),
    "L1": Scenario(0.40, 0, 0.35, 0.35),
    "L2": Scenario(1, 1, 1, 1),
    "L3": Scenario(2, 2, 2, 2),
    "L4": Scenario(4, 4, 4, 4),
}


def scenario_for(profile):
    if profile not in SCENARIOS:
        raise ValueError(f"Perfil desconocido {profile!r}. Opciones: {tuple(SCENARIOS)}")
    return SCENARIOS[profile]


def evaluate_commands(seed: int, commands, profile: str = "L2"):
    """Ejecuta una secuencia cuasiestática asentada con carga de 0.3 kg.

    Cada llamada arranca la misma realización en reposo en la primera consigna.
    La holgura mantiene su historia dentro de la secuencia. La pose se expresa
    en el marco de referencia del laboratorio, sin pasar por la metrología.
    """
    from .plant import simulate_commands

    scenario = scenario_for(profile)
    commands = np.asarray(commands, dtype=float)
    if commands.ndim != 2 or commands.shape[1] != 6:
        raise ValueError("Se espera commands con forma (n,6).")
    geometry = make_geometry(seed, scenario.geometry)
    state = simulate_commands(seed, commands, scenario.transmission, dynamic=False,
                              dt=1.0, load=0.3)
    return fk(state["q_true"], geometry)
