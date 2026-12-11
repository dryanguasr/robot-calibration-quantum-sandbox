from dataclasses import replace

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

from robot_testbed.simulation.sensors import (
    BENCH_ENCODER, METROLOGY_PRESETS, EncoderConfig, MetrologyConfig, measure_poses,
    sense_encoders,
)


SEED = 20261


def _joints(sequence):
    return np.repeat(np.asarray(sequence, dtype=float)[:, None], 6, axis=1)


def _poses(n):
    poses = np.repeat(np.eye(4)[None], n, axis=0)
    poses[:, :3, :3] = Rotation.from_rotvec([.02, -.15, .33]).as_matrix()
    poses[:, :3, 3] = [.31, -.41, .16]
    return poses


def test_ideal_observation_and_mounting():
    motor = _joints([.23, -.12, .98])
    output = motor - .1
    assert np.array_equal(sense_encoders(SEED, motor, output, 0)["q_enc"], motor)
    joint = sense_encoders(SEED, motor, output, 1, config=EncoderConfig(mounting="output"))
    np.testing.assert_array_equal(joint["q_enc"], output)
    poses = _poses(10)
    ideal = measure_poses(SEED, poses, 0)
    np.testing.assert_array_equal(ideal["T_measured"], poses)
    assert ideal["metrology_valid"].all()
    assert not ideal["pose_covariance"].any()


def test_quantization_and_pulse_counts_across_reversal():
    counts = np.array([3, 5, 9, 9, 6, 3])
    step = 2 * np.pi / 128
    positions = _joints(counts * step + .23 * step)
    clean = EncoderConfig(counts_per_revolution=128)
    encoded = sense_encoders(SEED, positions, positions, 1, config=clean)
    np.testing.assert_allclose(encoded["q_enc"], _joints(counts * step))
    broken = replace(clean, missed_pulse_probability=1.)
    readings = sense_encoders(SEED, positions, positions, 1, config=broken)
    np.testing.assert_allclose(readings["q_enc"], counts[0] * step)
    np.testing.assert_array_equal(readings["encoder_count_error"], _joints(counts[0] - counts))


def test_dropped_packets_and_frozen_frames_preserve_latent_counter():
    positions = _joints(np.linspace(-.03, 1.24, 300))
    counts = replace(BENCH_ENCODER, missed_pulse_probability=.48, spurious_rate_hz=5,
                     freeze_probability=0., dropout_probability=0.)
    clean = sense_encoders(SEED, positions, positions, 1, config=counts)
    links = replace(counts, dropout_probability=.2, freeze_probability=.12, freeze_samples=4)
    dirty = sense_encoders(SEED, positions, positions, 1, config=links)
    np.testing.assert_array_equal(clean["encoder_count_error"], dirty["encoder_count_error"])
    valid, frozen, missing = (dirty[k] for k in ("encoder_valid", "encoder_frozen", "encoder_dropped"))
    assert valid.any() and missing.any() and frozen.any()
    assert np.isnan(dirty["q_enc"][missing]).all()
    np.testing.assert_array_equal(dirty["q_enc"][valid], clean["q_enc"][valid])
    for index in np.flatnonzero(frozen):
        last = np.flatnonzero(valid[:index])[-1]
        np.testing.assert_array_equal(dirty["q_enc"][index], clean["q_enc"][last])
        assert dirty["encoder_time"][index] == clean["encoder_time"][last]


def test_spurious_pulses_accumulate_at_rest():
    positions = np.zeros((120, 6))
    config = EncoderConfig(counts_per_revolution=1000, spurious_rate_hz=100.)
    values = sense_encoders(SEED, positions, positions, 1, config=config)
    assert np.any(values["encoder_count_error"][-1] != 0)
    np.testing.assert_allclose(values["q_enc"], values["encoder_count_error"] * (2 * np.pi / 1000))


