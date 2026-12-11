"""Sensado sintético. Las magnitudes angulares se expresan en radianes."""

from dataclasses import dataclass, replace

import numpy as np
from scipy.spatial.transform import Rotation


@dataclass(frozen=True)
class EncoderConfig:
    """Modelo de encoder referido a la salida de la reductora, incluso en el motor.

    Los valores por defecto permiten examinar un efecto por vez. Las dispersiones
    de fabricación se sortean una vez por robot. Las probabilidades se refieren
    a una muestra, salvo missed_pulse_probability, que se refiere a un flanco.
    """

    mounting: str = "motor"
    counts_per_revolution: int | None = None
    bias_std: float = 0.0
    scale_std: float = 0.0
    periodic_amplitude: float = 0.0
    periodic_harmonic: int = 4
    drift_std_per_s: float = 0.0
    white_std: float = 0.0
    correlated_std: float = 0.0
    correlation_time_s: float = 0.15
    missed_pulse_probability: float = 0.0
    spurious_rate_hz: float = 0.0
    dropout_probability: float = 0.0
    freeze_probability: float = 0.0
    freeze_samples: int = 2
    latency_s: float = 0.0
    jitter_s: float = 0.0
    outlier_probability: float = 0.0
    outlier_std: float = 0.015


BENCH_ENCODER = EncoderConfig(
    counts_per_revolution=16384, bias_std=5e-4, scale_std=1.5e-4,
    periodic_amplitude=1.8e-4, drift_std_per_s=2e-6, white_std=1.4e-4,
    correlated_std=1.0e-4, missed_pulse_probability=2e-5, spurious_rate_hz=.02,
    dropout_probability=.006, freeze_probability=.003, outlier_probability=.002,
)
DYNAMIC_ENCODER = replace(BENCH_ENCODER, latency_s=.005, jitter_s=.0015)


def _rng(seed, component, stream, effect):
    # La identificación explícita evita cambios al añadir o desactivar efectos.
    return np.random.default_rng(np.random.SeedSequence([seed, component, stream, effect]))


def _probability(value, severity):
    if not np.isfinite(value) or not 0 <= value <= 1:
        raise ValueError("probability must be between zero and one")
    return min(float(value) * severity, 1.0)


def _positive_scale(severity):
    if not np.isfinite(severity) or severity < 0:
        raise ValueError("severity must be nonnegative and finite")


def _encoder_config(config, dynamic):
    if config is None:
        config = DYNAMIC_ENCODER if dynamic else BENCH_ENCODER
    if config.mounting not in {"motor", "output"}:
        raise ValueError("mounting must be 'motor' or 'output'")
    scales = (
        config.bias_std, config.scale_std, config.periodic_amplitude,
        config.drift_std_per_s, config.white_std, config.correlated_std,
        config.spurious_rate_hz, config.latency_s, config.jitter_s, config.outlier_std,
    )
    if not np.all(np.isfinite(scales)) or min(scales) < 0:
        raise ValueError("encoder dispersions and delays must be finite and nonnegative")
    if not np.isfinite(config.correlation_time_s) or config.correlation_time_s <= 0:
        raise ValueError("correlation time must be positive")
    integers = (int, np.integer)
    if not isinstance(config.freeze_samples, integers) or config.freeze_samples < 1:
        raise ValueError("freeze_samples must be a positive integer")
    counts = config.counts_per_revolution
    if counts is None:
        if config.missed_pulse_probability or config.spurious_rate_hz:
            raise ValueError("pulse faults require counts_per_revolution")
    elif not isinstance(counts, integers) or counts < 1:
        raise ValueError("counts_per_revolution must be a positive integer")
    if not isinstance(config.periodic_harmonic, integers) or config.periodic_harmonic < 1:
        raise ValueError("periodic_harmonic must be a positive integer")
    return config


