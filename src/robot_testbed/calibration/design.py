"""Small prospective pose-selection comparisons for the classical benchmark."""

from itertools import combinations

import numpy as np
from scipy.optimize import linear_sum_assignment
from scipy.spatial.distance import cdist
from scipy.stats import qmc

from .model import OffsetProblem, fit_offsets, metrics, predict


def criteria(information):
    eig = np.linalg.eigvalsh(information)
    return {"D": float(np.sum(np.log(eig))), "A": -float(np.sum(1 / eig)), "E": float(eig[0])}


def designs(joints, blocks, k, seed):
    n = len(joints)
    prior = np.eye(6) * np.trace(blocks.sum(axis=0)) / 6 * 1e-8

    def score(indices, criterion):
        return criteria(prior + blocks[list(indices)].sum(axis=0))[criterion]

    rng = np.random.default_rng(seed)
    scaled = (joints - joints.min(axis=0)) / np.maximum(np.ptp(joints, axis=0), 1e-12)
    samples = qmc.LatinHypercube(d=6, seed=seed).random(k)
    _, matched = linear_sum_assignment(cdist(samples, scaled))
    result = {"random": rng.choice(n, size=k, replace=False).tolist(), "latin_hypercube": matched.tolist()}
    # Uniform coverage by farthest-first traversal from the panel centroid.
    kept = [int(np.argmin(np.linalg.norm(scaled - .5, axis=1)))]
    for _ in range(1, k):
        available = [i for i in range(n) if i not in kept]
        distances = cdist(scaled[available], scaled[kept]).min(axis=1)
        kept.append(available[int(distances.argmax())])
    result["maximin"] = kept
    for criterion in ("A", "D", "E"):
        kept = []
        for _ in range(k):
            remain = [i for i in range(n) if i not in kept]
            kept.append(max(remain, key=lambda i: score(kept + [i], criterion)))
        result["greedy_" + criterion] = sorted(kept)
    current = result["greedy_D"]
    while True:
        swaps = [sorted((set(current) - {old}) | {new}) for old in current for new in range(n) if new not in current]
        candidate = max(swaps, key=lambda s: score(s, "D"))
        if score(candidate, "D") <= score(current, "D") + 1e-10:
            break
        current = candidate
    result["exchange_D"] = current
    result["exact_D"] = list(max(combinations(range(n), k), key=lambda s: score(s, "D")))
    return result, prior


def evaluate_designs(fk, observed, train, test, physical_test_poses, seed):
    q = observed["q_enc"]
    commanded = observed["q_cmd"]
    _, distinct = np.unique(commanded[train], axis=0, return_index=True)
    pool = np.sort(np.random.default_rng(seed + 301).choice(train[distinct], size=12, replace=False))
    covariance = observed.get("pose_covariance")
    design = OffsetProblem(fk, commanded[pool], fk(commanded[pool]), covariance[pool] if covariance is not None else None)
    jac = design.jacobian(np.zeros(6)).reshape(len(pool), 6, 6)
    blocks = jac.transpose(0, 2, 1) @ jac
    rows = []
    for k in (3, 5):
        methods, prior = designs(commanded[pool], blocks, k, seed + k)
        for name, members in methods.items():
            selected = pool[members]
            info = prior + blocks[members].sum(axis=0)
            row = {"method": name, "k": k, "candidate_indices": members, "selected_rows": selected.tolist(),
                   "criteria": criteria(info)}
            problem = OffsetProblem(fk, q[selected], observed["T_measured"][selected],
                                    covariance[selected] if covariance is not None else None)
            singular = np.linalg.svd(problem.jacobian(np.zeros(6)), compute_uv=False)
            row["rank"] = int(np.sum(singular > singular[0] * 1e-8))
            if row["rank"] == 6:
                fit = fit_offsets(problem, "soft_l1")
                row.update(converged=fit.converged, test_physical=metrics(predict(fk, q[test], fit.offsets), physical_test_poses))
            rows.append(row)
    return {"candidate_rows": pool.tolist(), "comparisons": rows}
