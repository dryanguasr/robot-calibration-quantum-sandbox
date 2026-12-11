"""Compensación causal de velocidad en coordenadas articulares, en unidades SI."""

import numpy as np

from robot_testbed.simulation.kinematics import JOINT_LIMITS


MAX_CORRECTION_RAD = 0.10


def _trajectory(commands):
    samples = np.asarray(commands, dtype=float)
    if samples.ndim != 2 or samples.shape[1] != 6 or not len(samples) or not np.isfinite(samples).all():
        raise ValueError("Se requiere una trayectoria articular finita y no vacía de forma (n, 6).")
    return samples


def _seconds(value, name, *, allow_zero=False):
    seconds = float(value)
    if not np.isfinite(seconds) or seconds < 0 or (seconds == 0 and not allow_zero):
        raise ValueError(f"Se requiere un valor válido en segundos para {name}.")
    return seconds


def command_with_lead(reference, offsets, dt, lead_s):
    """Combina offset estático y avance causal acotado.

    En la primera muestra la corrección dinámica vale cero. La diferencia
    hacia atrás usa el historial de la referencia original sin compensar.
    """
    reference = _trajectory(reference)
    offsets = np.asarray(offsets, dtype=float)
    if offsets.shape != (6,) or not np.isfinite(offsets).all():
        raise ValueError("Se requieren seis offsets articulares finitos.")
    dt = _seconds(dt, "dt")
    lead_s = _seconds(lead_s, "lead_s", allow_zero=True)
    change = np.diff(reference, axis=0, prepend=reference[:1])
    proposed_correction = change * lead_s / dt
    correction = np.clip(proposed_correction, -MAX_CORRECTION_RAD, MAX_CORRECTION_RAD)
    requested = reference - offsets + correction
    commands = np.clip(requested, JOINT_LIMITS[:, 0], JOINT_LIMITS[:, 1])
    return commands, {
        "n_correction_clipped": int(np.count_nonzero(correction != proposed_correction)),
        "n_joint_limit_clipped": int(np.count_nonzero(commands != requested)),
    }


def hold_reference(commands, dt, seconds=1.0):
    """Añade al menos el reposo solicitado. Se aplica antes de compensar."""
    commands = _trajectory(commands)
    dt = _seconds(dt, "dt")
    seconds = _seconds(seconds, "seconds", allow_zero=True)
    n_hold = int(np.ceil(seconds / dt))
    return np.concatenate((commands, np.repeat(commands[-1:], n_hold, axis=0)))