def sense_encoders(seed, q_motor, q_true, severity, *, stream=0, dt=.05,
                   config=None, dynamic=False):
    """Adquiere una trayectoria y reinicia el contador en su primera posición.

    Los huecos son NaN. Una lectura congelada repite la última lectura entregada
    y también se marca inválida. encoder_count_error es un diagnóstico reservado
    para evaluación. encoder_time es el tiempo virtual de la captura entregada.
    """
    _positive_scale(severity)
    config = _encoder_config(config, dynamic)
    q_motor, q_true = np.asarray(q_motor, dtype=float), np.asarray(q_true, dtype=float)
    if (q_motor.ndim != 2 or q_motor.shape[1] != 6 or not len(q_motor)
            or q_true.shape != q_motor.shape
            or not np.isfinite(q_motor).all() or not np.isfinite(q_true).all()):
        raise ValueError("expected two finite nonempty arrays of shape (n,6)")
    if not np.isfinite(dt) or dt <= 0:
        raise ValueError("dt must be positive and finite")
    source = q_motor if config.mounting == "motor" else q_true
    n = len(source)
    time = dt * np.arange(n)
    capture = time.copy()
    angles = source.copy()
    count_error = np.zeros((n, 6), dtype=np.int64)
    missed = _probability(config.missed_pulse_probability, severity)
    dropout = _probability(config.dropout_probability, severity)
    freeze = _probability(config.freeze_probability, severity)
    outliers = _probability(config.outlier_probability, severity)

    def rng(effect):
        return _rng(seed, 2, stream, effect)

    if severity:
        # La captura ocurre antes de publicar la lectura. Interpolar presupone
        # movimiento lineal entre puntos; las capturas conservan orden temporal.
        if config.latency_s or config.jitter_s:
            delay = severity * (config.latency_s + config.jitter_s * rng(1).normal(size=n))
            capture = np.maximum.accumulate(np.clip(time - np.maximum(delay, 0), 0, time))
            angles = np.column_stack([np.interp(capture, time, q) for q in source.T])
        # Los coeficientes de cada eje son propios del robot y comunes a sus trayectorias.
        factory = _rng(seed, 1, 0, 0)
        bias, scale, slope = factory.normal(size=(3, 6))
        phase = factory.uniform(-np.pi, np.pi, size=6)
        angles += severity * (
            config.bias_std * bias + config.scale_std * scale * angles
            + config.periodic_amplitude * np.sin(config.periodic_harmonic * angles + phase)
            + config.drift_std_per_s * capture[:, None] * slope
        )
        if config.counts_per_revolution:
            tick = 2 * np.pi / config.counts_per_revolution
            counts = np.rint(angles / tick).astype(np.int64)
            increments = np.diff(counts, axis=0, prepend=counts[:1])
            error = -np.sign(increments) * rng(2).binomial(abs(increments), missed)
            # Dos procesos independientes representan flancos espurios de signo opuesto.
            rate = severity * dt * config.spurious_rate_hz / 2
            pulse_rng = rng(3)
            error += pulse_rng.poisson(rate, counts.shape) - pulse_rng.poisson(rate, counts.shape)
            error[0] = 0
            count_error = np.cumsum(error, axis=0)
            angles = (counts + count_error) * tick
        # El ruido de lectura se incorpora antes de redondear a la rejilla de salida.
        if config.white_std:
            angles += severity * config.white_std * rng(4).normal(size=angles.shape)
        if config.correlated_std:
            noise = rng(5).normal(size=angles.shape)
            persistence = np.exp(-dt / config.correlation_time_s)
            innovation = np.sqrt(-np.expm1(-2 * dt / config.correlation_time_s))
            for i in range(1, n):
                noise[i] = persistence * noise[i - 1] + innovation * noise[i]
            angles += severity * config.correlated_std * noise
        if outliers:
            outlier_rng = rng(6)
            flags = outlier_rng.random(angles.shape) < outliers
            angles += flags * (severity * config.outlier_std * outlier_rng.normal(size=angles.shape))
        if config.counts_per_revolution:
            angles = np.rint(angles / tick) * tick

    lost = rng(7).random(n) < dropout
    triggers = rng(8).random(n) < freeze
    frozen = np.zeros(n, dtype=bool)
    last, remaining = None, 0
    for i in range(n):
        if last is not None and not remaining and triggers[i]:
            remaining = config.freeze_samples
        if lost[i]:
            angles[i] = np.nan
            capture[i] = np.nan
        elif remaining:
            angles[i] = angles[last]
            capture[i] = capture[last]
            frozen[i] = True
        else:
            last = i
        remaining = max(0, remaining - 1)
    return {
        "q_enc": angles, "encoder_valid": ~(lost | frozen), "encoder_time": capture,
        "encoder_dropped": lost, "encoder_frozen": frozen, "encoder_count_error": count_error,
    }


