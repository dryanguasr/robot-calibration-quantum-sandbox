"""Punto de entrada para el piloto cuántico."""

import argparse
from pathlib import Path

from .campaign import run


def main(argv=None):
    parser = argparse.ArgumentParser(description="Piloto A1 y A2 de calibración robótica.")
    parser.add_argument("--profile", choices=("smoke", "pilot", "full"), default="pilot")
    parser.add_argument("--out", type=Path, default=Path("results/quantum"))
    args = parser.parse_args(argv)
    run(profile=args.profile, out=args.out)


if __name__ == "__main__":
    main()
