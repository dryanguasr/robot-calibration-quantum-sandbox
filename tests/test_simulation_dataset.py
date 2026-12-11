"""Contrato de datos que consumen identificación y evaluación de compensación."""

import numpy as np
import pytest

from robot_testbed.simulation import evaluate_commands, fk, make_dataset
from robot_testbed.simulation.datasets import collect_dataset


@pytest.fixture(scope="module")
def moderate_raw():
    return collect_dataset(20261, "L2")


@pytest.fixture(scope="module")
def moderate():
    return make_dataset(20261)


def assert_pose_sequence(poses):
    assert len(poses) > 0
    assert np.isfinite(poses).all()
    homogeneous_row = np.broadcast_to([0, 0, 0, 1], poses[:, 3].shape)
    np.testing.assert_allclose(poses[:, 3], homogeneous_row, rtol=0, atol=1e-12)
    rotations = poses[:, :3, :3]
    identity = np.broadcast_to(np.eye(3), rotations.shape)
    np.testing.assert_allclose(rotations.swapaxes(1, 2) @ rotations, identity,
                               rtol=0, atol=1e-10)
    np.testing.assert_allclose(np.linalg.det(rotations), 1, rtol=0, atol=1e-10)


def test_public_arrays_separate_observations_and_physical_states(moderate):
    observed, truth = moderate
    n = len(observed["split"])
    assert not ({"q_true", "T_true", "q_motor", "encoder_count_error"} & observed.keys())
    assert all(isinstance(a, np.ndarray) for fields in moderate for a in fields.values())
    for key in ("q_cmd", "q_enc"):
        assert observed[key].shape == (n, 6)
        assert np.isfinite(observed[key]).all()
    assert truth["q_true"].shape == (n, 6)
    assert np.isfinite(truth["q_true"]).all()
    assert observed["T_measured"].shape == truth["T_true"].shape == (n, 4, 4)
    assert_pose_sequence(observed["T_measured"])
    assert_pose_sequence(truth["T_true"])
    assert not np.shares_memory(observed["T_measured"], truth["T_true"])
    assert not np.shares_memory(observed["q_enc"], truth["q_true"])
    assert observed["group"].shape == observed["split"].shape == (n,)
    assert set(observed["split"]) == {"train", "validation", "test"}
    for group in np.unique(observed["group"]):
        assert len(set(observed["split"][observed["group"] == group])) == 1


def test_filtered_rows_retain_exact_observation_and_truth_alignment(moderate_raw, moderate):
    raw_observed, _ = moderate_raw
    keep = raw_observed["valid"]
    assert keep.dtype == np.bool_
    assert np.any(~keep) and np.any(keep)
    for raw, filtered in zip(moderate_raw, moderate):
        assert filtered.keys() == raw.keys()
        for name, values in raw.items():
            np.testing.assert_array_equal(filtered[name], values[keep], err_msg=name)


def test_same_realization_reproduces_full_quasistatic_group(moderate_raw):
    observed, truth = moderate_raw
    group = observed["group"] == "p0-random"
    assert np.count_nonzero(group) >= 2
    commands = observed["q_cmd"][group]
    expected = truth["T_true"][group]
    np.testing.assert_allclose(evaluate_commands(20261, commands), expected,
                               rtol=0, atol=1e-13)
    assert np.max(abs(evaluate_commands(20262, commands) - expected)) > 1e-5


def test_ideal_model_recovers_nominal_fk_and_all_samples():
    observed, truth = collect_dataset(20261, "L0")
    assert np.all(observed["valid"])
    commands = observed["q_cmd"]
    for angles in (observed["q_enc"], truth["q_true"]):
        np.testing.assert_array_equal(angles, commands)
    nominal = fk(commands)
    np.testing.assert_allclose(truth["T_true"], nominal, atol=1e-13, rtol=0)
    np.testing.assert_allclose(observed["T_measured"], nominal, atol=1e-13, rtol=0)
    np.testing.assert_allclose(evaluate_commands(20262, commands, "L0"), nominal,
                               atol=1e-13, rtol=0)


def test_multiple_robots_share_design_and_differ_in_physical_response(moderate_raw):
    other_observed, other_truth = collect_dataset(20262, "L2")
    observed, truth = moderate_raw
    for field in ("q_cmd", "split", "group"):
        np.testing.assert_array_equal(other_observed[field], observed[field])
    assert np.max(abs(other_truth["q_true"] - truth["q_true"])) > 1e-4
    assert np.max(abs(other_truth["T_true"] - truth["T_true"])) > 1e-4


def test_unknown_realization_profile_and_malformed_commands_are_rejected():
    with pytest.raises(ValueError):
        make_dataset(20261, "pilot")
    with pytest.raises(ValueError):
        evaluate_commands(20261, np.zeros((2, 6)), "L5")
    for invalid in (np.zeros(6), np.zeros((2, 5)), np.full((1, 6), np.nan)):
        with pytest.raises(ValueError):
            evaluate_commands(20261, invalid)