_ZERO6 = (0.,) * 6


@dataclass(frozen=True)
class MetrologyConfig:
    """Ruido aditivo de posición y rotación espacial en ejes del instrumento.

    covariance admite una matriz semidefinida positiva 6×6 en el orden
    [x,y,z,rx,ry,rz] (m, rad). Reemplaza la diagonal que define noise_std.
    occlusion_box contiene esquinas mínima y máxima en el marco instrumental (m).
    """

    position_only: bool = False
    base_from_tracker: tuple | None = None
    noise_std: tuple = _ZERO6
    covariance: tuple | None = None
    bias_std: tuple = _ZERO6
    position_resolution_m: float = 0.
    rotation_resolution_rad: float = 0.
    dropout_probability: float = 0.
    occlusion_box: tuple | None = None
    outlier_probability: float = 0.
    outlier_std: tuple = (.004, .004, .008, .008, .008, .012)


_TRACKER = (
    (.8, -.6, 0., .48), (.6, .8, 0., -.42), (0., 0., 1., .58), (0., 0., 0., 1.),
)
OPTICAL_METROLOGY = MetrologyConfig(
    base_from_tracker=_TRACKER,
    noise_std=(.00015, .00020, .00045, .00060, .00075, .0012),
    bias_std=(.00008, .00010, .00018, .00025, .00025, .00040),
    dropout_probability=.008, outlier_probability=.003,
)
METROLOGY_PRESETS = {
    "ideal": MetrologyConfig(),
    "position": MetrologyConfig(position_only=True, noise_std=(.0003,) * 3 + (0.,) * 3),
    "pose": MetrologyConfig(noise_std=(.00025,) * 3 + (.0008,) * 3),
    "optical": OPTICAL_METROLOGY,
    "low_cost": replace(OPTICAL_METROLOGY, position_resolution_m=.001,
                        rotation_resolution_rad=.003, dropout_probability=.03),
}


def _std_vector(vector):
    vector = np.asarray(vector, dtype=float)
    if vector.shape != (6,) or not np.isfinite(vector).all() or np.any(vector < 0):
        raise ValueError("expected six finite nonnegative standard deviations")
    return vector


def _in_se3(matrices):
    rotations = matrices[..., :3, :3]
    return (np.isfinite(matrices).all()
            and np.allclose(matrices[..., 3, :], [0, 0, 0, 1], rtol=0., atol=1e-9)
            and np.allclose(rotations.swapaxes(-1, -2) @ rotations, np.eye(3), rtol=0., atol=1e-8)
            and np.allclose(np.linalg.det(rotations), 1., rtol=0., atol=1e-8))


