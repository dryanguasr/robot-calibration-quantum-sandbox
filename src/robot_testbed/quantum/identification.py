"""A1. Identificación de offsets por mínimos cuadrados y actualizaciones QUBO."""

from dataclasses import dataclass
from time import perf_counter

import numpy as np
from scipy.optimize import least_squares, lsq_linear


BITS_PER_OFFSET = 3
START_RADIUS_RAD = 0.08
RIDGE_M2_PER_RAD2 = 1e-8
PARAMETER_COUNT = 2
TRAIN_POSES = 24
PLANAR_LENGTHS_M = (0.28, 0.20)


def planar_position(q, offsets):
    """Calcula la posición planar nominal para una colección de poses."""
    t1, t2 = (q + offsets).T
    a, b = PLANAR_LENGTHS_M
    return np.column_stack((a * np.cos(t1) + b * np.cos(t1 + t2),
                            a * np.sin(t1) + b * np.sin(t1 + t2)))


def planar_dataset(seed):
    """Genera trayectorias independientes, flexión, sesgo de encoder y metrología."""
    rng = np.random.default_rng(seed)
    n_groups, samples = 12, 26
    phase = np.linspace(0, 2 * np.pi, samples, endpoint=False)
    trajectories = []
    for _ in range(n_groups):
        offset = rng.uniform(-0.6, 0.6, 2)
        angle = rng.uniform(-np.pi, np.pi, 2)
        trajectories.append(offset + np.column_stack((
            0.72 * np.sin(phase + angle[0]), 0.93 * np.sin(2 * phase + angle[1]))))
    q = np.vstack(trajectories)
    true_offsets = rng.uniform(-0.035, 0.035, 2)
    load_deflection = np.column_stack((0.002 * np.cos(q[:, 0]),
                                       0.003 * np.sin(q.sum(axis=1))))
    clean = planar_position(q + load_deflection, true_offsets)
    measured = clean + rng.normal(0.0, 0.0003, clean.shape)
    group = np.repeat(np.arange(n_groups), samples)
    observed = dict(q_enc=q + rng.normal(0.0, 0.0004, q.shape), position=measured,
                    group=group, split=np.where(group < 8, "train",
                                                np.where(group < 10, "validation", "test")))
    return observed, dict(position=clean, offsets=true_offsets)


def make_spatial_model(fk):
    """El modelo nominal 6R ajusta solo los offsets de las articulaciones 1 y 2."""
    def position(q, offsets):
        corrected = np.array(q, copy=True)
        corrected[:, :2] += offsets
        return fk(corrected)[:, :3, 3]
    return position


def select_indices(observed, seed):
    """Reparte hasta 24 observaciones de entrenamiento entre trayectorias."""
    q = np.asarray(observed["q_enc"])
    measured = measured_position(observed)
    valid = np.isfinite(q).all(axis=1) & np.isfinite(measured).all(axis=1)
    groups = np.asarray(observed["group"])
    split = np.asarray(observed["split"])
    if any(np.unique(split[groups == g]).size != 1 for g in np.unique(groups)):
        raise ValueError("Una trayectoria pertenece a más de una partición")
    training = np.flatnonzero(valid & (split == "train"))
    test = np.flatnonzero(valid & (split == "test"))
    rng = np.random.default_rng(seed)
    shuffled_groups = rng.permutation(np.unique(groups[training]))
    queues = [list(rng.permutation(training[groups[training] == g])) for g in shuffled_groups]
    chosen = []
    while len(chosen) < min(TRAIN_POSES, training.size):
        for queue in queues:
            if queue:
                chosen.append(queue.pop())
            if len(chosen) == TRAIN_POSES:
                break
    if len(chosen) < PARAMETER_COUNT or not test.size:
        raise ValueError("Se necesitan observaciones finitas de entrenamiento y prueba")
    return np.array(sorted(chosen)), test


def measured_position(data):
    if "position" in data:
        return np.asarray(data["position"])
    return np.asarray(data["T_measured"])[:, :3, 3]


class TrainingObjective:
    """Contabiliza llamadas al modelo sobre el mismo conjunto de poses."""

    def __init__(self, position, q, measured):
        self.position = position
        self.q = q
        self.measured = measured
        self.model_calls = 0

    def residual(self, offsets):
        self.model_calls += 1
        return (self.measured - self.position(self.q, offsets)).ravel() / np.sqrt(len(self.q))

    def sensitivity(self, offsets):
        step = 1e-6
        columns = []
        for d in step * np.eye(len(offsets)):
            columns.append((self.residual(offsets - d) - self.residual(offsets + d)) / (2 * step))
        return np.column_stack(columns)


