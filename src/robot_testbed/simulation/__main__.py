"""Ejecución independiente de las comprobaciones y de la campaña."""

import argparse
import json
from pathlib import Path

from .validation import validate_simulator


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=("smoke", "pilot", "full"), default="smoke")
    parser.add_argument("--out", type=Path, required=True, help="Directorio de este módulo.")
    parser.add_argument("--stage", choices=("validate", "datasets", "all"), default="all")
    parser.add_argument("--robots", type=int, help="Número de realizaciones de full (mínimo 30).")
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    if args.stage in ("validate", "all"):
        validation = validate_simulator()
        (args.out / "validation.json").write_text(
            json.dumps(validation, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        print("Hito 1 verificado.")
    if args.stage in ("datasets", "all"):
        from .campaign import run_campaign

        run_campaign(args.profile, args.out, args.robots)


if __name__ == "__main__":
    main()
