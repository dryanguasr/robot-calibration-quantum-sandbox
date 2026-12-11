from itertools import combinations, product

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

from robot_testbed.quantum.selection import (
    RIDGE, _calibrate, _energy, _pose_errors, _select_pool, design_qubo,
    exchange_design, greedy_design, information_blocks, log_information, random_best_proxy,
)


def planar_fixture(q):
    x, y, z = q[:3]
    pose = np.eye(4)
    pose[:3, 3] = [np.sin(x) + 0.2 * np.sin(y), np.sin(y), np.sin(z)]
    pose[:3, :3] = Rotation.from_rotvec([0, 0, x]).as_matrix()
    return pose


def test_qubo_reproduces_taylor_and_cardinality_for_every_state():
    rng = np.random.default_rng(20261)
    jacobians = rng.normal(size=(6, 3, 3))
    blocks = jacobians.transpose(0, 2, 1) @ jacobians
    k = 3
    qubo, bound, penalty = design_qubo(blocks, k)
    ref = RIDGE * np.eye(3) + k / len(blocks) * blocks.sum(axis=0)
    feasible, infeasible = [], []
    for state in product((0, 1), repeat=len(blocks)):
        selected = np.flatnonzero(state)
        diff = RIDGE * np.eye(3) + blocks[selected].sum(axis=0) - ref
        ratio = np.linalg.solve(ref, diff)
        taylor = np.linalg.slogdet(ref)[1] + np.trace(ratio) - 0.5 * np.trace(ratio @ ratio)
        energy = _energy(qubo, selected)
        assert energy == pytest.approx(-taylor + penalty * (len(selected) - k) ** 2)
        (feasible if len(selected) == k else infeasible).append(energy)
    assert penalty > bound
    assert min(feasible) < min(infeasible)


def test_exchange_is_one_swap_local_optimum():
    q = np.random.default_rng(19).uniform(-1.2, 1.2, (8, 6))
    blocks = information_blocks(q, planar_fixture)
    for initial in ([1, 2, 4], greedy_design(blocks, 3)[0]):
        result, calls = exchange_design(blocks, initial)
        assert len(set(result)) == 3
        score = log_information(blocks, result)
        assert score >= log_information(blocks, initial) - 1e-12
        assert calls >= len(result) * (len(q) - len(result)) + 1
        for subset in combinations(range(len(q)), 3):
            if len(set(subset) & set(result)) == 2:
                assert score >= log_information(blocks, subset) - 1e-12


def test_candidate_pool_and_fit_are_isolated_from_holdout():
    rng = np.random.default_rng(20261)
    q = rng.uniform(-1, 1, (30, 6))
    groups = np.repeat(np.arange(6), 5)
    split = np.repeat(["train", "train", "train", "validation", "test", "test"], 5)
    delta = np.array([.04, -.02, .03, 0, 0, 0])
    measured = np.stack([planar_fixture(row + delta) for row in q])
    measured[1] = np.nan
    pool = _select_pool(q, split, groups, measured, 8, np.random.default_rng(19))
    assert np.all(split[pool] == "train") and 1 not in pool
    selected = pool[[0, 2, 5]]
    unmeasured = np.ones(len(q), dtype=bool)
    unmeasured[selected] = False
    measured[unmeasured] = np.nan
    recovered, stats = _calibrate(q, measured, selected, planar_fixture)
    np.testing.assert_allclose(recovered, delta, atol=1e-8)
    assert stats["fit_success"]
    groups[-1] = groups[0]
    with pytest.raises(ValueError, match="Trayectorias"):
        _select_pool(q, split, groups, measured, 3, np.random.default_rng(19))


def test_orientation_metric_crosses_pi_continuously():
    q = np.zeros(6)
    q[0] = np.deg2rad(179.0)
    left = planar_fixture(q)[None, ...]
    q[0] = np.deg2rad(-179.0)
    right = planar_fixture(q)[None, ...]
    assert _pose_errors(left, right)["orientation_rmse_deg"] == pytest.approx(2.)


def test_uniform_best_proxy_budget_cardinality_and_reproducibility():
    q = np.random.default_rng(18).uniform(-1.2, 1.2, (8, 6))
    qubo, _, _ = design_qubo(information_blocks(q, planar_fixture), 3)
    selected, diagnostics = random_best_proxy(qubo, 3, 128, 20261)
    assert (selected, diagnostics) == random_best_proxy(qubo, 3, 128, 20261)
    assert len(set(selected)) == 3
    assert diagnostics["design_evaluations"] == 128
    assert 1 < diagnostics["distinct_designs"] <= 56
    assert diagnostics["best_energy"] == pytest.approx(_energy(qubo, selected))
    _, smaller = random_best_proxy(qubo, 3, 5, 20261)
    assert diagnostics["best_energy"] <= smaller["best_energy"]
