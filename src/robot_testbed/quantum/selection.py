"""Diseño experimental A2 con cardinalidad fija y mediciones de prueba reservadas."""

from itertools import combinations
from math import comb
from time import perf_counter

import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation
from scipy.stats import spearmanr

from .solvers import Qubo, solve


JOINTS = (0, 1, 2)
SIGMA_M = 0.001
OFFSET_SCALE_RAD = np.deg2rad(1.0)
OFFSET_BOUND_RAD = np.deg2rad(8.0)
RIDGE = 0.01
PROFILES = {"smoke": (6, (3,)), "pilot": (8, (3, 5)), "full": (10, (3, 5, 7))}


def information_blocks(q_candidates, fk):
    """Fisher por pose para offsets de J1–J3 en unidades de un grado."""
    blocks = []
    for q in q_candidates:
        jac = np.empty((3, len(JOINTS)))
        for column, joint in enumerate(JOINTS):
            step = np.zeros(6)
            step[joint] = 1e-6
            plus = fk(q + step)[:3, 3]
            minus = fk(q - step)[:3, 3]
            jac[:, column] = (plus - minus) / (2e-6) * OFFSET_SCALE_RAD / SIGMA_M
        blocks.append(jac.T @ jac)
    return np.array(blocks)


def log_information(blocks, indices, ridge=RIDGE):
    info = ridge * np.eye(blocks.shape[1]) + blocks[list(indices)].sum(axis=0)
    return float(np.linalg.slogdet(info)[1])


def design_qubo(blocks, k, penalty_factor=1.05, ridge=RIDGE):
    """Taylor de -logdet en el centro fraccional k/N y cota de un cambio de bit."""
    n, dim, _ = blocks.shape
    if not 0 < k < n or ridge <= 0 or penalty_factor < 0:
        raise ValueError("Se requieren 0 < k < N, regularización positiva y penalización no negativa")
    center = (k / n) * blocks.sum(axis=0)
    reference = ridge * np.eye(dim) + center
    inv_chol = np.linalg.solve(np.linalg.cholesky(reference), np.eye(dim))
    whitened = inv_chol @ blocks @ inv_chol.T
    offset = (k / n) * whitened.sum(axis=0)
    linear = -np.trace(whitened, axis1=1, axis2=2) - np.einsum("iab,ab->i", whitened, offset)
    matrix = 0.5 * np.einsum("iab,jab->ij", whitened, whitened)
    constant = -np.linalg.slogdet(reference)[1] + np.trace(offset) + 0.5 * (offset * offset).sum()
    diagonal = np.diag(matrix)
    off_diagonal = matrix - np.diag(diagonal)
    flip_bound = float(np.max(np.abs(linear + diagonal) + 2 * np.abs(off_diagonal).sum(axis=1)))
    penalty = penalty_factor * max(flip_bound, np.finfo(float).eps)
    return Qubo(matrix + penalty, linear - 2 * penalty * k, float(constant + penalty * k**2)), flip_bound, penalty


def _energy(qubo, indices):
    z = np.zeros(len(qubo.linear))
    z[list(indices)] = 1
    return float(qubo.energy(z))


def random_best_proxy(qubo, k, draws, seed):
    """Mejor diseño de draws extracciones uniformes factibles con reemplazo."""
    rng = np.random.default_rng(np.random.SeedSequence(seed, spawn_key=(507, k)))
    designs = np.zeros((draws, qubo.n), dtype=np.int8)
    for state in designs:
        state[rng.choice(qubo.n, k, replace=False)] = 1
    energies = qubo.energy(designs)
    selected = np.flatnonzero(designs[np.argmin(energies)]).tolist()
    return selected, {"design_evaluations": draws, "distinct_designs": len(np.unique(designs, axis=0)),
                      "best_energy": float(np.min(energies)), "feasible_rate": 1.0}


