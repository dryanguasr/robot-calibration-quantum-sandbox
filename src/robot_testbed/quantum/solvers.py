"""Solvers binarios en CPU. El bit menos significativo representa la variable cero."""

from dataclasses import dataclass
from functools import lru_cache
from importlib.metadata import version
import sys
from time import perf_counter

import numpy as np
from scipy.optimize import minimize


@dataclass
class Qubo:
    """E(z) = z.T @ matrix @ z + linear @ z + constant."""

    matrix: np.ndarray
    linear: np.ndarray
    constant: float = 0.0

    def __post_init__(self):
        self.matrix = np.asarray(self.matrix, dtype=float)
        self.linear = np.asarray(self.linear, dtype=float)
        self.constant = float(self.constant)
        if self.linear.ndim != 1 or not self.linear.size or self.matrix.shape != (self.n, self.n):
            raise ValueError("Dimensiones incompatibles de la forma cuadrática")
        if not (np.isfinite(self.matrix).all() and np.isfinite(self.linear).all()
                and np.isfinite(self.constant)):
            raise ValueError("Los coeficientes deben ser finitos")

    @property
    def n(self):
        return self.linear.size

    def energy(self, bits):
        """Energía de un estado o de una matriz de estados (último eje = variables)."""
        bits = np.asarray(bits)
        return (np.einsum("...i,ij,...j->...", bits, self.matrix, bits)
                + np.einsum("...i,i->...", bits, self.linear) + self.constant)

    def ising(self):
        """Constante, campos Z, acoples ZZ triangulares, con z_i = (1 - Z_i)/2."""
        diagonal = self.linear + self.matrix.diagonal()
        pairs = np.triu(self.matrix + self.matrix.T, k=1)
        couplings = pairs / 4
        fields = -diagonal / 2 - couplings.sum(axis=0) - couplings.sum(axis=1)
        offset = self.constant + diagonal.sum() / 2 + couplings.sum()
        return float(offset), fields, couplings


@dataclass
class SolverResult:
    bits: np.ndarray
    energy: float
    metrics: dict


def _bits(indices, n):
    return ((np.asarray(indices)[..., None] >> np.arange(n)) & 1).astype(np.int8)


def _process_peak_rss_bytes():
    try:
        import resource
    except ImportError:
        return None
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return int(peak if sys.platform == "darwin" else 1024 * peak)


def _optimal_mask(energies, reference, qubo):
    # Tolerancia relativa a la escala de la función, admitiendo cancelación del offset.
    scale = abs(qubo.constant) + np.abs(qubo.matrix).sum() + np.abs(qubo.linear).sum()
    return np.abs(energies - reference) <= 64 * np.finfo(float).eps * max(scale, 1e-300)


def _select(qubo, states, energies, counts, feasible_k, exact_energy, metrics):
    feasible = np.ones(len(states), dtype=bool) if feasible_k is None else states.sum(axis=1) == feasible_k
    present = counts > 0
    raw_best = np.argmin(np.where(present, energies, np.inf))
    eligible = feasible & present
    found = bool(eligible.any())
    best = int(np.argmin(np.where(eligible, energies, np.inf))) if found else raw_best
    matches = None if exact_energy is None else _optimal_mask(energies, exact_energy, qubo) & feasible
    metrics.update(
        raw_best_energy=float(energies[raw_best]), raw_best_bits=states[raw_best].tolist(),
        feasible_found=found, feasible_rate=float(counts[feasible].sum() / counts.sum()),
        gap=None if exact_energy is None else float(energies[best] - exact_energy) if found else None,
        optimal_rate=None if matches is None else float(counts[matches].sum() / counts.sum()),
    )
    return SolverResult(states[best].copy(), float(energies[best]), metrics)


def _anneal(qubo, seed, budget):
    rng = np.random.default_rng(seed)
    state = rng.integers(0, 2, qubo.n, dtype=np.int8)
    current = float(qubo.energy(state))
    states = np.empty((budget, qubo.n), dtype=np.int8)
    energies = np.empty(budget)
    states[0], energies[0] = state, current
    diagonal = qubo.linear + np.diag(qubo.matrix)
    pairs = np.triu(qubo.matrix + qubo.matrix.T, 1)
    flip_bound = np.abs(diagonal) + np.abs(pairs + pairs.T).sum(axis=1)
    start_temperature = max(float(flip_bound.max()), np.finfo(float).tiny)
    fractions = np.geomspace(1.0, 0.005, budget - 1)
    for step, fraction in enumerate(fractions, start=1):
        bit = rng.integers(qubo.n)
        state[bit] ^= 1
        proposal = float(qubo.energy(state))
        change = proposal - current
        if change <= 0 or rng.random() < np.exp(-change / (start_temperature * fraction)):
            current = proposal
        else:
            state[bit] ^= 1
        states[step], energies[step] = state, current
    return states, energies, {
        "temperature_start": start_temperature, "temperature_end": 0.005 * start_temperature,
        "evaluations": budget, "budget_unit": "initial_state_plus_single_bit_proposals",
    }


