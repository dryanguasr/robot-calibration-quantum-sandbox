"""Comprobaciones físicas con fuentes aisladas y ensayos de trayectoria."""

from dataclasses import replace
import json

import numpy as np
import pytest

from robot_testbed.simulation.kinematics import JOINT_LIMITS, geometric_jacobian
from robot_testbed.simulation.plant import PlantConfig, simulate_commands
from robot_testbed.simulation.sensitivity import SHOULDER_TARGET_RAD, isolated_sensitivity


QUIET = PlantConfig(backlash_rad=0, deadband_rad=0, deadband_asymmetry_rad=0,
                    hysteresis_rad=0, gear_error=0, coupling_rad=0,
                    compliance_rad_per_nm=0, thermal_rad_per_k=0,
                    drive_delay_s=0, feedback_delay_s=0, coulomb_nm=0,
                    breakaway_excess_nm=0, viscous_nm_s_per_rad=0,
                    gravity_residual=0, disturbance_nm=0)


def axis_path(values):
    path = np.zeros((len(values), 6))
    path[:, 0] = values
    return path


def run(commands, config, **options):
    return simulate_commands(20261, commands, 1.0, config=config, **options)


def test_ideal_realization_is_exact_and_arrays_are_separate():
    q = axis_path([0, 0.1, -0.1])
    state = simulate_commands(20261, q, "L0", dynamic=True)
    for key in ("q_motor", "q_true", "q_drive", "q_cmd_effective"):
        np.testing.assert_array_equal(state[key], q)
    assert not np.shares_memory(state["q_motor"], state["q_true"])
    assert np.all(state["temperature"] == 293.15)


def test_backlash_retains_position_until_opposite_flank_engages():
    path = axis_path([0, 0.30, 0.295, 0.28, 0.25, 0.0, 0.25])
    state = run(path, replace(QUIET, backlash_rad=0.05))
    drive = state["q_drive"][:, 0]
    half_gap = path[1, 0] - drive[1]
    assert 0.018 < half_gap < 0.032
    assert drive[1] == drive[2] == drive[3]
    assert drive[4] == pytest.approx(min(drive[3], 0.25 + half_gap))
    assert drive[6] == pytest.approx(0.25 - half_gap)
    assert drive[4] > drive[6]  # misma orden, distinta aproximación
    np.testing.assert_array_equal(state["q_true"], state["q_drive"])


def test_directional_deadzone_is_a_motor_effect():
    q = axis_path([0, 0.006, 0.03, 0.0])
    plus = run(q, replace(QUIET, deadband_asymmetry_rad=0.01))
    minus = run(-q, replace(QUIET, deadband_asymmetry_rad=0.01))
    assert plus["q_motor"][1, 0] == 0
    assert minus["q_motor"][1, 0] == pytest.approx(-0.006)
    assert 0 < plus["q_motor"][2, 0] < 0.03
    np.testing.assert_array_equal(plus["q_true"], plus["q_motor"])


def test_smooth_hysteresis_has_memory_independent_of_backlash():
    q = axis_path([0, 0.4, 0.2, 0, 0.2, 0.2])
    state = run(q, replace(QUIET, hysteresis_rad=0.003))
    np.testing.assert_array_equal(state["q_drive"], q)
    actual = state["q_true"][:, 0]
    assert actual[2] > 0.2 > actual[4]
    assert actual[4] == actual[5]


def test_compliance_is_load_dependent_with_same_motor_reading():
    q = np.zeros((2, 6))
    state = run(q, replace(QUIET, compliance_rad_per_nm=0.002), load=[0.0, 0.7])
    assert state["q_true"][1, 1] < state["q_true"][0, 1] < 0
    np.testing.assert_array_equal(state["q_true"][:, [0, 3, 5]], 0)
    np.testing.assert_array_equal(state["q_motor"], q)


def test_transmission_scale_and_coupling_have_different_signatures():
    q = axis_path([0, 0.2, 0.4])
    scale = run(q, replace(QUIET, gear_error=0.01))["q_true"] - q
    coupling = run(q, replace(QUIET, coupling_rad=0.01))["q_true"] - q
    assert abs(scale[1, 0]) > 0
    assert scale[2, 0] == pytest.approx(2 * scale[1, 0])
    np.testing.assert_array_equal(scale[:, 1:], 0)
    assert abs(coupling[1, 1]) > 0
    np.testing.assert_array_equal(coupling[:, 0], 0)


def test_motor_heating_and_cooling_drive_thermal_drift():
    q = np.tile(np.array([0.0, 0.5, 0.0, 0.0, 0.0])[:, None], (1, 6))
    state = run(q, replace(QUIET, thermal_rad_per_k=0.001), dt=2.0)
    temp = state["temperature"]
    assert temp[2] > temp[1] > temp[0]
    assert temp[2] > temp[3] > temp[4]
    assert np.linalg.norm(state["q_true"][-1]) > 0
    residual = state["q_true"] - q
    np.testing.assert_allclose(residual[2] / residual[4],
                               (temp[2] - temp[0]) / (temp[4] - temp[0]))


