"""Planta sintética de seis servos. Ángulos en rad, pares en N·m y carga en kg."""

from collections import deque
from dataclasses import dataclass, fields

import numpy as np

from .kinematics import JOINT_LIMITS
from .model import scenario_for


@dataclass(frozen=True)
class PlantConfig:
    """Amplitudes de referencia L2. Cero anula el término físico correspondiente."""

    backlash_rad: float = 0.006
    deadband_rad: float = 0.00025
    deadband_asymmetry_rad: float = 0.00015
    hysteresis_rad: float = 0.0009
    hysteresis_travel_rad: float = 0.08
    gear_error: float = 0.0012
    coupling_rad: float = 0.0008
    compliance_rad_per_nm: float = 0.0018
    thermal_rad_per_k: float = 0.00045
    ambient_k: float = 293.15
    heating_k_per_s: float = 0.20
    cooling_time_s: float = 55.0
    servo_bandwidth_rad_s: float = 20.0
    damping_ratio: float = 0.9
    integral_rate_per_s: float = 1.5
    drive_delay_s: float = 0.007
    feedback_delay_s: float = 0.002
    coulomb_nm: float = 0.035
    breakaway_excess_nm: float = 0.025
    viscous_nm_s_per_rad: float = 0.010
    stribeck_speed_rad_s: float = 0.035
    gravity_residual: float = 0.05
    disturbance_nm: float = 0.008
    speed_limit_rad_s: float = 3.0
    effort_limit_nm: float = 6.0
    signal_limit: float = 1.0
    integration_step_s: float = 0.004

    def __post_init__(self):
        for field in fields(self):
            value = getattr(self, field.name)
            if not np.isfinite(value) or value < 0:
                raise ValueError(f"{field.name} must be finite and nonnegative")
        for name in ("hysteresis_travel_rad", "ambient_k", "cooling_time_s",
                     "servo_bandwidth_rad_s", "stribeck_speed_rad_s", "integration_step_s"):
            if getattr(self, name) == 0:
                raise ValueError(f"{name} must be positive")


def _joint_gravity(q, payload):
    """Pares gravitatorios sintéticos proyectados sobre hombro, codo y muñeca."""
    q = np.asarray(q)
    shoulder = q[..., 1]
    elbow = shoulder + q[..., 2]
    wrist = elbow + q[..., 4]
    wrist_torque = 9.81 * (0.05 + payload) * 0.045 * np.cos(wrist)
    elbow_torque = wrist_torque + 9.81 * (0.22 + payload) * 0.16 * np.cos(elbow)
    shoulder_torque = elbow_torque + 9.81 * (0.55 + payload) * 0.18 * np.cos(shoulder)
    torque = np.zeros_like(q)
    torque[..., 1] = shoulder_torque
    torque[..., 2] = elbow_torque
    torque[..., 4] = wrist_torque
    return torque


def _factory_draw(seed):
    rng = np.random.default_rng(np.random.SeedSequence([seed, 17963]))
    return rng.uniform(0.75, 1.25, 6), rng


def realized_backlash_widths(seed, config):
    """Anchos mecánicos de fabricación en rad para severidad unitaria, por eje."""
    axis_factor, _ = _factory_draw(seed)
    return config.backlash_rad * axis_factor


