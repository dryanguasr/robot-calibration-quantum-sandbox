"""Validación independiente del brazo 6R sintético y de las perturbaciones DH."""

from dataclasses import fields, replace

import numpy as np
import pytest
from numpy.testing import assert_allclose
from scipy.linalg import expm
from scipy.spatial.transform import Rotation

from robot_testbed.simulation.kinematics import (
    JOINT_LIMITS, NOMINAL, GeometryNoise, fk, geometric_jacobian, inverse_kinematics,
    joint_points, make_geometry, parameter_jacobian, singularity_metrics,
)


def poe_nominal(q):
    """Producto de exponenciales espaciales deducidas de los ejes en reposo."""
    axes = [[0, 0, 1], [0, -1, 0], [0, -1, 0], [0, 0, -1], [0, -1, 0], [0, 0, -1]]
    points = [[0, 0, 0], [0, 0, .23], [.24, 0, .23], [.43, 0, .23],
              [.43, 0, .19], [.43, 0, .19]]
    home = np.diag([1., -1., -1., 1.])
    home[:3, 3] = [.43, 0, .11]
    transform = np.eye(4)
    for angle, axis, point in zip(q, axes, points):
        x, y, z = axis
        twist = np.zeros((4, 4))
        twist[:3, :3] = [[0, -z, y], [z, 0, -x], [-y, x, 0]]
        twist[:3, 3] = -np.cross(axis, point)
        transform = transform @ expm(angle * twist)
    return transform @ home


def differential(plus, minus, step):
    translation = plus[:3, 3] - minus[:3, 3]
    rotation = Rotation.from_matrix(plus[:3, :3] @ minus[:3, :3].T).as_rotvec()
    return np.r_[translation, rotation] / (2 * step)


def test_nominal_fk_matches_independent_product_of_exponentials():
    q = np.random.default_rng(20261).uniform(*JOINT_LIMITS.T, size=(3, 2, 6))
    poses = fk(q)
    assert poses.shape == (3, 2, 4, 4)
    for index in np.ndindex(q.shape[:-1]):
        assert_allclose(poses[index], poe_nominal(q[index]), atol=1e-13)
    assert_allclose(fk(np.zeros(6)), poe_nominal(np.zeros(6)), atol=1e-15)
    points = joint_points(q)
    assert points.shape == (3, 2, 8, 3)
    assert_allclose(points[..., -1, :], poses[..., :3, 3])
    assert fk(np.empty((0, 6))).shape == (0, 4, 4)


def test_geometric_and_parameter_jacobians_against_central_differences():
    geometry = make_geometry(20261, 1.0)
    q = np.array([0.1, -0.2, 0.4, 0.3, .7, -0.3])
    step = 1e-6
    increments = np.eye(6) * step
    numerical = np.column_stack([differential(fk(q + delta, geometry), fk(q - delta, geometry), step)
                                 for delta in increments])
    assert_allclose(geometric_jacobian(q, geometry), numerical, atol=2e-9)
    group_names = ("offset", "a", "d", "alpha")
    jac = parameter_jacobian(np.stack([q, q]), geometry, group_names)
    for group_index, group in enumerate(group_names):
        base_value = getattr(geometry, group)
        for i, delta in enumerate(increments):
            plus = fk(q, replace(geometry, **{group: base_value + delta}))
            minus = fk(q, replace(geometry, **{group: base_value - delta}))
            expected = differential(plus, minus, step)
            assert_allclose(jac[0, :, 6 * group_index + i], expected, atol=2e-9)
    assert_allclose(jac[1], jac[0])
    assert_allclose(jac[0, :, :6], geometric_jacobian(q, geometry))


def test_singular_wrist_and_regular_configuration():
    q = np.array([0.1, -0.3, 0.8, 0.4, 0.7, 0.2])
    regular, singular = q.copy(), q.copy()
    singular[4] = 0
    metrics = singularity_metrics(np.stack([regular, singular]))
    assert metrics["ill_conditioned"].tolist() == [False, True]
    assert metrics["singular_values"][1, -1] < 1e-12


def test_ik_respects_bounds_solves_reachable_and_flags_unreachable():
    q = np.array([0.1, -.2, .8, 0.4, .7, -.2])
    geometry = make_geometry(20261, 1.0)
    target = fk(q, geometry)
    result = inverse_kinematics(target, q + 0.12, geometry)
    assert result.success, result.message
    assert result.position_error < 1e-8
    assert result.angle_error < 1e-7
    target[0, 3] += 10
    result = inverse_kinematics(target, q, geometry)
    assert not result.success and result.position_error > 9
    assert np.all(result.x >= JOINT_LIMITS[:, 0]) and np.all(result.x <= JOINT_LIMITS[:, 1])


@pytest.mark.parametrize("field", [f.name for f in fields(GeometryNoise)])
def test_independent_geometry_perturbations(field):
    zero = GeometryNoise(**{f.name: 0. for f in fields(GeometryNoise)})
    magnitude = getattr(GeometryNoise(), field)
    noise = replace(zero, **{field: magnitude})
    first = make_geometry(20261, 1., noise)
    repeat = make_geometry(20261, 1., noise)
    other = make_geometry(20262, 1., noise)
    component = field.split("_")[0]
    for name in ("offset", "a", "d", "alpha", "base", "tool"):
        value = getattr(first, name)
        assert np.array_equal(value, getattr(repeat, name))
        if name == component:
            assert not np.array_equal(value, getattr(NOMINAL, name))
            assert not np.array_equal(value, getattr(other, name))
        else:
            assert np.array_equal(value, getattr(NOMINAL, name))
    if field.endswith("translation"):
        assert np.array_equal(getattr(first, component)[:3, :3], getattr(NOMINAL, component)[:3, :3])
    if field.endswith("rotation"):
        assert np.array_equal(getattr(first, component)[:3, 3], getattr(NOMINAL, component)[:3, 3])
    assert make_geometry(20261, 0., noise) is NOMINAL
    assert not np.allclose(fk([.1, -.2, .8, .4, .7, -.2], first), fk([.1, -.2, .8, .4, .7, -.2]))


def test_perturbation_magnitudes_and_geometry_validation():
    small = make_geometry(20261, .5)
    large = make_geometry(20261, 1.)
    for group in ("a", "d", "alpha", "offset"):
        assert_allclose(getattr(large, group) - getattr(NOMINAL, group),
                        2 * (getattr(small, group) - getattr(NOMINAL, group)))
    with pytest.raises(ValueError):
        replace(NOMINAL, base=-np.eye(4))
    with pytest.raises(ValueError):
        fk([1, 2])