def greedy_design(blocks, k):
    chosen = []
    n_evaluations = 0
    for _ in range(k):
        rest = [i for i in range(len(blocks)) if i not in chosen]
        chosen.append(max(rest, key=lambda i: log_information(blocks, [*chosen, i])))
        n_evaluations += len(rest)
    return sorted(chosen), n_evaluations


def exchange_design(blocks, initial):
    """Intercambios de mejora máxima hasta un óptimo local de un intercambio."""
    selected = set(initial)
    score = log_information(blocks, selected)
    n_evaluations = 1
    while True:
        best_score, best = score, selected
        for old in sorted(selected):
            for new in sorted(set(range(len(blocks))) - selected):
                trial = (selected - {old}) | {new}
                trial_score = log_information(blocks, trial)
                n_evaluations += 1
                if trial_score > best_score + 1e-12:
                    best_score, best = trial_score, trial
        if best is selected:
            return sorted(selected), n_evaluations
        score, selected = best_score, best


def _select_pool(q, split, groups, measured, n, rng):
    train = split == "train"
    if set(groups[train]) & set(groups[~train]):
        raise ValueError("Trayectorias compartidas por entrenamiento y otras particiones")
    rows = np.flatnonzero(train)
    valid = np.isfinite(q[rows]).all(axis=1) & np.isfinite(measured[rows]).all(axis=(1, 2))
    rows = rows[valid]
    if len(rows) < n:
        raise ValueError(f"Se necesitan {n} candidatos de entrenamiento válidos, hay {len(rows)}")
    shuffled_groups = rng.permutation(np.unique(groups[rows]))
    queues = [list(rng.permutation(rows[groups[rows] == g])) for g in shuffled_groups]
    pool = []
    while len(pool) < n:
        for queue in queues:
            if queue:
                pool.append(int(queue.pop()))
            if len(pool) == n:
                break
    return np.array(pool)


def _pose_errors(predicted, measured):
    distance_mm = np.linalg.norm(predicted[:, :3, 3] - measured[:, :3, 3], axis=1) * 1000
    relative = predicted[:, :3, :3].transpose(0, 2, 1) @ measured[:, :3, :3]
    angle_deg = np.rad2deg(Rotation.from_matrix(relative).magnitude())
    return {"test_count": len(predicted),
            "position_rmse_mm": float(np.sqrt(np.mean(distance_mm**2))),
            "position_p95_mm": float(np.percentile(distance_mm, 95)),
            "orientation_rmse_deg": float(np.sqrt(np.mean(angle_deg**2)))}


def _calibrate(q, measured, selected, fk):
    def residual(offsets):
        correction = np.zeros(6)
        correction[list(JOINTS)] = offsets
        pred = np.array([fk(x + correction)[:3, 3] for x in q[selected]])
        return ((pred - measured[selected, :3, 3]) / SIGMA_M).ravel()

    fit = least_squares(residual, np.zeros(len(JOINTS)), method="trf",
                        bounds=(-OFFSET_BOUND_RAD, OFFSET_BOUND_RAD), max_nfev=100,
                        ftol=1e-9, xtol=1e-9, gtol=1e-9)
    correction = np.zeros(6)
    correction[list(JOINTS)] = fit.x
    return correction, {"offsets_rad": fit.x.tolist(), "fit_success": bool(fit.success),
                        "fit_nfev": int(fit.nfev), "fit_status": int(fit.status),
                        "fit_active_bounds": int(np.count_nonzero(fit.active_mask))}


def _score(correction, q_test, fk, measured_test, true_test):
    predicted = np.array([fk(x + correction) for x in q_test])
    metrics = {"measured": _pose_errors(predicted, measured_test)}
    if true_test is not None:
        good = np.isfinite(true_test).all(axis=(1, 2))
        if good.any():
            metrics["physical"] = _pose_errors(predicted[good], true_test[good])
    return metrics


