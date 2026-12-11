"""Comprobaciones de la geometría cartesiana y la independencia de las rutas."""

from itertools import combinations

import numpy as np
import pytest
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

from robot_testbed.simulation.kinematics import JOINT_LIMITS, fk
from robot_testbed.simulation.trajectories import trajectory_plan


@pytest.fixture(scope="module")
def paths():
    return trajectory_plan()


def family_paths(paths, family):
    matching = [path for path in paths if path.family == family]
    assert matching, f"Falta la familia de trayectorias {family}"
    return matching


def cartesian_points(commands):
    poses = fk(commands)
    rotations = poses[:, :3, :3]
    angles = Rotation.from_matrix(rotations @ rotations[0].T).magnitude()
    assert np.max(angles) < 5e-6
    return poses[:, :3, 3]


def test_cartesian_lines_stay_on_a_single_line(paths):
    for path in family_paths(paths, "cartesian_line"):
        points = cartesian_points(path.commands)
        centered = points - points.mean(axis=0)
        _, _, directions = np.linalg.svd(centered, full_matrices=False)
        coordinate = centered @ directions[0]
        orthogonal = centered - coordinate[:, None] * directions[0]
        assert np.ptp(coordinate) > 1e-3
        assert np.max(np.linalg.norm(orthogonal, axis=1)) < 2e-6


def test_cartesian_circles_have_constant_radius_and_normal(paths):
    for path in family_paths(paths, "cartesian_circle"):
        points = cartesian_points(path.commands)
        centered = points - points.mean(axis=0)
        _, singular_values, directions = np.linalg.svd(centered, full_matrices=False)
        assert singular_values[1] > 1e-4
        assert np.max(np.abs(centered @ directions[2])) < 2e-6
        planar = centered @ directions[:2].T
        # Ecuación del círculo para estimar libremente centro y radio.
        design = np.column_stack((2 * planar, np.ones(len(planar))))
        center_x, center_y, _ = np.linalg.lstsq(design, np.sum(planar**2, axis=1), rcond=None)[0]
        radii = np.linalg.norm(planar - [center_x, center_y], axis=1)
        assert np.mean(radii) > 1e-3
        assert np.ptp(radii) < 4e-6


def has_opposite_approaches(commands):
    step = np.diff(commands, axis=0)
    moving = np.linalg.norm(step, axis=1) > 1e-8
    reached = commands[1:][moving]
    directions = step[moving]
    for i, j in cKDTree(reached).query_pairs(1e-7):
        cosine = (directions[i] @ directions[j]) / (np.linalg.norm(directions[i]) * np.linalg.norm(directions[j]))
        if cosine < -0.9:
            return True
    return False


def test_repeated_targets_are_approached_from_opposite_directions(paths):
    for path in family_paths(paths, "repeated_approach"):
        assert has_opposite_approaches(path.commands), path.group


def test_splits_separate_trajectory_groups_and_configurations(paths):
    splits = {path.split for path in paths}
    assert splits == {"train", "validation", "test"}
    groups, commands = {}, {}
    for split in splits:
        matching = [path for path in paths if path.split == split]
        groups[split] = {path.group for path in matching}
        commands[split] = np.concatenate([path.commands for path in matching])
        assert np.isfinite(commands[split]).all()
        assert np.all(commands[split] >= JOINT_LIMITS[:, 0])
        assert np.all(commands[split] <= JOINT_LIMITS[:, 1])
    for left, right in combinations(splits, 2):
        assert groups[left].isdisjoint(groups[right])
        distance, _ = cKDTree(commands[left]).query(commands[right])
        assert np.min(distance) > 1e-7