@dataclass
class Grid:
    lower: np.ndarray
    weights: np.ndarray
    quadratic: np.ndarray
    linear: np.ndarray
    constant: float
    augmented: np.ndarray
    target: np.ndarray

    def decode(self, bits):
        return self.lower + self.weights @ bits

    @property
    def upper(self):
        return self.decode(np.ones(self.weights.shape[1]))


def build_grid(sensitivity, residual, radius=START_RADIUS_RAD, bits=BITS_PER_OFFSET,
               ridge=RIDGE_M2_PER_RAD2):
    """Representa ||r-Jδ||² + λ||δ||² exactamente con δ=a+Bz."""
    n = sensitivity.shape[1]
    if radius <= 0 or bits < 2 or ridge < 0:
        raise ValueError("Intervalo, resolución o regularización fuera de rango")
    step = radius / 2 ** (bits - 1)
    lower = np.full(n, -float(radius))
    weights = np.kron(np.eye(n), step * 2.0 ** np.arange(bits))
    augmented = np.vstack((sensitivity, np.sqrt(ridge) * np.eye(n)))
    target = np.r_[residual, np.zeros(n)]
    centered = target - augmented @ lower
    binary_design = augmented @ weights
    return Grid(lower, weights, binary_design.T @ binary_design,
                -2 * binary_design.T @ centered, float(centered @ centered), augmented, target)


def squared_norm(array):
    return float(array @ array)


def initial_reference(grid):
    """Distingue el recorte de la caja del redondeo de la rejilla y del solver."""
    from .solvers import Qubo, solve

    free = np.linalg.lstsq(grid.augmented, grid.target, rcond=None)[0]
    # BVLS es suficiente para estas instancias densas de dos parámetros.
    bounded = lsq_linear(grid.augmented, grid.target, bounds=(grid.lower, grid.upper),
                         method="bvls", tol=1e-13).x
    free_energy = squared_norm(grid.target - grid.augmented @ free)
    box_energy = squared_norm(grid.target - grid.augmented @ bounded)
    binary = solve(Qubo(grid.quadratic, grid.linear, grid.constant), "exact")
    return dict(initial_unconstrained_m2=free_energy, initial_bounded_m2=box_energy,
                initial_exact_m2=float(binary.energy),
                initial_box_gap_m2=max(0., box_energy - free_energy),
                initial_grid_gap_m2=max(0., float(binary.energy) - box_energy))


def fit_binary(obj, first_grid, reference, method, seed, rounds, budget, shots):
    from .solvers import Qubo, solve

    offsets = np.zeros(PARAMETER_COUNT)
    history = []
    construct_s = solver_s = post_s = 0.
    first_solver_gap = None
    for iteration in range(rounds):
        start = perf_counter()
        residual = obj.residual(offsets)
        radius = START_RADIUS_RAD * 0.5 ** iteration
        grid = first_grid if iteration == 0 else build_grid(obj.sensitivity(offsets), residual, radius)
        qubo = Qubo(grid.quadratic, grid.linear, grid.constant)
        construct_s += perf_counter() - start
        start = perf_counter()
        result = solve(qubo, method, seed=seed + 7919 * iteration, budget=budget,
                       shots=shots, depth=1, exact_energy=reference["initial_exact_m2"]
                       if iteration == 0 else None)
        solver_s += perf_counter() - start
        start = perf_counter()
        delta = grid.decode(result.bits)
        before = squared_norm(residual)
        proposal = squared_norm(obj.residual(offsets + delta))
        accepted = proposal < before
        if accepted:
            offsets += delta
        if iteration == 0:
            first_solver_gap = max(0., float(result.energy) - reference["initial_exact_m2"])
        history.append(dict(iteration=iteration, step_rad=float(grid.weights[0, 0]),
                            bits=result.bits.tolist(), delta_rad=delta.tolist(), accepted=accepted,
                            original_before_m2=before, original_proposal_m2=proposal,
                            linear_energy_m2=float(result.energy), solver_metrics=result.metrics))
        post_s += perf_counter() - start
    return offsets, dict(construction_s=construct_s, solver_s=solver_s, post_s=post_s,
                         history=history, initial_solver_gap_m2=first_solver_gap,
                         stop_reason="round_cap")


