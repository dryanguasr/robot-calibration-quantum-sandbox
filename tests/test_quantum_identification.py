"""Equivalencia QUBO, particiones y aceptación no lineal de A1."""

from itertools import product

import numpy as np
import pytest

from robot_testbed.quantum.identification import (
    TrainingObjective, build_grid, fit_binary, fit_continuous, initial_reference,
    make_spatial_model, measured_position, planar_dataset, planar_position, select_indices,
)


def test_binary_encoding_matches_augmented_objective_on_every_string():
    sensitivity = np.array([[.33, .11], [.22, -.09], [-.12, .31]])
    residual = np.array([.032, -.01, .09])
    grid = build_grid(sensitivity, residual, radius=.08, bits=3, ridge=.04)
    energies = []
    for z in np.array(list(product((0, 1), repeat=6))):
        delta = grid.decode(z)
        direct = np.linalg.norm(residual - sensitivity @ delta) ** 2 + .04 * delta @ delta
        energy = z @ grid.quadratic @ z + grid.linear @ z + grid.constant
        assert energy == pytest.approx(direct, abs=1e-15)
        energies.append(energy)
    reference = initial_reference(grid)
    assert reference["initial_exact_m2"] == pytest.approx(min(energies), abs=1e-15)
    g = reference["initial_grid_gap_m2"] + reference["initial_box_gap_m2"]
    assert g == pytest.approx(min(energies) - reference["initial_unconstrained_m2"], abs=1e-15)
    assert reference["initial_box_gap_m2"] > 0
    np.testing.assert_allclose(grid.lower, [-.08, -.08])
    np.testing.assert_allclose(grid.upper, [.06, .06])
    np.testing.assert_allclose(grid.decode([0, 0, 1, 0, 0, 1]), 0.)


def test_train_indices_ignore_test_and_validation_values_and_preserve_trajectories():
    observed, _ = planar_dataset(20261)
    train, test = select_indices(observed, 20261)
    assert len(np.unique(train)) == len(train) == 24
    assert (observed["split"][train] == "train").all()
    assert (observed["split"][test] == "test").all()
    assert set(observed["group"][train]).isdisjoint(observed["group"][test])
    observed["position"][observed["split"] != "train"] += 100.
    train_changed, _ = select_indices(observed, 20261)
    np.testing.assert_array_equal(train, train_changed)
    observed["split"][train[0]] = "test"
    with pytest.raises(ValueError, match="trayectoria"):
        select_indices(observed, 20261)


def test_planar_noiseless_reference_and_acceptance():
    observed, _ = planar_dataset(20261)
    train, _ = select_indices(observed, 20261)
    q = observed["q_enc"][train]
    target = np.array([.02, -.04])
    model = TrainingObjective(planar_position, q, planar_position(q, target))
    zero = np.zeros(2)
    sensitivity = model.sensitivity(zero)
    residual = model.residual(zero)
    for method in ("gauss_newton", "lm", "trf"):
        fitted, _ = fit_continuous(model, method, sensitivity, residual)
        np.testing.assert_allclose(fitted, target, atol=1e-7)
    grid = build_grid(sensitivity, residual)
    fitted, data = fit_binary(model, grid, initial_reference(grid), "exact", 20261, 4, 64, 128)
    np.testing.assert_allclose(fitted, target, atol=1e-12)
    assert data["initial_solver_gap_m2"] < 1e-15
    for step in data["history"]:
        assert step["accepted"] == (step["original_proposal_m2"] < step["original_before_m2"])


def test_spatial_subset_uses_only_first_two_offsets_and_tcp_position():
    from robot_testbed.simulation import fk

    q = np.zeros((3, 6))
    delta = np.array([-.02, .013])
    model = make_spatial_model(fk)
    expected_q = q.copy()
    expected_q[:, :2] += delta
    expected = np.stack([fk(row) for row in expected_q])
    np.testing.assert_allclose(model(q, delta), measured_position({"T_measured": expected}))
    np.testing.assert_array_equal(q, np.zeros_like(q))
