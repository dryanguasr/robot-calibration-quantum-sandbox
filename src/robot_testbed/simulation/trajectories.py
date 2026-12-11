"""Diseño nominal común para comparar realizaciones y severidades por pares."""

from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from scipy.stats import qmc

from .kinematics import JOINT_LIMITS, fk, inverse_kinematics

DESIGN_SEED = 41731
FAMILIES = ("random", "latin_hypercube", "point_to_point", "sinusoid", "reversal",
            "repeated_approach", "cartesian_line", "cartesian_circle")


@dataclass(frozen=True)
class Trajectory:
    group: str
    split: str
    family: str
    commands: np.ndarray
    dt: float
    load: float
    dynamic: bool


def _cartesian_commands(family, rng):
    q = np.array([0.15, 0.45, -0.9, 0.25, 0.75, -0.3]) + rng.uniform(-0.18, 0.18, 6)
    target = fk(q)
    origin = target[:3, 3].copy()
    u = np.linspace(0, 1, 20)
    if family == "cartesian_line":
        offsets = u[:, None] * np.array([-0.022, 0.012, 0.015])
    else:
        theta = 2 * np.pi * u
        offsets = 0.012 * np.column_stack((np.cos(theta) - 1, np.sin(theta), 0 * u))
    commands = [q]
    for displacement in offsets[1:]:
        target[:3, 3] = origin + displacement
        result = inverse_kinematics(target, commands[-1])
        if not result.success:
            raise RuntimeError(f"IK falló en {family}: {result.message}")
        commands.append(result.x)
    return np.array(commands)


def _joint_commands(family, rng):
    if family in ("random", "latin_hypercube"):
        if family == "random":
            unit = rng.uniform(size=(24, 6))
        else:
            unit = qmc.LatinHypercube(d=6, seed=rng).random(24)
        return qmc.scale(unit, 0.62 * JOINT_LIMITS[:, 0], 0.62 * JOINT_LIMITS[:, 1])
    center = rng.uniform(-0.55, 0.55, 6)
    amplitude = rng.uniform(0.08, 0.42, 6)
    u = np.linspace(0, 1, 32)
    if family == "point_to_point":
        blend = u**3 * (10 + u * (-15 + 6 * u))
        return center + (2 * blend - 1)[:, None] * amplitude
    if family == "sinusoid":
        phase = rng.uniform(-np.pi, np.pi, 6)
        return center + amplitude * np.sin(2 * np.pi * u[:, None] + phase)
    if family == "reversal":
        triangle = np.interp(u, [0, 0.25, 0.75, 1], [0, 1, -1, 0])
        return center + triangle[:, None] * amplitude
    # El centro se repite alternando la entrada desde arriba y desde abajo.
    approach = np.tile([-1.0, 0.0, 1.0, 0.0], 5)
    return center + approach[:, None] * amplitude


@lru_cache(maxsize=1)
def trajectory_plan():
    """32 trayectorias. Cada visita repetida pertenece a la misma partición."""
    trajectories = []
    for panel, split in enumerate(("train", "train", "validation", "test")):
        for family_index, family in enumerate(FAMILIES):
            rng = np.random.default_rng(np.random.SeedSequence([DESIGN_SEED, panel, family_index]))
            if family.startswith("cartesian_"):
                commands = _cartesian_commands(family, rng)
            else:
                commands = _joint_commands(family, rng)
            commands.setflags(write=False)
            dynamic = family in ("point_to_point", "sinusoid")
            dt = (0.08, 0.06, 0.09, 0.07)[panel] if dynamic else (1.0, 0.85, 1.15, 0.95)[panel]
            load = (0.30, 0.53, 0.19, 0.42)[panel] + 0.008 * family_index
            trajectories.append(Trajectory(f"p{panel}-{family}", split, family,
                                           commands, dt, load, dynamic))
    return tuple(trajectories)