def test_drive_delay_and_feedback_delay_affect_step_response():
    q = axis_path([0] * 5 + [0.3] * 75)
    normal = run(q, QUIET, dynamic=True, dt=0.01)["q_motor"][:, 0]
    delayed = run(q, replace(QUIET, drive_delay_s=0.04), dynamic=True, dt=0.01)["q_motor"][:, 0]
    feedback = run(q, replace(QUIET, feedback_delay_s=0.012), dynamic=True, dt=0.01)["q_motor"][:, 0]
    first_motion = lambda values: np.flatnonzero(values > 1e-8)[0]
    assert first_motion(delayed) == first_motion(normal) + 4
    assert abs(normal[-1] - 0.3) < 0.015
    assert np.max(abs(feedback - normal)) > 0.004


def test_stiction_prevents_small_steps_and_viscous_drag_slows_motion():
    q = axis_path([0] + [0.01] * 15)
    smooth = run(q, QUIET, dynamic=True, dt=0.01, load=0)
    stuck = run(q, replace(QUIET, breakaway_excess_nm=2.0),
                dynamic=True, dt=0.01, load=0)
    damped = run(q, replace(QUIET, viscous_nm_s_per_rad=2.0),
                 dynamic=True, dt=0.01, load=0)
    coulomb = run(q, replace(QUIET, coulomb_nm=0.05), dynamic=True, dt=0.01, load=0)
    assert smooth["q_motor"][-1, 0] > damped["q_motor"][-1, 0] > 0
    assert smooth["q_motor"][-1, 0] > coulomb["q_motor"][-1, 0] > 0
    np.testing.assert_array_equal(stuck["q_motor"], 0)


def test_load_inertia_disturbance_and_gravity_affect_different_trials():
    q = axis_path([0] + [0.1] * 5)
    light = run(q, QUIET, dynamic=True, dt=0.02, load=0)
    heavy = run(q, QUIET, dynamic=True, dt=0.02, load=1.0)
    assert 0 < heavy["q_motor"][-1, 0] < light["q_motor"][-1, 0]
    rest = np.zeros_like(q)
    gravity = run(rest, replace(QUIET, gravity_residual=0.1), dynamic=True, load=0.6)
    assert gravity["q_motor"][-1, 1] < 0
    np.testing.assert_array_equal(gravity["q_motor"][:, [0, 3, 5]], 0)
    disturbed = run(rest, replace(QUIET, disturbance_nm=0.025), dynamic=True)
    assert np.all(np.max(abs(disturbed["q_motor"]), axis=0) > 1e-5)


@pytest.mark.parametrize("setting", [dict(signal_limit=0.01), dict(effort_limit_nm=0.04)])
def test_torque_and_signal_saturation_bound_effort(setting):
    q = axis_path([0] + [1.0] * 10)
    state = run(q, replace(QUIET, **setting), dynamic=True, dt=0.01)
    bound = 6 * 1.25 * 0.01 if "signal_limit" in setting else 0.04
    assert 0 < np.max(abs(state["torque"])) <= bound + 1e-12


def test_actuation_limits_and_recovery_after_a_saturated_hold():
    q = axis_path([0] + [8.0] * 160 + [0.2] * 180)
    state = run(q, replace(QUIET, speed_limit_rad_s=1.0), dynamic=True, dt=0.025)
    motor = state["q_motor"][:, 0]
    assert motor.max() <= JOINT_LIMITS[0, 1]
    assert state["q_cmd_effective"][1, 0] == JOINT_LIMITS[0, 1]
    assert np.max(abs(np.diff(motor) / 0.025)) <= 1 + 1e-12
    assert abs(motor[-1] - 0.2) < 0.03


def test_independent_realisations_and_repeatable_dynamic_response():
    t = np.arange(90)[:, None] * 0.04
    q = 0.4 * np.sin(t * np.linspace(0.5, 1.7, 6))
    opts = dict(dynamic=True, dt=0.04)
    state = simulate_commands(20261, q, "L4", **opts)
    repeat = simulate_commands(20261, q, "L4", **opts)
    for key in state:
        np.testing.assert_array_equal(state[key], repeat[key])
        assert np.isfinite(state[key]).all()
    other = simulate_commands(20262, q, "L4", **opts)
    assert np.any(abs(state["q_true"] - other["q_true"]) > 1e-4)
    assert np.max(abs(state["q_true"] - q)) < 0.5


def test_isolated_backlash_matches_factory_width_and_cartesian_chord():
    rows = isolated_sensitivity([20265])
    assert json.loads(json.dumps(rows, allow_nan=False)) == rows
    assert [row["multiplier"] for row in rows] == [0, 0.5, 1, 2]
    assert rows[0]["measured_width_rad"] == rows[0]["tcp_separation_mm"] == 0
    jacobian = geometric_jacobian(np.array(SHOULDER_TARGET_RAD))
    assert np.linalg.matrix_rank(jacobian) == 6
    radius_m = np.linalg.norm(jacobian[:3, 1])
    for row in rows[1:]:
        width = row["expected_width_rad"]
        assert 0.75 * row["reference_width_rad"] <= width <= 1.25 * row["reference_width_rad"]
        assert row["descending_q2_rad"] == pytest.approx(width / 2)
        assert row["ascending_q2_rad"] == pytest.approx(-width / 2)
        assert row["measured_width_rad"] == pytest.approx(width)
        chord_mm = 2000 * radius_m * np.sin(width / 2)
        assert row["tcp_separation_mm"] == pytest.approx(chord_mm, abs=1e-10)
