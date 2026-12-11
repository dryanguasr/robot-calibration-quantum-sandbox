"""Cinemática DH estándar de un brazo 6R sintético. Unidades SI y vectores columna."""

from dataclasses import dataclass

import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation


def _fixed_array(value, shape):
    data = np.array(value, dtype=float, copy=True)
    if data.shape != shape or not np.isfinite(data).all():
        raise ValueError(f"Se esperaba un arreglo finito de dimensiones {shape}.")
    data.setflags(write=False)
    return data


def _check_transform(matrix):
    if matrix.shape != (4, 4) or not np.isfinite(matrix).all():
        raise ValueError("La transformación debe ser una matriz 4 × 4 finita.")
    rotation = matrix[:3, :3]
    if not (np.allclose(matrix[3], [0, 0, 0, 1], rtol=0, atol=1e-10)
            and np.allclose(rotation.T @ rotation, np.eye(3), rtol=0, atol=1e-8)
            and abs(np.linalg.det(rotation) - 1) < 1e-8):
        raise ValueError("La transformación debe pertenecer a SE(3).")


@dataclass(frozen=True, eq=False)
class Geometry:
    """Columnas DH y marcos rígidos mundo→base y brida→TCP (poses en el marco padre)."""

    a: np.ndarray
    d: np.ndarray
    alpha: np.ndarray
    offset: np.ndarray
    base: np.ndarray
    tool: np.ndarray

    def __post_init__(self):
        for name in ("a", "d", "alpha", "offset", "base", "tool"):
            shape = (4, 4) if name in ("base", "tool") else (6,)
            array = _fixed_array(getattr(self, name), shape)
            if shape == (4, 4):
                _check_transform(array)
            object.__setattr__(self, name, array)


def _transform(translation, rotation_vector):
    result = np.eye(4)
    result[:3, :3] = Rotation.from_rotvec(rotation_vector).as_matrix()
    result[:3, 3] = translation
    return result


NOMINAL = Geometry(
    a=[0.0, 0.24, 0.19, 0.0, 0.0, 0.0],
    d=[0.23, 0.0, 0.0, 0.04, 0.0, 0.05],
    alpha=[np.pi / 2, 0.0, np.pi / 2, -np.pi / 2, np.pi / 2, 0.0],
    offset=np.zeros(6),
    base=np.eye(4),
    tool=_transform([0, 0, 0.03], [0, 0, 0]),
)
_limits = np.deg2rad([170, 110, 140, 170, 110, 175])
JOINT_LIMITS = _fixed_array(np.column_stack((-_limits, _limits)), (6, 2))


@dataclass(frozen=True)
class GeometryNoise:
    """Desviaciones estándar por componente en m o rad para severidad unitaria."""

    a: float = 0.0007
    d: float = 0.0005
    alpha: float = 0.0015
    offset: float = 0.004
    base_translation: float = 0.0006
    base_rotation: float = 0.0015
    tool_translation: float = 0.0008
    tool_rotation: float = 0.002


def make_geometry(seed, severity, noise=GeometryNoise(), nominal=NOMINAL):
    """Realización fija de fabricación y montaje. Un cero desactiva cada componente."""
    scales = np.asarray(list(vars(noise).values()))
    if not np.isfinite(severity) or severity < 0 or not np.isfinite(scales).all() or (scales < 0).any():
        raise ValueError("Las magnitudes de perturbación deben ser finitas y no negativas.")
    if severity == 0:
        return nominal
    rng = np.random.default_rng(np.random.SeedSequence(seed, spawn_key=(1041,)))

    def draw(scale, size):
        return severity * scale * rng.standard_normal(size)

    return Geometry(
        a=nominal.a + draw(noise.a, 6),
        d=nominal.d + draw(noise.d, 6),
        alpha=nominal.alpha + draw(noise.alpha, 6),
        offset=nominal.offset + draw(noise.offset, 6),
        base=nominal.base @ _transform(draw(noise.base_translation, 3), draw(noise.base_rotation, 3)),
        tool=nominal.tool @ _transform(draw(noise.tool_translation, 3), draw(noise.tool_rotation, 3)),
    )


def _joints(q):
    q = np.asarray(q, dtype=float)
    if q.shape[-1:] != (6,) or not np.isfinite(q).all():
        raise ValueError("Las articulaciones deben ser finitas con dimensión final 6.")
    return q


def _frames(q, geometry):
    """Genera los marcos de la base, los seis eslabones y el TCP, en el mundo."""
    q = _joints(q)
    angle = q + geometry.offset
    cos_theta, sin_theta = np.cos(angle), np.sin(angle)
    cos_alpha, sin_alpha = np.cos(geometry.alpha), np.sin(geometry.alpha)
    shape = (*q.shape[:-1], 4, 4)
    current = np.broadcast_to(geometry.base, shape)
    yield current
    link = np.zeros(shape)
    link[..., 3, 3] = 1.0
    for i in range(6):
        ct, st = cos_theta[..., i], sin_theta[..., i]
        ca, sa = cos_alpha[i], sin_alpha[i]
        link[..., 0, 0] = ct
        link[..., 0, 1] = -st * ca
        link[..., 0, 2] = st * sa
        link[..., 0, 3] = geometry.a[i] * ct
        link[..., 1, 0] = st
        link[..., 1, 1] = ct * ca
        link[..., 1, 2] = -ct * sa
        link[..., 1, 3] = geometry.a[i] * st
        link[..., 2, 1] = sa
        link[..., 2, 2] = ca
        link[..., 2, 3] = geometry.d[i]
        current = current @ link
        yield current
    yield current @ geometry.tool