def test_latency_and_jitter_affect_capture_time():
    t = np.arange(50) * .05
    positions = _joints(t)
    config = EncoderConfig(latency_s=.075)
    delayed = sense_encoders(SEED, positions, positions, 1, config=config)
    expected = np.clip(t - .075, 0, None)
    np.testing.assert_allclose(delayed["q_enc"], _joints(expected), atol=1e-15)
    jitter_config = replace(config, jitter_s=.01)
    jittered = sense_encoders(SEED, positions, positions, 1, config=jitter_config)
    assert np.std(t[2:] - jittered["encoder_time"][2:]) > .004
    assert np.all(np.diff(jittered["encoder_time"]) >= 0.)
    assert np.all(jittered["encoder_time"] <= t)
    np.testing.assert_allclose(jittered["q_enc"], _joints(jittered["encoder_time"]))


def test_fixed_factory_terms_follow_angle_and_time():
    q = np.vstack([np.zeros(6), np.ones(6), 2 * np.ones(6)])
    bias = sense_encoders(SEED, q, q, 1, config=EncoderConfig(bias_std=.02))["q_enc"] - q
    assert np.linalg.norm(bias[0]) > 0
    np.testing.assert_allclose(bias, np.tile(bias[0], (3, 1)))
    scale = sense_encoders(SEED, q, q, 1, config=EncoderConfig(scale_std=.01))["q_enc"] - q
    np.testing.assert_allclose(scale[0], 0)
    np.testing.assert_allclose(scale[2], 2 * scale[1])
    drift = sense_encoders(SEED, q, q, 1, config=EncoderConfig(drift_std_per_s=.01))["q_enc"] - q
    assert np.linalg.norm(drift[1]) > 0
    np.testing.assert_allclose(drift[2], 2 * drift[1])
    period = 2 * np.pi / 4
    angles = _joints([0., period / 2, period])
    config = EncoderConfig(periodic_amplitude=.003)
    error = sense_encoders(SEED, angles, angles, 1, config=config)["q_enc"] - angles
    np.testing.assert_allclose(error[0], -error[1])
    np.testing.assert_allclose(error[0], error[2])
    repeated = sense_encoders(SEED, angles, angles, 1, stream=2, config=config)["q_enc"]
    np.testing.assert_array_equal(repeated, angles + error)


def test_noise_correlation_and_independent_trajectory_streams():
    q = np.zeros((1200, 6))
    white = sense_encoders(SEED, q, q, 1, config=EncoderConfig(white_std=.003))["q_enc"]
    config = EncoderConfig(correlated_std=.003, correlation_time_s=.5)
    colored = sense_encoders(SEED, q, q, 1, config=config)["q_enc"]
    assert abs(np.corrcoef(white[:-1].ravel(), white[1:].ravel())[0, 1]) < .06
    assert np.corrcoef(colored[:-1].ravel(), colored[1:].ravel())[0, 1] > .85
    same = sense_encoders(SEED, q, q, 1, config=config)["q_enc"]
    other = sense_encoders(SEED, q, q, 1, stream=1, config=config)["q_enc"]
    np.testing.assert_array_equal(colored, same)
    assert not np.array_equal(colored, other)


def test_position_only_and_occlusion_in_tracker_frame():
    frame = np.eye(4)
    frame[:3, 3] = [1., 2., .5]
    poses = _poses(2)
    poses[:, :3, 3] = [[1., 2., .55], [1.3, 2., .55]]
    config = MetrologyConfig(position_only=True, base_from_tracker=frame,
                             occlusion_box=([-.1, -.1, 0], [.1, .1, .1]))
    result = measure_poses(SEED, poses, 1, config=config)
    np.testing.assert_array_equal(result["metrology_valid"], [False, True])
    assert np.isnan(result["T_measured"][0]).all() and not result["orientation_valid"].any()
    np.testing.assert_allclose(result["T_measured"][1, :3, 3], poses[1, :3, 3])
    assert np.isnan(result["T_measured"][1, :3, :3]).all()


