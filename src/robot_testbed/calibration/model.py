"""Geometric offset calibration with a fixed nominal base, tool and DH table."""

from dataclasses import dataclass
from time import perf_counter

import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation


METHODS = ("nominal", "svd", "gauss_newton", "lm", "trf", "huber", "soft_l1", "multistart")
POSITION_SCALE_M = 0.001
ANGLE_SCALE_RAD = np.deg2rad(0.25)
OFFSET_LIMIT_RAD = np.deg2rad(8.0)


def predict(fk, joints, offsets):
    """Evaluate the actual nominal model on unmodified encoder readings."""
    return fk(np.asarray(joints) + offsets)


def pose_difference(predicted, target):
    """Translation error and orientation log, both in the measurement base frame."""
    delta = predicted[:, :3, :3] @ target[:, :3, :3].transpose(0, 2, 1)
    return predicted[:, :3, 3] - target[:, :3, 3], Rotation.from_matrix(delta).as_rotvec()


class OffsetProblem:
    """Fitting receives only encoder readings and external metrology."""
    def __init__(self, fk, joints, measured, covariance=None):
        self.fk = fk
        self.joints = np.asarray(joints)
        self.measured = np.asarray(measured)
        if self.joints.ndim != 2 or self.joints.shape[1] != 6 or self.measured.shape != (len(self.joints), 4, 4):
            raise ValueError("Expected complete pose measurements paired with six encoder readings")
        scale = np.repeat([POSITION_SCALE_M, ANGLE_SCALE_RAD], 3)
        total_covariance = np.diag(scale**2)
        if covariance is not None:
            total_covariance = total_covariance + covariance
        self.whitener = np.linalg.inv(np.linalg.cholesky(total_covariance))
        self.calls = 0

    def poses(self, offsets):
        return predict(self.fk, self.joints, offsets)

    def residual(self, offsets):
        self.calls += 1
        position, orientation = pose_difference(self.poses(offsets), self.measured)
        r = np.column_stack((position, orientation))
        return (self.whitener @ r[:, :, None]).ravel()

    def jacobian(self, offsets, step=1e-6):
        return np.column_stack([
            (self.residual(offsets + d) - self.residual(offsets - d)) / (2 * step)
            for d in np.eye(6) * step
        ])


def observability(problem):
    j = problem.jacobian(np.zeros(6))
    _, s, vt = np.linalg.svd(j, full_matrices=False)
    rank = int(np.sum(s > s[0] * 1e-8))
    result = {"rank": rank, "singular_values": s.tolist(), "condition_number": None}
    if rank == 6:
        covariance = (vt.T / s**2) @ vt
        scale = np.sqrt(np.diag(covariance))
        result.update(condition_number=float(s[0] / s[-1]),
                      parameter_correlation=(covariance / np.outer(scale, scale)).tolist())
    return result


@dataclass
class Estimate:
    offsets: np.ndarray
    converged: bool
    calls: int
    duration_s: float
    status: str
    starts: list


def fit_offsets(problem, method, seed=0):
    if method not in METHODS:
        raise ValueError(f"Unknown method {method}")
    start_time, start_calls = perf_counter(), problem.calls
    offsets = np.zeros(6)
    outcomes = []
    converged, status = True, "reference"
    if method == "svd":
        offsets = np.linalg.lstsq(problem.jacobian(offsets), -problem.residual(offsets), rcond=1e-8)[0]
        status = "one_linear_step"
    elif method == "gauss_newton":
        converged, status = False, "iteration_limit"
        for _ in range(16):
            residual = problem.residual(offsets)
            direction = np.linalg.lstsq(problem.jacobian(offsets), -residual, rcond=1e-8)[0]
            if np.linalg.norm(direction) < 1e-9:
                converged, status = True, "step_tolerance"
                break
            for factor in (1., .5, .25, .125, .0625):
                trial = problem.residual(offsets + factor * direction)
                if trial @ trial < residual @ residual:
                    offsets += factor * direction
                    break
            else:
                status = "line_search_stalled"
                break
    elif method != "nominal":
        starts = [offsets]
        if method == "multistart":
            rng = np.random.default_rng(seed)
            starts.extend(rng.uniform(-0.05, 0.05, (2, 6)))
        solutions = []
        for initial in starts:
            is_lm = method == "lm"
            result = least_squares(
                problem.residual, initial, method="lm" if is_lm else "trf",
                bounds=(-np.inf, np.inf) if is_lm else (-OFFSET_LIMIT_RAD, OFFSET_LIMIT_RAD),
                loss=method if method in ("huber", "soft_l1") else "linear",
                ftol=1e-9, xtol=1e-9, gtol=1e-9, max_nfev=120,
            )
            solutions.append(result)
            outcomes.append({"initial_rad": initial.tolist(), "cost": float(result.cost),
                             "converged": bool(result.success), "status": int(result.status)})
        best = min(solutions, key=lambda s: s.cost)
        offsets, converged, status = best.x, bool(best.success), best.message
    return Estimate(offsets, converged, problem.calls - start_calls,
                    perf_counter() - start_time, status, outcomes)


def metrics(predicted, target):
    position, orientation = pose_difference(predicted, target)
    mm = np.linalg.norm(position, axis=1) * 1000
    deg = np.rad2deg(np.linalg.norm(orientation, axis=1))
    return {
        "n": len(mm), "position_rmse_mm": float(np.sqrt(np.mean(mm**2))),
        "position_mae_mm": float(np.mean(mm)), "position_median_mm": float(np.median(mm)),
        "position_p95_mm": float(np.percentile(mm, 95)), "position_max_mm": float(np.max(mm)),
        "orientation_rmse_deg": float(np.sqrt(np.mean(deg**2))),
        "orientation_mae_deg": float(np.mean(deg)),
    }