@lru_cache(maxsize=1)
def _aer_modules():
    from qiskit import QuantumCircuit
    from qiskit.circuit import ParameterVector
    from qiskit_aer import AerSimulator

    return QuantumCircuit, ParameterVector, AerSimulator


class _AerCircuit:
    def __init__(self, n, depth, fields, edges):
        QuantumCircuit, ParameterVector, AerSimulator = _aer_modules()
        self.engine = AerSimulator(method="statevector", device="CPU", max_parallel_threads=1)
        self.angles = ParameterVector("angle", 2 * depth)
        circuit = QuantumCircuit(n)
        circuit.h(range(n))
        for layer in range(depth):
            gamma, beta = self.angles[2*layer:2*layer+2]
            for bit, field in fields:
                circuit.rz(2 * field * gamma, bit)
            for first, second, weight in edges:
                circuit.rzz(2 * weight * gamma, first, second)
            circuit.rx(2 * beta, range(n))
        self.gate_counts = dict(circuit.count_ops())
        self.circuit_depth = circuit.depth()
        self.measured = circuit.copy()
        self.measured.measure_all()
        circuit.save_statevector()
        self.circuit = circuit

    def _bound(self, circuit, angles):
        return circuit.assign_parameters(dict(zip(self.angles, angles)))

    def probabilities(self, angles):
        bound = self._bound(self.circuit, angles)
        state = self.engine.run(bound, shots=1).result().get_statevector()
        return np.abs(np.asarray(state)) ** 2

    def counts(self, angles, shots, seed):
        bound = self._bound(self.measured, angles)
        counts = self.engine.run(bound, shots=shots, seed_simulator=seed).result().get_counts()
        array = np.zeros(2 ** bound.num_qubits, dtype=int)
        for bitstring, count in counts.items():
            array[int(bitstring, 2)] = count
        return array


class _NumpyCircuit:
    """Simulación ideal alternativa: costos Z/ZZ conmutativos y mezcladores Rx locales."""

    def __init__(self, states, depth, fields, edges):
        n = states.shape[1]
        spins = 1 - 2 * states
        self.diagonal = np.zeros(len(states))
        for bit, field in fields:
            self.diagonal += field * spins[:, bit]
        for first, second, weight in edges:
            self.diagonal += weight * spins[:, first] * spins[:, second]
        self.n = n
        self.gate_counts = {key: count for key, count in
                            (("h", n), ("rz", depth * len(fields)),
                             ("rzz", depth * len(edges)), ("rx", depth * n)) if count}
        # Profundidad lógica ASAP en el mismo orden que el circuito explícito de Aer.
        levels = np.ones(n, dtype=int)
        for _ in range(depth):
            for bit, _field in fields:
                levels[bit] += 1
            for first, second, _weight in edges:
                levels[first] = levels[second] = 1 + max(levels[first], levels[second])
            levels += 1
        self.circuit_depth = int(levels.max())

    def probabilities(self, angles):
        state = np.full(len(self.diagonal), len(self.diagonal) ** -0.5, dtype=complex)
        for gamma, beta in np.asarray(angles).reshape(-1, 2):
            state *= np.exp(-1j * gamma * self.diagonal)
            for bit in range(self.n):
                blocks = state.reshape(-1, 2, 1 << bit)
                lower = blocks[:, 0].copy()
                upper = blocks[:, 1].copy()
                blocks[:, 0] = np.cos(beta) * lower - 1j * np.sin(beta) * upper
                blocks[:, 1] = np.cos(beta) * upper - 1j * np.sin(beta) * lower
        return np.abs(state) ** 2


