"""Verificaciones de independencia de datos y comparación pareada en el piloto."""

import numpy as np
import pytest

from robot_testbed.quantum.campaign import dataset_record, evaluation_truth
from robot_testbed.quantum.summary import paired_difference


def test_only_test_truth_is_exposed_and_shared_groups_are_rejected():
    q = np.zeros((3, 6))
    poses = np.repeat(np.eye(4)[None], 3, axis=0)
    observed = dict(q_enc=q, T_measured=poses, group=np.arange(3),
                    split=np.array(["train", "validation", "test"]))
    record = dataset_record(observed)
    assert record["rows"] == {"train": 1, "validation": 1, "test": 1}
    held_out = evaluation_truth(observed, {"T_true": poses, "hidden_offsets": q[0]})
    assert set(held_out) == {"T_true"}
    assert np.isnan(held_out["T_true"][:2]).all()
    np.testing.assert_equal(held_out["T_true"][2], poses[2])
    with pytest.raises(ValueError):
        dataset_record(dict(observed, group=np.array([0, 1, 0])))


def test_bootstrap_pairs_robots_even_if_one_solver_has_a_missing_design():
    data = [(1, "exact", 50), (2, "exact", 2), (3, "exact", 7),
            (3, "qaoa", 8), (2, "qaoa", 3)]
    result = paired_difference(data, "exact")["qaoa"]
    assert result["paired_seeds"] == [2, 3]
    assert result["mean"] == 1
    assert result["bootstrap_mean_ci95"] == [1, 1]
