"""Composición de mosaicos para las demos 6R."""

from functools import lru_cache
from math import ceil
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont


WIDTH, HEIGHT = 1600, 900
BACKGROUND = "#0C1520"
PANEL = "#152335"
BORDER = "#31455A"
GRID = "#293C50"
TEXT = "#EDF3F7"
MUTED = "#A8BBCC"
BEFORE = "#F47861"
AFTER = "#4BDDC3"
TARGET = "#FFD27A"
TITLES = {"tracking": "Seguimiento de trayectoria", "pick": "Recogida y colocación"}
CAMERAS = {
    "iso": "Vista isométrica",
    "close": "Detalle de la pinza",
    "wrist": "Cámara en la pinza",
}


def _pair(camera, y, height):
    return {
        f"before_{camera}": (32, y, 760, height),
        f"after_{camera}": (808, y, 760, height),
    }


_RECTANGLES = {
    "two": _pair("iso", 146, 676),
    "four": {**_pair("iso", 146, 350), **_pair("close", 544, 278)},
    "six": {
        **_pair("iso", 146, 196),
        **_pair("close", 390, 196),
        **_pair("wrist", 634, 188),
    },
    "overlay": {"overlay": (32, 146, 1120, 676)},
}


def rectangles(layout):
    """Rectángulos de contenido en orden de lectura, sin la cabecera de cada vista."""
    return _RECTANGLES[layout].copy()


@lru_cache(maxsize=24)
def _font(size, role):
    filenames = {
        "title": ("bahnschrift.ttf", "segoeuib.ttf", "DejaVuSans-Bold.ttf"),
        "label": ("segoeuib.ttf", "DejaVuSans-Bold.ttf"),
        "body": ("segoeui.ttf", "DejaVuSans.ttf"),
        "number": ("consolab.ttf", "DejaVuSansMono-Bold.ttf"),
    }
    for filename in filenames[role]:
        for candidate in (Path(r"C:\Windows\Fonts") / filename, filename):
            try:
                return ImageFont.truetype(str(candidate), size)
            except OSError:
                continue
    return ImageFont.load_default(size=size)


def _write(draw, xy, label, size, color=TEXT, role="body", anchor="ls"):
    draw.text(xy, label, font=_font(size, role), fill=color, anchor=anchor)


def _number(value, decimals=1):
    return f"{value:.{decimals}f}".replace(".", ",")


def _line_marker(draw, xy, color, role):
    x, y = xy
    if role == "target":
        draw.ellipse((x - 5, y - 5, x + 5, y + 5), outline=color, width=2)
    elif role == "before":
        draw.rectangle((x - 4, y - 4, x + 4, y + 4), fill=color)
    else:
        draw.ellipse((x - 4, y - 4, x + 4, y + 4), fill=color)


@lru_cache(maxsize=16)
def _base(kind, layout, seed, after_label, study):
    image = Image.new("RGB", (WIDTH, HEIGHT), BACKGROUND)
    draw = ImageDraw.Draw(image)
    _write(draw, (31, 66), TITLES[kind], 43, role="title")
    if study:
        views = {"two": "2 vistas", "four": "4 vistas", "six": "6 vistas",
                 "overlay": "Superposición"}[layout]
        _write(draw, (1110, 47), views, 24, TARGET, role="label", anchor="rs")
    if layout != "overlay":
        _write(draw, (1110, 74), after_label, 18, AFTER, anchor="rs")
    _write(draw, (1568, 45), "SIMULACIÓN 6R", 17, role="label", anchor="rs")
    _write(draw, (1568, 73), f"Realización L2 · {seed}", 17, MUTED, anchor="rs")
    draw.line((32, 90, 1568, 90), fill=GRID, width=1)

    for name, (x, y, width, height) in rectangles(layout).items():
        draw.rounded_rectangle(
            (x - 1, y - 38, x + width, y + height), radius=5, fill=PANEL, outline=BORDER,
        )
        if name == "overlay":
            _write(draw, (x + 16, y - 13), "Vista isométrica · superposición", 19, role="label")
            continue
        treatment, camera = name.split("_")
        before = treatment == "before"
        color = BEFORE if before else AFTER
        _line_marker(draw, (x + 18, y - 19), color, treatment)
        label = "Antes" if before else "Después"
        _write(draw, (x + 33, y - 13), label, 19, color, role="label")
        _write(draw, (x + 122, y - 13), CAMERAS[camera], 17, MUTED)
        if camera == "iso":
            _write(draw, (x + width - 127, y - 13), "Error TCP", 16, MUTED, anchor="rs")

    if layout == "overlay":
        start = 1168
        draw.rounded_rectangle((start, 108, 1568, 822), radius=5, fill=PANEL, outline=BORDER)
        _write(draw, (1192, 153), "Pose y recorrido del TCP", 22, role="label")
        for order, (label, color, role) in enumerate((
            ("Objetivo", TARGET, "target"),
            ("Sin calibrar", BEFORE, "before"),
            (after_label, AFTER, "after"),
        )):
            item_y = 190 + order * 41
            _line_marker(draw, (1197, item_y - 5), color, role)
            _write(draw, (1220, item_y), label, 19)
        draw.line((1192, 298, 1544, 298), fill=BORDER, width=1)
        _write(draw, (1192, 343), "Error instantáneo", 22, role="label")
        _write(draw, (1192, 386), "Sin calibrar", 17, MUTED)
        _write(draw, (1192, 433), "Después", 17, MUTED)
        draw.line((1192, 467, 1544, 467), fill=BORDER, width=1)
        _write(draw, (1192, 510), "Error durante el recorrido", 20, role="label")
        draw.line((1192, 734, 1544, 734), fill=BORDER, width=1)
        _write(draw, (1192, 765), "RMSE de posición", 17, MUTED)
    draw.line((32, 842, 1568, 842), fill=BORDER, width=2)
    return image