def fit_continuous(obj, method, sensitivity, residual, max_steps=12):
    start = perf_counter()
    offsets = np.zeros(PARAMETER_COUNT)
    stop = "nominal"
    if method == "svd":
        offsets = np.linalg.lstsq(sensitivity, residual, rcond=None)[0]
        stop = "one_linearization"
    elif method == "gauss_newton":
        stop = "iteration_cap"
        for iteration in range(max_steps):
            if iteration:
                residual = obj.residual(offsets)
                sensitivity = obj.sensitivity(offsets)
            delta = np.linalg.lstsq(sensitivity, residual, rcond=None)[0]
            candidate = offsets + delta
            if squared_norm(obj.residual(candidate)) >= squared_norm(residual):
                stop = "no_decrease"
                break
            offsets = candidate
            if np.linalg.norm(delta) < 1e-9:
                stop = "small_step"
                break
    elif method in ("lm", "trf"):
        bounds = (-0.15, 0.15) if method == "trf" else (-np.inf, np.inf)
        fit = least_squares(obj.residual, offsets, jac=lambda x: -obj.sensitivity(x),
                            method=method, bounds=bounds, max_nfev=max_steps,
                            ftol=1e-10, xtol=1e-10, gtol=1e-10)
        offsets = fit.x
        stop = fit.message
    elapsed = perf_counter() - start
    return offsets, dict(construction_s=0., solver_s=elapsed, post_s=0.,
                         history=[], stop_reason=stop, initial_solver_gap_m2=None)


def rmse_mm(error):
    return float(1000 * np.sqrt(np.mean(np.sum(error ** 2, axis=1))))


def evaluate_robot(seed, observed, truth, position, robot, profile):
    start = perf_counter()
    train, test = select_indices(observed, seed)
    q = np.asarray(observed["q_enc"])
    measured = measured_position(observed)
    obj = TrainingObjective(position, q[train], measured[train])
    prep_s = perf_counter() - start
    start = perf_counter()
    zero = np.zeros(PARAMETER_COUNT)
    sensitivity = obj.sensitivity(zero)
    residual = obj.residual(zero)
    initial_calls = obj.model_calls
    singular = np.linalg.svd(sensitivity, compute_uv=False)
    if np.linalg.matrix_rank(sensitivity) < PARAMETER_COUNT:
        raise ValueError(f"{robot}: los dos offsets no son identificables con las poses elegidas")
    initial_linear_s = perf_counter() - start
    start = perf_counter()
    grid = build_grid(sensitivity, residual)
    initial_grid_s = perf_counter() - start
    start = perf_counter()
    reference = initial_reference(grid)
    diagnostic_s = perf_counter() - start
    rounds = {"smoke": 2, "pilot": 4, "full": 6}[profile]
    budget = 2 ** (BITS_PER_OFFSET * PARAMETER_COUNT)
    shots = budget
    rows = []
    for method in ("nominal", "svd", "gauss_newton", "lm", "trf", "exact", "sa", "qaoa"):
        obj.model_calls = 0
        binary = method in ("exact", "sa", "qaoa")
        if binary:
            offsets, details = fit_binary(obj, grid, reference, method, seed, rounds, budget, shots)
        else:
            offsets, details = fit_continuous(obj, method, sensitivity, residual)
        calls = obj.model_calls
        start = perf_counter()
        train_score = rmse_mm(position(q[train], offsets) - measured[train])
        test_prediction = position(q[test], offsets)
        test_score = rmse_mm(test_prediction - measured[test])
        physical_score = parameter_error = None
        if truth is not None:
            physical = (np.asarray(truth["position"]) if robot == "2R" else
                        np.asarray(truth["T_true"])[:, :3, 3])
            physical_score = rmse_mm(test_prediction - physical[test])
            if robot == "2R":
                parameter_error = float(np.linalg.norm(offsets - truth["offsets"]))
        details["post_s"] += perf_counter() - start
        uses_initial = binary or method in ("svd", "gauss_newton")
        details["construction_s"] += (initial_linear_s if uses_initial else 0.) + (
            initial_grid_s if binary else 0.)
        row = dict(seed=int(seed), robot=robot, method=method, profile=profile,
                   offsets_rad=offsets.tolist(), train_n=len(train), test_n=len(test),
                   train_indices=train.tolist(), train_rmse_mm=train_score, test_rmse_mm=test_score,
                   test_physical_rmse_mm=physical_score, parameter_l2_rad=parameter_error,
                   train_model_calls=calls + (initial_calls if uses_initial else 0),
                   rank=PARAMETER_COUNT, singular_values_m_per_rad=singular.tolist(),
                   preparation_s=prep_s, reference_diagnostic_s=diagnostic_s,
                   **reference, **details)
        row["elapsed_s"] = sum(row[key] for key in ("preparation_s", "construction_s",
                                                     "solver_s", "post_s"))
        rows.append(row)
    return rows


def run_identification(seed, observed, fk, profile="pilot", *, truth=None):
    """Ejecuta A1 sobre un 2R independiente y una realización 6R del simulador."""
    planar_obs, planar_truth = planar_dataset(seed)
    return (evaluate_robot(seed, planar_obs, planar_truth, planar_position, "2R", profile) +
            evaluate_robot(seed, observed, truth, make_spatial_model(fk), "6R", profile))