def _servo(targets, payload, dt, severity, cfg, axis_factor, phase, dynamic):
    motor = np.empty_like(targets)
    motor[0] = targets[0]
    torques = np.zeros_like(targets)
    dead_pos = severity * axis_factor * (cfg.deadband_rad + cfg.deadband_asymmetry_rad)
    dead_neg = severity * axis_factor * cfg.deadband_rad
    if not dynamic:
        for i in range(1, len(targets)):
            motor[i] = np.clip(motor[i-1], targets[i] - dead_pos, targets[i] + dead_neg)
        return motor, torques

    # PID a lazo cerrado en coordenadas de salida equivalentes del motor.
    base_inertia = axis_factor * np.array([0.08, 0.10, 0.06, 0.025, 0.025, 0.012])
    load_arm_sq = np.array([0.045, 0.08, 0.028, 0.002, 0.003, 0.001])
    full_scale_nm = axis_factor * np.array([6.0, 8.0, 4.5, 2.4, 2.4, 1.1])
    kp = base_inertia * cfg.servo_bandwidth_rad_s**2
    kd = 2 * cfg.damping_ratio * base_inertia * cfg.servo_bandwidth_rad_s
    ki = kp * cfg.integral_rate_per_s
    substeps = max(1, int(np.ceil(dt / min(cfg.integration_step_s,
                                          0.16 / cfg.servo_bandwidth_rad_s))))
    step = dt / substeps
    drive_delay = int(np.ceil(severity * cfg.drive_delay_s / step))
    feedback_delay = int(np.ceil(severity * cfg.feedback_delay_s / step))
    pos = motor[0].copy()
    vel = np.zeros(6)
    integral = np.zeros(6)
    feedback = deque([(pos, vel)] * (feedback_delay + 1), maxlen=feedback_delay + 1)
    coulomb = severity * axis_factor * cfg.coulomb_nm
    excess = severity * axis_factor * cfg.breakaway_excess_nm
    viscous = severity * axis_factor * cfg.viscous_nm_s_per_rad

    for i in range(1, len(targets)):
        inertia = base_inertia + payload[i-1] * load_arm_sq
        residual_gravity = severity * cfg.gravity_residual * _joint_gravity(pos, payload[i-1])
        for j in range(substeps):
            tick = (i-1) * substeps + j
            reference = targets[max(0, tick - drive_delay) // substeps]
            sensed_pos, sensed_vel = feedback[0]
            error = reference - sensed_pos
            error = error - np.clip(error, -dead_neg, dead_pos)
            request = kp * error + ki * integral - kd * sensed_vel
            signal = np.clip(request / full_scale_nm, -cfg.signal_limit, cfg.signal_limit)
            effort = np.clip(signal * full_scale_nm, -cfg.effort_limit_nm, cfg.effort_limit_nm)
            disturbance = severity * cfg.disturbance_nm * np.sin(2.3 * tick * step + phase)
            net = effort + disturbance - residual_gravity - viscous * vel
            # Actualización de fricción por impulso. La proyección evita cambios
            # espurios de signo en reposo y conserva el umbral de arranque.
            drag = coulomb + excess * np.exp(-(vel / cfg.stribeck_speed_rad_s)**2)
            free_vel = vel + step * net / inertia
            slip_vel = np.sign(free_vel) * np.maximum(abs(free_vel) - step * drag / inertia, 0)
            vel = np.clip(slip_vel, -cfg.speed_limit_rad_s, cfg.speed_limit_rad_s)
            free_pos = pos + step * vel
            pos = np.clip(free_pos, JOINT_LIMITS[:, 0], JOINT_LIMITS[:, 1])
            blocked = free_pos != pos
            # Integración condicional frente a saturación de esfuerzo, velocidad o tope.
            windup = ((request - effort) * error > 1e-12) | ((slip_vel - vel) * error > 0)
            windup |= blocked & (vel * error > 0)
            integral += np.where(windup, 0, step * error)
            vel = np.where(blocked, 0.0, vel)
            feedback.append((pos, vel))
        motor[i] = pos
        torques[i] = effort
    return motor, torques


def simulate_commands(seed, commands, severity, *, dynamic=False, dt=0.05, load=0.3,
                      config=None):
    """Ejecuta una trayectoria desde reposo, con la primera orden ya alcanzada.

    La severidad mecánica admite un factor numérico o una etiqueta L0–L4.
    L0/L1 usan actuación ideal. La carga puede ser escalar o por muestra.
    En dinámico, la orden i está vigente desde i·dt. En cuasiestático se
    registra el punto asentado de cada orden, conservando estado mecánico y
    usando dt como intervalo entre lecturas para la evolución térmica.
    q_motor expresa el giro del motor referido a la relación nominal.
    """
    if isinstance(severity, str):
        severity = scenario_for(severity).transmission
    if not np.isfinite(severity) or severity < 0 or not np.isfinite(dt) or dt <= 0:
        raise ValueError("severity must be nonnegative and dt positive, both finite")
    cfg = PlantConfig() if config is None else config
    commands = np.asarray(commands, dtype=float)
    if commands.ndim != 2 or commands.shape[1] != 6 or not np.all(np.isfinite(commands)):
        raise ValueError("commands must be a finite (n,6) array")
    payload = np.broadcast_to(np.asarray(load, dtype=float), (len(commands),))
    if not np.all(np.isfinite(payload)) or np.any(payload < 0):
        raise ValueError("load must be finite and nonnegative")
    targets = np.clip(commands, JOINT_LIMITS[:, 0], JOINT_LIMITS[:, 1])
    temperature = np.full(len(commands), cfg.ambient_k)
    if severity == 0 or len(commands) == 0:
        motor = targets.copy()
        drive = targets.copy()
        true = targets.copy()
        torque = np.zeros_like(targets)
    else:
        axis_factor, rng = _factory_draw(seed)
        gear_ratio = 1 + severity * cfg.gear_error * rng.uniform(-1, 1, 6)
        coupling = severity * cfg.coupling_rad * rng.uniform(-1, 1, 6)
        thermal_slope = severity * cfg.thermal_rad_per_k * rng.uniform(-1, 1, 6)
        phase = rng.uniform(0, 2*np.pi, 6)
        motor, torque = _servo(targets, payload, dt, severity, cfg, axis_factor, phase, dynamic)
        geared = gear_ratio * motor
        half_gap = 0.5 * severity * cfg.backlash_rad * axis_factor
        drive = np.empty_like(targets)
        drive[0] = geared[0]
        hysteresis = np.zeros_like(targets)
        cooling = -np.expm1(-dt / cfg.cooling_time_s)
        for i in range(1, len(targets)):
            drive[i] = np.clip(drive[i-1], geared[i] - half_gap, geared[i] + half_gap)
            travel = drive[i] - drive[i-1]
            fraction = -np.expm1(-abs(travel) / cfg.hysteresis_travel_rad)
            hysteresis[i] = hysteresis[i-1] + fraction * (np.sign(travel) - hysteresis[i-1])
            activity = np.mean(np.minimum(abs(motor[i] - motor[i-1]) / dt, 3.0))
            equilibrium = cfg.ambient_k + cfg.cooling_time_s * cfg.heating_k_per_s * activity
            temperature[i] = temperature[i-1] + cooling * (equilibrium - temperature[i-1])
        true = drive - severity * cfg.hysteresis_rad * axis_factor * hysteresis
        true += coupling * np.sin(drive[:, [1, 0, 1, 2, 3, 4]])
        true -= severity * cfg.compliance_rad_per_nm * axis_factor * _joint_gravity(drive, payload)
        true += (temperature - cfg.ambient_k)[:, None] * thermal_slope
        true = np.clip(true, JOINT_LIMITS[:, 0], JOINT_LIMITS[:, 1])
    velocity = np.zeros_like(true)
    velocity[1:] = np.diff(true, axis=0) / dt
    return {"q_motor": motor, "q_true": true, "temperature": temperature,
            "q_drive": drive, "velocity": velocity, "torque": torque,
            "q_cmd_effective": targets}