def _position_errors(data):
    target = np.asarray(data["target"])[..., :3, 3]
    return tuple(
        np.linalg.norm(np.asarray(data[key])[..., :3, 3] - target, axis=1) * 1000.0
        for key in ("before", "after")
    )


def _trace(draw, t, errors, index):
    left, right = 1240, 1538
    top, bottom = 558, 688
    highest = max(1.0, float(np.max(errors)))
    tick = 2 if highest < 8 else 5 if highest < 25 else 10
    scale = tick * ceil(highest / tick)
    grid_values = (scale, scale / 2.0, 0.0)
    for value in grid_values:
        y = bottom - value * (bottom - top) / scale
        draw.line((left, y, right, y), fill=GRID, width=1)
        _write(draw, (left - 8, y + 4), _number(value, 1 if value % 1 else 0), 13, MUTED,
               role="number", anchor="rs")
    _write(draw, (left - 8, top - 17), "mm", 13, MUTED, anchor="rs")

    elapsed = t - t[0]
    duration = max(1e-12, float(elapsed[-1]))
    x = left + elapsed * (right - left) / duration
    draw.line((x[index], top - 1, x[index], bottom), fill="#9EB2C5", width=1)
    for values, color in zip(errors, (BEFORE, AFTER)):
        y = bottom - values * (bottom - top) / scale
        path = list(zip(x[:index + 1].tolist(), y[:index + 1].tolist()))
        if len(path) > 1:
            draw.line(path, fill=color, width=3, joint="curve")
        xx, yy = path[-1]
        draw.ellipse((xx - 4, yy - 4, xx + 4, yy + 4), fill=color)
    _write(draw, (left, 715), "0 s", 14, MUTED)
    _write(draw, (right, 715), f"{_number(elapsed[-1])} s", 14, MUTED, anchor="rs")


def compose(kind, layout, data, index, panels, *, study=False):
    """Integra las vistas y los valores instantáneos de una muestra en RGB."""
    rects = rectangles(layout)
    after_label = data.get("treatment_after", "Calibración estática")
    image = _base(kind, layout, data["seed"], after_label, study).copy()
    for name, (x, y, width, height) in rects.items():
        panel = panels[name]
        if panel.size != (width, height):
            raise ValueError(f"{name} debe medir {width}×{height} px")
        image.paste(panel, (x, y))

    draw = ImageDraw.Draw(image)
    time = np.asarray(data["t"], dtype=float)
    errors = _position_errors(data)
    if layout == "overlay":
        for error, y, color in zip(errors, (388, 435), (BEFORE, AFTER)):
            value = f"{_number(error[index])} mm"
            _write(draw, (1544, y), value, 28, color, role="number", anchor="rs")
        _trace(draw, time, errors, index)
        for error, x, color, anchor, key in zip(errors, (1192, 1544), (BEFORE, AFTER), ("ls", "rs"),
                                               ("before", "after")):
            rmse = data.get("metrics", {}).get(key, {}).get("position_rmse_mm", np.sqrt(np.mean(error ** 2)))
            _write(draw, (x, 801), f"{_number(rmse)} mm", 24, color, role="number", anchor=anchor)
    else:
        for name, error, color in zip(("before_iso", "after_iso"), errors, (BEFORE, AFTER)):
            x, y, width, _ = rects[name]
            value = f"{_number(error[index])} mm"
            _write(draw, (x + width - 15, y - 12), value, 20, color, role="number", anchor="rs")

    elapsed, duration = time[index] - time[0], time[-1] - time[0]
    fraction = elapsed / duration if duration > 0 else 1.0
    position = 32 + round(1536 * fraction)
    draw.line((32, 842, position, 842), fill=TARGET, width=2)
    draw.ellipse((position - 4, 838, position + 4, 846), fill=TARGET)
    _write(draw, (32, 879), str(data["phase"][index]), 20, role="label")
    if kind == "pick" and str(data["phase"][index]) in {"Retirada", "Asentamiento"}:
        before = data["metrics"]["before"]["placement_xy_error_mm"]
        after = data["metrics"]["after"]["placement_xy_error_mm"]
        _write(draw, (680, 879), "Error de depósito", 17, MUTED, anchor="rs")
        _write(draw, (702, 879), f"{_number(before, 2)} mm", 19, BEFORE, role="number")
        _write(draw, (840, 879), f"{_number(after, 2)} mm", 19, AFTER, role="number")
    _write(draw, (1568, 879), f"{_number(elapsed)} / {_number(duration)} s", 18, MUTED,
           role="number", anchor="rs")
    return image
