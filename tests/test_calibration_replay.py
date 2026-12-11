import numpy as np
import pytest
from scipy.spatial.transform import Rotation

from robot_testbed.calibration.__main__ import run_seed
from robot_testbed.calibration.replay import replay_compensation
from robot_testbed.simulation import fk
from robot_testbed.simulation.trajectories import Trajectory


def test_replay_keeps_full_test_trajectories_and_evaluates_executed_poses():
    posture = np.array([0.15, 0.45, -0.9, 0.25, 0.75, -0.3])
    shoulder = np.eye(6)[1]
    reversal = posture + np.array([-0.10, 0, 0.10, 0])[:, None] * shoulder
    ramp = posture + np.array([0.01, 0.04, 0.06])[:, None] * shoulder
    trials = (
        Trajectory("test-reversal", "test", "repeated_approach", reversal, 1.05, 0.47, False),
        Trajectory("test-ramp", "test", "point_to_point", ramp, 0.07, 0.29, True),
    )
    offsets = np.linspace(0.001, 0.006, 6)
    expected = {
        False: (trials[0], np.array([1.0, 2.0, 3.0, 4.0]), 2.0),
        True: (trials[1], np.array([5.0, 6.0, 7.0]), 6.0),
    }
    executed = []

    def execute(seed, commands, profile="L2", *, dynamic, dt, load):
        trial, distances_mm, angle_deg = expected[dynamic]
        assert seed == 20261
        assert profile == "L2"
        assert dt == trial.dt
        assert load == trial.load
        np.testing.assert_allclose(commands, trial.commands - offsets, rtol=0.0, atol=1e-14)
        executed.append(trial.group)
        # A physical error remains even though the fitted model solves the nominal goal.
        reached = fk(commands + offsets)
        reached[:, 0, 3] += distances_mm / 1000
        reached[:, :3, :3] = Rotation.from_euler("z", angle_deg, degrees=True).as_matrix() @ reached[:, :3, :3]
        return reached

    total, by_trajectory, by_mode = replay_compensation(20261, offsets, trials, fk, execute)

    assert sorted(executed) == sorted(t.group for t in trials)
    assert total["n"] == 7
    assert total["position_rmse_mm"] == pytest.approx(np.sqrt(20.0))
    assert total["orientation_rmse_deg"] == pytest.approx(np.sqrt((4 * 2**2 + 3 * 6**2) / 7))
    assert by_mode["quasistatic"]["n"] == 4
    assert by_mode["dynamic"]["n"] == 3
    assert by_trajectory["test-reversal"]["position_rmse_mm"] == pytest.approx(np.sqrt(7.5))
    assert by_trajectory["test-ramp"]["orientation_rmse_deg"] == pytest.approx(6.0)


def test_replay_rejects_trajectory_from_training():
    trajectory = Trajectory("train-0", "train", "random", np.zeros((1, 6)), 1.0, 0.3, False)

    def execute(*args, **kwargs):
        pytest.fail("Training commands must not be replayed in the test evaluation")

    with pytest.raises(ValueError):
        replay_compensation(20261, np.zeros(6), (trajectory,), fk, execute)


def test_run_seed_fit_is_invariant_to_held_out_measurements():
    encoders = np.random.default_rng(14).uniform(-0.8, 0.8, (22, 6))
    offsets = np.array([0.012, -0.008, 0.006, -0.002, 0.007, -0.004])
    true_poses = fk(encoders + offsets)
    splits = np.repeat(("train", "validation", "test"), (16, 2, 4))
    groups = np.repeat(("train-0", "validation-0", "test-0", "test-1"), (16, 2, 2, 2))
    modes = np.repeat(("quasistatic", "dynamic"), (20, 2))
    observed_test_commands = encoders[18:20]
    complete_test_commands = np.vstack((observed_test_commands[0],
                                        observed_test_commands.mean(axis=0),
                                        observed_test_commands[1]))
    test_trajectories = (
        Trajectory("test-0", "test", "random", complete_test_commands, 1.1, 0.5, False),
        Trajectory("test-1", "test", "sinusoid", encoders[20:], 0.1, 0.6, True),
    )
    observed = {
        "q_cmd": encoders,
        "q_enc": encoders.copy(),
        "T_measured": true_poses.copy(),
        "split": splits,
        "group": groups,
        "mode": modes,
        "sample_index": np.r_[np.arange(16), [0, 1, 0, 2, 0, 1]],
    }
    truth = {"T_true": true_poses}
    perturbed = {key: value.copy() for key, value in observed.items()}
    held_out = splits != "train"
    perturbed["q_enc"][held_out, 0] += 0.05
    perturbed["T_measured"][held_out, 1, 3] += 0.03

    def execute(seed, commands, profile="L2", *, dynamic, dt, load):
        return fk(commands + offsets)

    def run(records):
        def load_dataset(seed, profile):
            assert (seed, profile) == (20261, "L2")
            return records, truth

        return run_seed(20261, "smoke", fk, load_dataset, execute, test_trajectories)

    original = run(observed)
    changed = run(perturbed)

    assert original["training_sha256"] == changed["training_sha256"]
    assert all(splits[row] == "train" for row in original["pose_selection"]["candidate_rows"])
    for first, second in zip(original["estimates"], changed["estimates"], strict=True):
        assert first["method"] == second["method"]
        np.testing.assert_array_equal(first["offsets_rad"], second["offsets_rad"])
        assert first["compensation_physical"] == second["compensation_physical"]
        assert first["test_physical"]["position_rmse_mm"] != second["test_physical"]["position_rmse_mm"]
        assert first["compensation_physical"]["n"] == 5
        assert first["test_physical"]["n"] == 4
    soft_l1 = next(e for e in original["estimates"] if e["method"] == "soft_l1")
    np.testing.assert_allclose(soft_l1["offsets_rad"], offsets, atol=1e-7)
