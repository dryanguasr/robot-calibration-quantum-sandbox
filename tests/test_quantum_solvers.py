import json

import numpy as np
import pytest

from robot_testbed.quantum.solvers import Qubo, _AerCircuit, _NumpyCircuit, solve


def _states(n):
    # Construcción independiente, primera columna = qubit menos significativo.
    return np.array([[int(x) for x in format(i, f"0{n}b")[::-1]]
                     for i in range(1 << n)], dtype=int)


def test_ising_and_exact_with_nonsymmetric_matrix_and_cardinality():
    q = Qubo([[0.3, 8, -0.4], [-2, -1.0, 1.5], [-0.14, 0.21, 0]],
             [-1, -2, -1], 0.12)
    states = _states(3)
    reference = np.array([z.T @ q.matrix @ z + q.linear @ z + q.constant for z in states])
    np.testing.assert_allclose(q.energy(states), reference)
    offset, fields, couplings = q.ising()
    spins = 1 - 2 * states
    recovered = [offset + fields @ s + s.T @ couplings @ s for s in spins]
    np.testing.assert_allclose(recovered, reference)
    exact = solve(q, "exact", feasible_k=1)
    assert exact.energy == pytest.approx(reference[states.sum(axis=1) == 1].min())
    assert exact.metrics["feasible_rate"] == pytest.approx(3/8)
    assert exact.metrics["raw_best_energy"] == pytest.approx(reference.min())
    np.testing.assert_array_equal(exact.bits, [0, 1, 0])


@pytest.mark.parametrize("engine", ["numpy", "aer"])
def test_gate_sequence_matches_independent_dense_matrix(engine):
    if engine == "aer":
        pytest.importorskip("qiskit_aer")
    n, depth = 3, 2
    states = _states(n)
    fields = [(0, -0.7), (2, 0.41)]
    edges = [(0, 1, -0.28), (1, 2, 0.37)]
    angles = [-0.67, 0.23, 0.32, -0.15]
    # Generadores en el orden |q2 q1 q0>. Rx produce exp(-i beta X).
    eye = np.eye(2)
    pauli_x = np.array([[0., 1.], [1., 0.]])
    pauli_z = np.diag([1., -1.])
    z = [np.kron(eye, np.kron(eye, pauli_z)), np.kron(eye, np.kron(pauli_z, eye)),
         np.kron(pauli_z, np.kron(eye, eye))]
    H = sum(w*z[i] for i, w in fields) + sum(w*z[i] @ z[j] for i, j, w in edges)
    state = np.ones(8) / np.sqrt(8)
    for gamma, beta in np.reshape(angles, (-1, 2)):
        rx = np.cos(beta) * eye - 1j * np.sin(beta) * pauli_x
        state = np.kron(rx, np.kron(rx, rx)) @ (np.exp(-1j * gamma * np.diag(H)) * state)
    circuit = (_AerCircuit(n, depth, fields, edges) if engine == "aer"
               else _NumpyCircuit(states, depth, fields, edges))
    expected = np.abs(state)**2
    np.testing.assert_allclose(circuit.probabilities(angles), expected, atol=2e-14)
    assert circuit.gate_counts == {"h": 3, "rz": 4, "rzz": 4, "rx": 6}
    if engine == "aer":
        counts = circuit.counts(angles, 8192, 20261)
        assert counts.sum() == 8192
        np.testing.assert_allclose(counts / 8192, expected, atol=0.023)


@pytest.mark.parametrize("method", ["exact", "sa", "qaoa"])
def test_common_solver_contract(method):
    q = Qubo(np.diag([-1., -.4, .2, .3]), np.zeros(4))
    result = solve(q, method, seed=20262, budget=24, feasible_k=2, exact_energy=-1.4,
                   backend="numpy")
    assert result.energy == pytest.approx(q.energy(result.bits))
    metrics = result.metrics
    assert metrics["feasible_found"] and result.bits.sum() == 2
    assert metrics["gap"] >= -1e-12
    assert 0 <= metrics["optimal_rate"] <= metrics["feasible_rate"] <= 1
    assert 0 <= metrics["elapsed_s"]
    assert metrics["evaluations"] <= 24
    json.dumps(metrics, allow_nan=False)
    if method == "qaoa":
        assert metrics["backend"] == "numpy_statevector"
        assert metrics["hamiltonian_terms"] == 4
        assert metrics["circuit_depth"] == 3
        assert metrics["statevector_bytes"] == 16*16
        assert 0 <= metrics["probability_optimal"] <= metrics["probability_feasible"] <= 1+1e-12
    repeated = solve(q, method, seed=20262, budget=24, feasible_k=2, backend="numpy")
    np.testing.assert_array_equal(result.bits, repeated.bits)
    assert metrics["feasible_rate"] == repeated.metrics["feasible_rate"]


def test_feasible_selection_failure_is_explicit():
    q = Qubo(np.zeros((6, 6)), np.arange(6))
    result = solve(q, "sa", seed=20261, budget=1, feasible_k=6, exact_energy=15)
    assert not result.metrics["feasible_found"]
    assert result.metrics["feasible_rate"] == 0
    assert result.metrics["gap"] is None
    assert result.energy == result.metrics["raw_best_energy"]