def measure_poses(seed, T_true, severity, *, stream=0, config=None):
    """Mide en el instrumento y devuelve poses registradas en el marco de base.

    metrology_valid indica si existe medición de posición. orientation_valid
    además requiere un instrumento de pose. En modo solo posición la orientación
    se deja en NaN. pose_covariance expresa el ruido gaussiano de lectura en base,
    condicionado a una captura sin valores atípicos y al registro correcto del marco.
    """
    _positive_scale(severity)
    if config is None:
        config = OPTICAL_METROLOGY
    elif isinstance(config, str):
        config = METROLOGY_PRESETS[config]
    poses = np.asarray(T_true, dtype=float)
    if poses.ndim != 3 or poses.shape[1:] != (4, 4) or not len(poses) or not _in_se3(poses):
        raise ValueError("T_true must be a nonempty (n,4,4) array of rigid transforms")
    n = len(poses)
    frame = np.eye(4) if config.base_from_tracker is None else np.asarray(config.base_from_tracker)
    if frame.shape != (4, 4) or not _in_se3(frame):
        raise ValueError("base_from_tracker must be a rigid transform")
    tracker_poses = np.linalg.inv(frame) @ poses
    bias_std, outlier_std = _std_vector(config.bias_std), _std_vector(config.outlier_std)
    covariance = (np.diag(_std_vector(config.noise_std) ** 2) if config.covariance is None
                  else np.asarray(config.covariance, dtype=float))
    if (covariance.shape != (6, 6) or not np.isfinite(covariance).all()
            or not np.allclose(covariance, covariance.T, rtol=1e-10, atol=1e-18)):
        raise ValueError("expected symmetric 6x6 covariance matrix")
    variances, axes = np.linalg.eigh(covariance)
    if variances[0] < -1e-12 * max(variances[-1], np.finfo(float).tiny):
        raise ValueError("covariance must be positive semidefinite")
    for step in (config.position_resolution_m, config.rotation_resolution_rad):
        if not np.isfinite(step) or step < 0:
            raise ValueError("resolution must be finite and nonnegative")
    outlier_probability = _probability(config.outlier_probability, severity)
    dropout_probability = _probability(config.dropout_probability, severity)
    measured = poses.copy()
    if severity:
        # Realización instrumental fija en todas las trayectorias del mismo robot.
        bias = bias_std * _rng(seed, 3, 0, 0).normal(size=6)
        white = _rng(seed, 4, stream, 0).normal(size=(n, 6))
        noise = (white * np.sqrt(np.maximum(variances, 0))) @ axes.T
        outlier_rng = _rng(seed, 4, stream, 1)
        unusual = outlier_rng.random(n) < outlier_probability
        noise += unusual[:, None] * outlier_std * outlier_rng.normal(size=(n, 6))
        perturbation = severity * (noise + bias)
        readings = tracker_poses.copy()
        readings[:, :3, 3] += perturbation[:, :3]
        orientations = Rotation.from_rotvec(perturbation[:, 3:]) * Rotation.from_matrix(
            tracker_poses[:, :3, :3])
        if config.position_resolution_m:
            step = config.position_resolution_m
            readings[:, :3, 3] = np.rint(readings[:, :3, 3] / step) * step
        if config.rotation_resolution_rad:
            step = config.rotation_resolution_rad
            orientations = Rotation.from_rotvec(np.rint(orientations.as_rotvec() / step) * step)
        readings[:, :3, :3] = orientations.as_matrix()
        measured = frame @ readings
    valid = _rng(seed, 4, stream, 2).random(n) >= dropout_probability
    if config.occlusion_box is not None:
        box = np.asarray(config.occlusion_box)
        if box.shape != (2, 3) or not np.isfinite(box).all() or np.any(box[0] > box[1]):
            raise ValueError("occlusion_box requires ordered 3D corners")
        position = tracker_poses[:, :3, 3]
        if severity:
            valid &= ~np.all((position >= box[0]) & (position <= box[1]), axis=1)
    measured[~valid] = np.nan
    orientation_valid = valid.copy()
    if config.position_only:
        measured[:, :3, :3] = np.nan
        orientation_valid[:] = False
    basis = np.kron(np.eye(2), frame[:3, :3])
    base_covariance = (basis @ covariance @ basis.T) * severity**2
    if config.position_only:
        base_covariance[3:, :] = np.nan
        base_covariance[:, 3:] = np.nan
    return {
        "T_measured": measured, "metrology_valid": valid, "orientation_valid": orientation_valid,
        "pose_covariance": np.broadcast_to(base_covariance, (n, 6, 6)),
    }