def _oracle(blocks, k, qubo):
    designs = list(combinations(range(len(blocks)), k))
    exact_scores = np.array([log_information(blocks, s) for s in designs])
    proxy_scores = np.array([-_energy(qubo, s) for s in designs])
    best_design = list(designs[int(np.argmax(exact_scores))])
    best_proxy = int(np.argmax(proxy_scores))
    corr = (float(spearmanr(exact_scores, proxy_scores).statistic)
            if np.ptp(exact_scores) > 1e-12 and np.ptp(proxy_scores) > 1e-12 else None)
    return best_design, float(exact_scores.max()), {
        "feasible_designs": len(designs), "spearman_proxy_logdet": corr,
        "taylor_mae": float(np.abs(proxy_scores - exact_scores).mean()),
        "taylor_max_abs_error": float(np.abs(proxy_scores - exact_scores).max()),
        "best_proxy_logdet_loss": float(exact_scores.max() - exact_scores[best_proxy]),
        "best_proxy_design": list(designs[best_proxy])}


def _solver_sweep(blocks, k, seed, base_qubo, budget, shots):
    sensitivity = []
    main = {}
    for factor in (0.0, 0.05, 1.05, 4.0):
        start = perf_counter()
        qubo, bound, penalty = design_qubo(blocks, k, factor)
        construction_s = perf_counter() - start
        if factor == 1.05:
            qubo = base_qubo
        feasible_energy = None
        for method in ("exact", "sa", "qaoa"):
            start = perf_counter()
            result = solve(qubo, method, seed=seed, budget=budget, shots=shots, depth=1,
                           feasible_k=k, exact_energy=feasible_energy)
            elapsed = perf_counter() - start
            if method == "exact":
                global_energy = result.metrics["raw_best_energy"]
                feasible_energy = result.energy
            chosen = np.flatnonzero(result.bits).tolist()
            raw_count = int(sum(result.metrics["raw_best_bits"]))
            sensitivity.append({"k": k, "n": len(blocks), "penalty_factor": factor,
                                "flip_bound": bound, "penalty": penalty, "solver": method,
                                "global_min_energy": global_energy, "feasible_min_energy": feasible_energy,
                                "energy": result.energy,
                                "construction_s": construction_s, "solver_s": elapsed,
                                "raw_best_cardinality": raw_count, **result.metrics})
            if factor == 1.05:
                main[method] = (chosen, elapsed, result.metrics)
    return main, sensitivity


