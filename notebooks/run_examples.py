"""Ejecuta las celdas Python en orden, también en entornos sin servidor Jupyter."""

import argparse
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def run(path):
    notebook = json.loads(path.read_text(encoding="utf8"))
    if notebook["nbformat"] != 4:
        raise ValueError(f"Formato de cuaderno no admitido: {path}")
    cells = [cell for cell in notebook["cells"] if cell["cell_type"] == "code"]
    scope = {"__name__": "__main__"}
    with TemporaryDirectory() as directory:
        figures = []

        def show():
            for number in plt.get_fignums():
                fig = plt.figure(number)
                target = Path(directory) / f"fig-{len(figures)}.png"
                fig.savefig(target)
                figures.append(target)
            plt.close("all")

        with patch.object(plt, "show", show):
            for i, cell in enumerate(cells):
                source = "".join(cell["source"])
                exec(compile(source, f"{path.name}, celda {i+1}", "exec"), scope)
        if not figures or any(file.stat().st_size == 0 for file in figures):
            raise RuntimeError(f"El cuaderno {path.name} no produjo figuras válidas.")
    return len(cells), len(figures)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pattern", nargs="?", default="*.ipynb")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()
    files = sorted(Path(__file__).resolve().parent.glob(args.pattern))
    if not files:
        parser.error("No se encontraron cuadernos")
    for file in files:
        stream = io.StringIO()
        with redirect_stdout(stream):
            cells, figures = run(file)
        print(f"{file.name} · {cells} celdas de código · {figures} figuras")
        if args.verbose:
            print(stream.getvalue().rstrip())


if __name__ == "__main__":
    main()
