import numpy as np
import pytest
from scipy.spatial.transform import Rotation

from robot_testbed.calibration.__main__ import split_indices
from robot_testbed.calibration.design import criteria, designs
from robot_testbed.calibration.model import OffsetProblem, fit_offsets, metrics, observability, predict


def independent_fk(q):
    result = np.tile(np.eye(4), (len(q), 1, 1))
    for axis, angle, length in zip("zyxyxz", q.T, (.2, .3, .22, .19, .09, .07)):
        link = np.tile(np.eye(4), (len(q), 1, 1))
        link[:, :3, :3] = Rotation.from_euler(axis, angle).as_matrix()
        link[:, :3, 3] = link[:, :3, :3] @ np.array([length, .01, .02])
        result = result @ link
    return result


def test_offset_recovery_generalizes():
    train = np.random.default_rng(5).uniform(-1, 1, (8, 6))
    offsets = np.array([0.017, -0.02, .006, .012, -.034, .022])
    truth = predict(independent_fk, train, offsets)
    problem = OffsetProblem(independent_fk, train, truth)
    np.testing.assert_allclose(problem.poses(offsets), truth, atol=1e-12)
    assert observability(problem)["rank"] == 6
    for method in ("svd", "gauss_newton", "lm", "trf", "huber", "soft_l1", "multistart"):
        fit = fit_offsets(problem, method)
        np.testing.assert_allclose(fit.offsets, offsets, atol=0.001 if method == "svd" else 1e-6)
        assert fit.calls > 0
    test = train + .3
    targets = predict(independent_fk, test, offsets)
    assert metrics(predict(independent_fk, test, fit.offsets), targets)["position_rmse_mm"] < 1e-3


def test_split_rejects_shared_trajectories_and_excludes_missing_measurements():
    obs = {"group": np.array([1, 1, 2, 3]), "split": np.array(["train", "train", "validation", "test"]),
           "q_enc": np.zeros((4, 6)), "T_measured": np.repeat(np.eye(4)[None, ...], 4, axis=0)}
    obs["T_measured"][0] = np.nan
    assert split_indices(obs)["train"].tolist() == [1]
    obs["group"][-1] = 1
    with pytest.raises(ValueError, match="crosses"):
        split_indices(obs)


def test_orientation_error_wraps_at_pi():
    poses = np.repeat(np.eye(4)[None, ...], 2, axis=0)
    poses[:, :3, :3] = Rotation.from_euler("z", [179, -179], degrees=True).as_matrix()
    result = metrics(poses[:1], poses[1:])
    assert result["orientation_rmse_deg"] == pytest.approx(2, abs=1e-8)


def test_pose_selection_equal_budgets_and_exact_reference():
    rng = np.random.default_rng(20)
    joints = rng.uniform(-1, 1, (8, 6))
    j = rng.normal(size=(8, 6, 6))
    blocks = j.transpose(0, 2, 1) @ j
    methods, prior = designs(joints, blocks, 3, 19)
    assert all(len(subset) == len(set(subset)) == 3 for subset in methods.values())
    values = {name: criteria(prior + blocks[subset].sum(axis=0))["D"] for name, subset in methods.items()}
    assert values["exact_D"] == pytest.approx(max(values.values()))
    assert values["exchange_D"] >= values["greedy_D"] - 1e-10
