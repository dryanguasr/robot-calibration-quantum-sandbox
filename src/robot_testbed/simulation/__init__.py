"""Banco sintético 6R. Las observaciones y la verdad física se entregan por separado."""

from .kinematics import fk
from .model import evaluate_commands

__all__ = ["fk", "make_dataset", "evaluate_commands"]


def make_dataset(seed: int, profile: str = "L2"):
    """Genera observaciones válidas y verdad física alineadas por muestra."""
    from .datasets import make_dataset as generate

    return generate(seed, profile)
