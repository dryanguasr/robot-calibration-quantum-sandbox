"""Utilidades numéricas de las prácticas. Todos los ángulos internos usan radianes."""

from pathlib import Path
import sys

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def position_jacobian(q, axes=(0, 1, 2), h=1e-6):
    """Sensibilidad del TCP a offsets articulares, en m/rad."""
    from robot_testbed.simulation import fk

    basis = np.eye(6)
    return np.column_stack([
        (fk(q + h * basis[i])[:3, 3] - fk(q - h * basis[i])[:3, 3]) / (2 * h)
        for i in axes
    ])


def positions(configurations):
    from robot_testbed.simulation import fk

    return np.array([fk(q)[:3, 3] for q in configurations])


def valid_rows(observed, partition):
    return ((observed["split"] == partition)
            & np.isfinite(observed["T_measured"][:, :3, 3]).all(axis=1)
            & np.isfinite(observed["q_enc"]).all(axis=1))


def linear_system(observed, n_train=36, axes=(0, 1, 2)):
    rows = np.flatnonzero(valid_rows(observed, "train"))
    rows = rows[np.linspace(0, len(rows) - 1, min(n_train, len(rows)), dtype=int)]
    q = observed["q_enc"][rows]
    j = np.vstack([position_jacobian(point, axes) for point in q])
    r = (observed["T_measured"][rows, :3, 3] - positions(q)).reshape(-1)
    return j, r