def fk(q, geometry=NOMINAL):
    """Pose del TCP en el marco mundo; (...,6) rad → (...,4,4)."""
    *_, tcp = _frames(q, geometry)
    return tcp


def joint_points(q, geometry=NOMINAL):
    """Devuelve los ocho orígenes DH (base, seis marcos y TCP) en metros."""
    return np.stack([frame[..., :3, 3] for frame in _frames(q, geometry)], axis=-2)


def _joint_twists(frames):
    axes = frames[..., :-2, :3, 2]
    lever = frames[..., -1:, :3, 3] - frames[..., :-2, :3, 3]
    return np.concatenate((np.cross(axes, lever), axes), axis=-1).swapaxes(-1, -2)


def geometric_jacobian(q, geometry=NOMINAL):
    """Velocidad lineal del TCP y angular, ambas en el mundo; forma (...,6,6)."""
    return _joint_twists(np.stack(list(_frames(q, geometry)), axis=-3))


def parameter_jacobian(q, geometry=NOMINAL, parameters=("offset", "a", "d", "alpha")):
    """Jacobiano de sensibilidad DH apilado por bloques, cada uno de seis columnas.

    Cada columna contiene dp/dθ y la velocidad angular espacial de la orientación.
    Un bloque angular se expresa por radián y un bloque lineal por metro.
    """
    frames = np.stack(list(_frames(q, geometry)), axis=-3)
    if isinstance(parameters, str):
        parameters = (parameters,)
    blocks = []
    for name in parameters:
        if name == "offset":
            blocks.append(_joint_twists(frames))
            continue
        if name not in {"a", "d", "alpha"}:
            raise ValueError(f"Grupo de parámetros DH desconocido: {name}")
        axes = frames[..., :-2, :3, 2] if name == "d" else frames[..., 1:-1, :3, 0]
        if name == "alpha":
            lever = frames[..., -1:, :3, 3] - frames[..., 1:-1, :3, 3]
            linear, angular = np.cross(axes, lever), axes
        else:
            linear, angular = axes, np.zeros_like(axes)
        blocks.append(np.concatenate((linear, angular), axis=-1).swapaxes(-1, -2))
    if not blocks:
        raise ValueError("Se requiere al menos un grupo de parámetros.")
    return np.concatenate(blocks, axis=-1)


def singularity_metrics(q, geometry=NOMINAL, length_scale=0.25, threshold=1e-3):
    """SVD del Jacobiano con filas lineales divididas por una longitud de referencia.

    Se marca una configuración si σmín/σmáx ≤ umbral. El número de condición
    y los valores singulares corresponden a este Jacobiano adimensional.
    """
    if not np.isfinite(length_scale) or length_scale <= 0 or not 0 <= threshold < 1:
        raise ValueError("Se requieren una longitud positiva y un umbral en [0,1).")
    jacobian = geometric_jacobian(q, geometry)
    jacobian[..., :3, :] /= length_scale
    values = np.linalg.svd(jacobian, compute_uv=False)
    with np.errstate(divide="ignore"):
        condition = values[..., 0] / values[..., -1]
    return {"singular_values": values, "condition": condition,
            "ill_conditioned": values[..., -1] <= threshold * values[..., 0]}


def _left_log_jacobian(rotation_vector):
    x, y, z = rotation_vector
    skew = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    angle = np.linalg.norm(rotation_vector)
    # Serie de la inversa del jacobiano izquierdo cerca de la identidad.
    factor = 1 / 12 + angle**2 / 720 if angle < 1e-4 else (1 - angle / (2 * np.tan(angle / 2))) / angle**2
    return np.eye(3) - 0.5 * skew + factor * (skew @ skew)


def inverse_kinematics(target, q0, geometry=NOMINAL, length_scale=0.25,
                       position_tolerance=1e-7, angle_tolerance=1e-6, max_nfev=100):
    """IK local acotada con residuo de posición y logaritmo de SO(3).

    El OptimizeResult contiene .x, .position_error (m) y .angle_error (rad).
    .success exige convergencia numérica y cumplimiento de ambas tolerancias.
    """
    target = np.asarray(target, dtype=float)
    _check_transform(target)
    q0 = _joints(q0)
    if q0.ndim != 1 or np.any(q0 < JOINT_LIMITS[:, 0]) or np.any(q0 > JOINT_LIMITS[:, 1]):
        raise ValueError("La configuración inicial debe respetar los límites de las seis juntas.")
    weights = [length_scale, position_tolerance, angle_tolerance]
    if not np.isfinite(weights).all() or min(weights) <= 0:
        raise ValueError("Las escalas y tolerancias deben ser positivas y finitas.")

    def orientation(tcp):
        return Rotation.from_matrix(tcp[:3, :3] @ target[:3, :3].T).as_rotvec()

    def residual(q):
        tcp = fk(q, geometry)
        return np.r_[tcp[:3, 3] - target[:3, 3], length_scale * orientation(tcp)]

    def jacobian(q):
        frames = np.stack(list(_frames(q, geometry)), axis=-3)
        jac = _joint_twists(frames)
        jac[3:] = length_scale * _left_log_jacobian(orientation(frames[-1])) @ jac[3:]
        return jac

    result = least_squares(residual, q0, jac=jacobian, bounds=tuple(JOINT_LIMITS.T),
                           max_nfev=max_nfev, ftol=1e-12, xtol=1e-12, gtol=1e-12)
    result.position_error = np.linalg.norm(result.fun[:3])
    result.angle_error = np.linalg.norm(result.fun[3:]) / length_scale
    if result.success and (result.position_error > position_tolerance or result.angle_error > angle_tolerance):
        result.success = False
        result.message = "El mínimo local no alcanza la pose con la tolerancia solicitada."
    return result