def run_selection(observed, fk, seed, profile="pilot", truth=None):
    """Devuelve evidencia JSON por semilla. El ajuste usa k observaciones exactamente."""
    start = perf_counter()
    n, budgets = PROFILES[profile]
    solver_budget, shots = (12, 64) if profile == "smoke" else (32, 128)
    rng = np.random.default_rng(seed)
    q = np.asarray(observed["q_enc"])
    measured = np.asarray(observed["T_measured"])
    group = np.asarray(observed["group"])
    split = np.asarray(observed["split"])
    pool = _select_pool(q, split, group, measured, n, rng)
    pool_s = perf_counter() - start
    blocks = information_blocks(q[pool], fk)
    prepare_s = perf_counter() - start
    test = (split == "test") & np.isfinite(measured).all(axis=(1, 2)) & np.isfinite(q).all(axis=1)
    if not np.any(test):
        raise ValueError("La partición de prueba carece de observaciones válidas")
    true_test = None if truth is None else np.asarray(truth["T_true"])[test]
    score_args = (q[test], fk, measured[test], true_test)
    output = {"seed": seed, "profile": profile, "candidates": pool.tolist(),
              "candidate_groups": group[pool].tolist(), "test_count": int(test.sum()),
              "candidate_preparation_s": prepare_s, "pool_s": pool_s, "information_s": prepare_s - pool_s,
              "instances": [], "methods": [],
              "penalty_sensitivity": [], "uncalibrated": _score(np.zeros(6), *score_args),
              "config": {"ridge": RIDGE, "sigma_m": SIGMA_M, "offset_scale_rad": OFFSET_SCALE_RAD,
                         "joint_indices": list(JOINTS), "offset_bound_rad": OFFSET_BOUND_RAD,
                         "solver_budget": solver_budget, "shots": shots, "depth": 1}}

    for k in budgets:
        start = perf_counter()
        qubo, bound, penalty = design_qubo(blocks, k)
        construction_s = perf_counter() - start
        start = perf_counter()
        designs = combinations(range(n), k)
        optimum = list(max(designs, key=lambda s: log_information(blocks, s)))
        d_exact_time = perf_counter() - start
        # La auditoría del proxy usa únicamente información nominal de entrenamiento.
        _, best_d, proxy_stats = _oracle(blocks, k, qubo)
        start = perf_counter()
        random = sorted(rng.choice(n, k, replace=False).tolist())
        random_time = perf_counter() - start
        start = perf_counter()
        greedy, evals_greedy = greedy_design(blocks, k)
        greedy_time = perf_counter() - start
        start = perf_counter()
        exchanged, evals_exchange = exchange_design(blocks, random)
        exchange_time = random_time + perf_counter() - start
        choices = {"random": (random, random_time, {"design_evaluations": 0}),
                   "greedy_d": (greedy, greedy_time, {"design_evaluations": evals_greedy}),
                   "exchange_d": (exchanged, exchange_time, {"design_evaluations": evals_exchange}),
                   "exhaustive_d": (optimum, d_exact_time, {"design_evaluations": comb(n, k)})}
        start = perf_counter()
        best_random, random_stats = random_best_proxy(qubo, k, shots, seed)
        choices["random_best_proxy"] = (best_random, perf_counter() - start, random_stats)
        selections, sweep = _solver_sweep(blocks, k, seed, qubo, solver_budget, shots)
        output["penalty_sensitivity"].extend(sweep)
        choices.update(selections)
        exact_energy = selections["exact"][2]["raw_best_energy"]
        output["instances"].append({"n": n, "k": k, "qubo": {"matrix": qubo.matrix.tolist(),
            "linear": qubo.linear.tolist(), "constant": qubo.constant}, "exact_energy": exact_energy,
            "selected_d_optimal": optimum, "logdet_optimum": best_d, "penalty": penalty,
            "flip_bound": bound, "construction_s": construction_s, **proxy_stats})
        for method, (chosen, solver_s, diagnostics) in choices.items():
            start = perf_counter()
            row = {"n": n, "k": k, "method": method, "feasible": len(chosen) == k,
                   "candidate_indices": chosen, "training_rows": pool[chosen].tolist(),
                   "preparation_s": pool_s if method == "random" else prepare_s,
                   "construction_s": construction_s if method in selections or method == "random_best_proxy" else 0.,
                   "solver_s": solver_s, "solver_metrics": diagnostics}
            if row["feasible"]:
                score = log_information(blocks, chosen)
                energy = _energy(qubo, chosen)
                info = blocks[chosen].sum(axis=0)
                eig = np.linalg.eigvalsh(info)
                correction, fit_stats = _calibrate(q, measured, pool[chosen], fk)
                row.update({"proxy_energy": energy, "proxy_gap": max(0., energy - exact_energy),
                            "logdet": score, "logdet_gap": max(0., best_d - score),
                            "d_efficiency": float(np.exp((score - best_d) / len(JOINTS))),
                            "information_eigenvalues": eig.tolist(),
                            "information_rank": int(np.linalg.matrix_rank(info)),
                            **fit_stats, **_score(correction, *score_args)})
            row["postprocessing_s"] = perf_counter() - start
            row["total_s"] = sum(row[key] for key in ("preparation_s", "construction_s", "solver_s", "postprocessing_s"))
            output["methods"].append(row)
    return output
