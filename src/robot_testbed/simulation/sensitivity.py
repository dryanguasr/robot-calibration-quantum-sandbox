"""Sensibilidad cuasiestática a la holgura aislada del hombro."""

from dataclasses import replace

import numpy as np

from .kinematics import fk, singularity_metrics
from .plant import PlantConfig, realized_backlash_widths, simulate_commands


SHOULDER_TARGET_RAD = (0.20, 0.0, -0.85, 0.35, 0.75, -0.25)
PRELOAD_RAD = 0.1


def isolated_sensitivity(seeds):
    """Mide el ancho de holgura entre dos llegadas a q2=0 y su efecto en el TCP.

    Ambas ramas parten del mismo estado en reposo con la holgura centrada.
    Una excursión de +0.1 o −0.1 rad engrana el flanco correspondiente antes
    de regresar al objetivo. La geometría es nominal y la adquisición ideal.
    measured_width_rad es la separación articular entre ambas ramas.
    """
    cfg = PlantConfig(deadband_rad=0, deadband_asymmetry_rad=0, hysteresis_rad=0,
                      gear_error=0, coupling_rad=0, compliance_rad_per_nm=0,
                      thermal_rad_per_k=0, heating_k_per_s=0, drive_delay_s=0,
                      feedback_delay_s=0, coulomb_nm=0, breakaway_excess_nm=0,
                      viscous_nm_s_per_rad=0, gravity_residual=0, disturbance_nm=0)
    target = np.array(SHOULDER_TARGET_RAD)
    condition = float(singularity_metrics(target)["condition"])
    descending = np.tile(target, (3, 1))
    ascending = descending.copy()
    descending[1, 1] += PRELOAD_RAD
    ascending[1, 1] -= PRELOAD_RAD
    rows = []
    for seed in seeds:
        for multiplier in (0.0, 0.5, 1.0, 2.0):
            case = replace(cfg, backlash_rad=cfg.backlash_rad * multiplier)
            endpoints = []
            for commands in (descending, ascending):
                state = simulate_commands(seed, commands, 1.0, config=case, load=0)
                endpoints.append(state["q_true"][-1])
            poses = fk(np.stack(endpoints))
            separation = np.linalg.norm(poses[0, :3, 3] - poses[1, :3, 3])
            rows.append({
                "seed": int(seed), "joint": 2, "multiplier": multiplier,
                "reference_width_rad": float(case.backlash_rad),
                "expected_width_rad": float(realized_backlash_widths(seed, case)[1]),
                "measured_width_rad": float(endpoints[0][1] - endpoints[1][1]),
                "descending_q2_rad": float(endpoints[0][1]),
                "ascending_q2_rad": float(endpoints[1][1]),
                "tcp_separation_mm": float(1e3 * separation),
                "target_condition": condition,
            })
    return rows
