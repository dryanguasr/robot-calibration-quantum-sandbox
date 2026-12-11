"""Figura reproducible a partir de los resúmenes publicados del benchmark."""

import json
import math
from pathlib import Path

from matplotlib import rc_context
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator

from .native import SIGNATURES


_TRANSPORT_LABELS = {
    "plain": "TCP plano",
    "X25519": "X25519",
    "X25519MLKEM768": "X25519 + ML-KEM-768",
}
_TEXT = "#1f3447"
_MUTED = "#586b7b"
_GRID = "#dde5eb"
_MEDIAN = "#006e69"
_TAIL = "#ad4a27"


def _read_summary(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


def _percentiles(summary, median_key="median", p95_key="p95", divisor=1):
    median, p95 = summary.get(median_key), summary.get(p95_key)
    if all(isinstance(value, (int, float)) and math.isfinite(value) for value in (median, p95)):
        if 0 <= median <= p95:
            return median / divisor, p95 / divisor
    return None


def _draw_percentiles(ax, rows, title, units, ylim):
    """Dibuja los pares disponibles y mantiene visibles las categorías sin datos."""
    upper = max((values[1] for _, _, values in rows if values is not None), default=0)
    ax.set_axisbelow(True)
    ax.set_xlim(0, upper * 1.08 if upper else 1)
    ax.set_ylim(*ylim)
    ax.set_yticks([y for y, _, _ in rows], labels=[label for _, label, _ in rows])
    ax.xaxis.set_major_locator(MaxNLocator(nbins=5))
    ax.tick_params(axis="both", length=0, pad=8, labelcolor=_MUTED)
    ax.grid(axis="x", color=_GRID, linewidth=0.7)
    ax.set_title(title, loc="left", fontsize=13, fontweight="bold", color=_TEXT, pad=14)
    ax.set_xlabel(units, color=_MUTED)
    for side in ("top", "left", "right"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(_GRID)
    if not any(values is not None for _, _, values in rows):
        ax.set_xticks([])
    for y, _, values in rows:
        if values is None:
            ax.text(0.025, y, "Sin medición", transform=ax.get_yaxis_transform(),
                    color=_MUTED, fontsize=9, va="center")
            continue
        median, p95 = values
        ax.hlines(y, median, p95, color="#8daab0", linewidth=1.8, zorder=2)
        ax.plot(p95, y, "D", color=_TAIL, markersize=6, clip_on=False, zorder=3)
        ax.plot(median, y, "o", color=_MEDIAN, markersize=5, clip_on=False, zorder=4)


def render_results(out: Path) -> Path:
    """Lee primitives.json y transport.json y guarda security_performance.png en out."""
    out = Path(out)
    primitives = _read_summary(out / "primitives.json")
    transport = _read_summary(out / "transport.json").get("summary", {})
    operations = {
        (row["algorithm"], row["operation"]): row for row in primitives.get("operations", [])
    }
    signatures = [
        (top - index, algorithm,
         _percentiles(operations.get((algorithm, operation), {}), "median_us", "p95_us"))
        for operation, top in (("sign", 8), ("verify", 3))
        for index, algorithm in enumerate(SIGNATURES)
    ]
    handshakes = [
        (y, _TRANSPORT_LABELS[group],
         _percentiles(transport.get(group, {}).get("handshake_ns", {}), divisor=1_000_000))
        for y, group in enumerate(("X25519MLKEM768", "X25519"))
    ]
    echoes = [
        (y, _TRANSPORT_LABELS[group],
         _percentiles(transport.get(group, {}).get("messages", {}).get("512", {}).get("rtt_ns", {}),
                      divisor=1_000))
        for y, group in enumerate(("X25519MLKEM768", "X25519", "plain"))
    ]

    with rc_context({"font.family": "DejaVu Sans", "font.size": 10}):
        fig = Figure(figsize=(12.2, 6.6), facecolor="white")
        FigureCanvasAgg(fig)
        layout = fig.add_gridspec(
            2, 2, left=0.13, right=0.955, top=0.79, bottom=0.15, wspace=0.62, hspace=0.82,
        )
        ax_signatures = fig.add_subplot(layout[:, 0])
        _draw_percentiles(ax_signatures, signatures, "Operaciones de firma digital", "µs", (-0.65, 9.65))
        for y, action in ((9, "Firma"), (4, "Verificación")):
            ax_signatures.text(0.025, y, action, transform=ax_signatures.get_yaxis_transform(),
                               va="center", color=_TEXT, fontweight="bold")
        _draw_percentiles(fig.add_subplot(layout[0, 1]), handshakes,
                          "Handshake completo TLS 1.3", "ms", (-0.55, 1.55))
        _draw_percentiles(fig.add_subplot(layout[1, 1]), echoes,
                          "RTT de 512 B en sesión abierta", "µs", (-0.55, 2.55))

        fig.text(0.04, 0.937, "Latencia de firmas y comunicaciones locales",
                 fontsize=20, fontweight="bold", color=_TEXT, va="center")
        fig.legend(
            handles=[
                Line2D([], [], marker="o", linestyle="none", color=_MEDIAN, label="Mediana (p50)"),
                Line2D([], [], marker="D", linestyle="none", color=_TAIL, label="Percentil 95 (p95)"),
            ],
            loc="upper right", bbox_to_anchor=(0.959, 0.963), ncol=2, frameon=False, labelcolor=_TEXT,
        )
        notes = []
        if any(values is not None for _, _, values in handshakes):
            notes.append("Handshake TLS medido tras conectar TCP, con autenticación Ed25519.")
        if any(values is not None for _, _, values in echoes):
            notes.append("El RTT mide ida y vuelta del eco en 127.0.0.1.")
        if notes:
            fig.text(0.04, 0.05, " ".join(notes), color=_MUTED, fontsize=9, va="center")
        out.mkdir(parents=True, exist_ok=True)
        path = out / "security_performance.png"
        fig.savefig(path, dpi=200, bbox_inches=None)
    return path