def _qaoa(qubo, states, energies, seed, budget, shots, depth, optimizer, backend,
          exact_energy, feasible_k, metrics):
    if depth < 1 or shots < 1 or optimizer not in ("COBYLA", "Nelder-Mead"):
        raise ValueError("Verifique profundidad, shots y optimizador de QAOA")
    if backend not in ("auto", "aer", "numpy"):
        raise ValueError("Backend desconocido")
    if budget < 2 * depth + 1:
        raise ValueError("QAOA requiere al menos 2*p+1 evaluaciones")
    _, fields, couplings = qubo.ising()
    scale = max(float(np.max(np.abs(fields))), float(np.max(np.abs(couplings)))) or 1.
    active_fields = [(int(bit), float(fields[bit] / scale)) for bit in np.flatnonzero(fields)]
    edges = [(int(i), int(j), float(couplings[i, j] / scale)) for i, j in zip(*np.nonzero(couplings))]
    use_aer = backend != "numpy"
    if use_aer:
        try:
            _aer_modules()
        except ImportError as exc:
            if backend == "aer":
                raise
            metrics["fallback_reason"] = str(exc)
            use_aer = False
    circuit = (_AerCircuit(qubo.n, depth, active_fields, edges) if use_aer
               else _NumpyCircuit(states, depth, active_fields, edges))
    best_score = np.inf
    best_angles = None
    best_prob = None
    calls = 0
    simulator_s = 0.
    centered = (energies - energies[0]) / scale

    def objective(angles):
        nonlocal best_score, best_angles, best_prob, calls, simulator_s
        start = perf_counter()
        prob = circuit.probabilities(angles)
        simulator_s += perf_counter() - start
        calls += 1
        score = float(np.dot(prob, centered))
        if score < best_score:
            best_score, best_angles, best_prob = score, angles.copy(), prob
        return score

    # Misma ley inicial por semilla, independiente de la medición final.
    rng = np.random.default_rng(seed)
    initial = rng.uniform(0.05, 0.8, size=2*depth)
    options = {"maxiter": budget, "rhobeg": 0.6} if optimizer == "COBYLA" else {"maxfev": budget}
    status = minimize(objective, initial, method=optimizer, options=options, tol=1e-6)
    start = perf_counter()
    if use_aer:
        counts = circuit.counts(best_angles, shots, seed)
    else:
        counts = np.random.default_rng(seed + 1).multinomial(shots, best_prob / best_prob.sum())
    simulator_s += perf_counter() - start
    feasible = np.ones(len(states), bool) if feasible_k is None else states.sum(axis=1) == feasible_k
    matches = None if exact_energy is None else _optimal_mask(energies, exact_energy, qubo) & feasible
    metrics.update(
        backend="qiskit_aer" if use_aer else "numpy_statevector",
        backend_version=version("qiskit-aer") if use_aer else np.__version__,
        qubits=int(qubo.n), depth=depth, hamiltonian_terms=len(active_fields)+len(edges),
        gate_counts=circuit.gate_counts, circuit_depth=circuit.circuit_depth, shots=shots,
        evaluations=calls, circuit_evaluations=calls + int(use_aer), optimizer=optimizer,
        optimizer_success=bool(status.success), optimizer_message=str(status.message),
        budget_unit="statevector_expectation_calls", cost_scale=scale,
        angles=best_angles.tolist(), probability_feasible=float(best_prob[feasible].sum()),
        probability_optimal=None if matches is None else float(best_prob[matches].sum()),
        expectation=float(np.dot(best_prob, energies)), simulator_s=simulator_s,
        statevector_bytes=int(16 * len(states)), shot_mode="circuit_measurement" if use_aer else "born_sampling",
    )
    return _select(qubo, states, energies, counts, feasible_k, exact_energy, metrics)


def solve(qubo, method, *, seed=20261, budget=32, shots=128, depth=1, optimizer="COBYLA",
          feasible_k=None, backend="auto", exact_energy=None):
    """Selecciona la muestra de menor energía admisible si la corrida encontró alguna.

    El exacto enumera todos los estados. SA emplea un estado inicial y budget-1
    propuestas. QAOA utiliza hasta budget evaluaciones analíticas y una medición final.
    exact_energy sirve exclusivamente para métricas a posteriori.
    """
    if budget < 1 or (feasible_k is not None and not 0 <= feasible_k <= qubo.n):
        raise ValueError("Presupuesto o cardinalidad fuera del intervalo permitido")
    start = perf_counter()
    metrics = {"method": method, "seed": seed, "budget": budget}
    if method == "sa":
        states, energies, anneal_metrics = _anneal(qubo, seed, budget)
        metrics.update(anneal_metrics)
        result = _select(qubo, states, energies, np.ones(budget, int), feasible_k, exact_energy, metrics)
    elif method in ("exact", "qaoa"):
        if qubo.n > 16:
            raise ValueError("Este piloto limita la enumeración y el vector de estado a 16 bits")
        states = _bits(np.arange(2 ** qubo.n), qubo.n)
        energies = qubo.energy(states)
        if method == "qaoa":
            result = _qaoa(qubo, states, energies, seed, budget, shots, depth, optimizer, backend,
                           exact_energy, feasible_k, metrics)
        else:
            metrics.update(evaluations=len(states), budget_unit="all_bitstrings")
            result = _select(qubo, states, energies, np.ones(len(states), int),
                             feasible_k, exact_energy, metrics)
    else:
        raise ValueError(f"Solver desconocido: {method}")
    metrics.update(elapsed_s=perf_counter()-start, process_peak_rss_bytes=_process_peak_rss_bytes())
    return result