def test_optical_noise_covariance_rotates_into_base():
    frame = np.eye(4)
    frame[:3, :3] = Rotation.from_rotvec([0, 0, 1.1]).as_matrix()
    covariance = np.diag([1e-8, 4e-7, 9e-7, 4e-6, 9e-6, 1e-4])
    covariance[2, 4] = covariance[4, 2] = 8e-7
    config = MetrologyConfig(covariance=covariance, base_from_tracker=frame)
    poses = _poses(5500)
    result = measure_poses(SEED, poses, 1, config=config)
    measured = result["T_measured"]
    reference = Rotation.from_matrix(poses[:, :3, :3])
    rotations = Rotation.from_matrix(measured[:, :3, :3])
    residuals = np.column_stack((measured[:, :3, 3] - poses[:, :3, 3],
                                 (rotations * reference.inv()).as_rotvec()))
    reference_cov = result["pose_covariance"][0]
    scales = np.sqrt(np.outer(np.diag(reference_cov), np.diag(reference_cov)))
    np.testing.assert_allclose((np.cov(residuals.T) - reference_cov) / scales, 0., atol=.065)
    assert not np.isclose(reference_cov[0, 0], covariance[0, 0], atol=1e-9)


def test_known_frame_bias_repeats_and_low_cost_resolution():
    poses = _poses(5)
    config = MetrologyConfig(base_from_tracker=METROLOGY_PRESETS["optical"].base_from_tracker)
    roundtrip = measure_poses(SEED, poses, 1, config=config)["T_measured"]
    np.testing.assert_allclose(roundtrip, poses, atol=1e-15)
    config = replace(config, bias_std=(.001,) * 6)
    first = measure_poses(SEED, poses, 1, config=config)["T_measured"]
    second = measure_poses(SEED, poses, 1, stream=1, config=config)["T_measured"]
    assert not np.allclose(first, poses)
    np.testing.assert_array_equal(first, second)
    other = measure_poses(SEED+1, poses, 1, config=config)["T_measured"]
    assert not np.allclose(first, other)
    config = MetrologyConfig(position_resolution_m=.07, rotation_resolution_rad=.05)
    measured = measure_poses(SEED, poses, 1, config=config)["T_measured"]
    np.testing.assert_allclose(measured[:, :3, 3] / .07, np.rint(poses[:, :3, 3] / .07))
    rotvec = Rotation.from_matrix(measured[:, :3, :3]).as_rotvec() / .05
    np.testing.assert_allclose(rotvec, np.rint(rotvec), atol=1e-14)


def test_outliers_and_optical_sample_loss():
    q, poses = np.zeros((100, 6)), _poses(100)
    readings = sense_encoders(SEED, q, q, 1, config=EncoderConfig(outlier_probability=.1))
    samples = np.any(np.abs(readings["q_enc"]) > 1e-8, axis=1)
    assert np.any(samples) and not np.all(samples)
    config = MetrologyConfig(outlier_probability=.1)
    measured = measure_poses(SEED, poses, 1, config=config)["T_measured"]
    unusual = np.linalg.norm(measured[:, :3, 3] - poses[:, :3, 3], axis=1) > 1e-7
    assert np.any(unusual) and not np.all(unusual)
    no_frames = measure_poses(SEED, poses, 1, config=replace(config, dropout_probability=1.))
    assert not no_frames["metrology_valid"].any() and np.isnan(no_frames["T_measured"]).all()


def test_reject_undefined_pulses_covariance_and_frames():
    q, poses = _joints([0.]), _poses(1)
    with pytest.raises(ValueError, match="counts_per_revolution"):
        sense_encoders(SEED, q, q, 1, config=EncoderConfig(missed_pulse_probability=.5))
    with pytest.raises(ValueError, match="positive semidefinite"):
        measure_poses(SEED, poses, 1, config=MetrologyConfig(covariance=-np.eye(6)))
    poses[0, :3, 0] *= -1
    with pytest.raises(ValueError, match="rigid transforms"):
        measure_poses(SEED, poses, 1)
