"""Verifica errores de pose con pérdidas y estadística pareada por robot."""

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

from robot_testbed.simulation.kinematics import fk
from robot_testbed.simulation.metrics import summarize_levels, summarize_run


POSITION_RMSE = "tracking_position_rmse_mm"


def test_pose_errors_use_independent_sensor_masks_and_all_physical_rows():
    commands = np.zeros((3, 6))
    nominal = fk(commands)
    physical = nominal.copy()
    physical[:, 0, 3] += np.array([3, 4, 12]) / 1000
    rotation = Rotation.from_euler("z", [1, 2, 179], degrees=True).as_matrix()
    physical[:, :3, :3] = rotation @ nominal[:, :3, :3]

    measured = physical.copy()
    measured[0, :3, :3] = np.nan
    measured[1] = np.nan
    measured[2, 0, 3] += 0.002
    measured[2, :3, :3] = (
        Rotation.from_euler("z", -179, degrees=True).as_matrix() @ nominal[2, :3, :3]
    )
    observed = {
        "T_nominal": nominal,
        "T_measured": measured,
        "q_enc": commands.copy(),
        "mode": np.array(["quasistatic", "quasistatic", "dynamic"]),
        "valid": np.array([True, False, False]),
        "encoder_valid": np.array([True, True, False]),
        "metrology_valid": np.array([True, False, True]),
        "orientation_valid": np.array([False, False, True]),
    }
    truth = {"T_true": physical}
    row = summarize_run(20261, "L2", observed, truth)

    assert row["n_raw"] == 3 and row["n_valid"] == 1
    assert row["n_encoder_valid"] == 2 and row["n_metrology_valid"] == 2
    assert row["n_orientation_valid"] == 1
    assert row[POSITION_RMSE] == pytest.approx(13 / np.sqrt(3))
    assert row["tracking_position_p95_mm"] == pytest.approx(11.2)
    assert row["tracking_dynamic_position_rmse_mm"] == pytest.approx(12)
    assert row["tracking_orientation_rmse_deg"] == pytest.approx(np.sqrt((1 + 4 + 179**2) / 3))
    assert row["nominal_encoder_position_rmse_mm"] == pytest.approx(5 / np.sqrt(2))
    assert row["metrology_position_rmse_mm"] == pytest.approx(np.sqrt(2))
    assert row["metrology_orientation_rmse_deg"] == pytest.approx(2)

    observed["orientation_valid"][:] = False
    position_only = summarize_run(20261, "L2", observed, truth)
    assert position_only["n_orientation_valid"] == 0
    assert position_only["metrology_orientation_rmse_deg"] is None
    assert position_only["metrology_position_rmse_mm"] == row["metrology_position_rmse_mm"]


def test_bootstrap_uses_paired_robot_seeds_and_is_reproducible():
    runs = [
        {"profile": level, "seed": seed, POSITION_RMSE: value}
        for level, seed, value in (
            ("L2", 20262, 14),
            ("L1", 20261, 1),
            ("L1", 20262, 10),
            ("L2", 20261, 3),
            ("L2", 20263, 100),
        )
    ]
    summaries = summarize_levels(runs)
    assert summaries == summarize_levels(reversed(runs))
    paired = next(row for row in summaries if row["reference_profile"] == "L1")
    assert paired["profile"] == "L2" and paired["metric"] == POSITION_RMSE
    assert paired["paired_seeds"] == [20261, 20262]
    assert paired["n"] == 2 and paired["mean"] == paired["median"] == 3
    assert paired["iqr"] == 1
    assert paired["sd"] == pytest.approx(np.sqrt(2))
    assert paired["bootstrap_mean_ci95"] == [2, 4]


def test_single_robot_has_no_sample_deviation_or_bootstrap_interval():
    runs = [
        {"profile": "L1", "seed": 20261, POSITION_RMSE: 2},
        {"profile": "L2", "seed": 20261, POSITION_RMSE: 5},
    ]
    summaries = summarize_levels(runs)
    assert len(summaries) == 3
    for row in summaries:
        assert row["n"] == 1
        assert row["sd"] is None
        assert row["bootstrap_mean_ci95"] is None
    paired = next(row for row in summaries if row["reference_profile"] == "L1")
    assert paired["mean"] == 3
