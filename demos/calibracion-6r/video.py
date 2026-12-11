"""Render synchronized H.264 mosaics from the simulation, frame by frame."""

import argparse
import itertools
import json
from pathlib import Path
import shutil
import subprocess
from time import perf_counter

import cv2
from PIL import Image, ImageDraw

from layout import HEIGHT, WIDTH, _font, compose, rectangles
from motion import ROOT, build_demo
from render import DemoRenderer


OUTPUT = ROOT / "runs/calibration-demos-repro"
FORMATS = ("two", "four", "six", "overlay")
CLIPS = {
    "tracking": ("01_trayectoria_4_vistas", "tracking", "four", 3.6),
    "pick": ("02_pick_and_place_6_vistas", "pick", "six", 5.2),
    "overlay": ("03_superposicion_trayectoria", "tracking", "overlay", 4.9),
}


def compose_frame(kind, view, sim, renderer, index, study=False):
    panels = {name: renderer(name, index, w, h) for name, (_, _, w, h) in rectangles(view).items()}
    return compose(kind, view, sim, index, panels, study=study)


def encode(output, frames, fps, ffmpeg):
    stage = output.with_suffix(".partial.mp4")
    command = [ffmpeg, "-nostdin", "-loglevel", "error", "-y", "-f", "rawvideo",
               "-pix_fmt", "rgb24", "-s", f"{WIDTH}x{HEIGHT}", "-r", str(fps),
               "-i", "pipe:0", "-threads", "4", "-c:v", "libx264", "-preset", "fast",
               "-crf", "17", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(stage)]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as proc:
        try:
            for frame in frames:
                proc.stdin.write(frame.tobytes())
            proc.stdin.close()
        except BaseException:
            proc.terminate()
            raise
        if proc.wait() != 0:
            raise RuntimeError(f"FFmpeg no pudo codificar {output.name}")
    stage.replace(output)


def movie(output, job, fps, ffmpeg):
    name, kind, view, poster = CLIPS[job]
    sim = build_demo(kind, fps)
    render = DemoRenderer(sim)

    def frames():
        for index in range(len(sim["t"])):
            yield compose_frame(kind, view, sim, render, index)
        last = compose_frame(kind, view, sim, render, len(sim["t"])-1)
        yield from itertools.repeat(last, fps)

    encode(output / f"{name}.mp4", frames(), fps, ffmpeg)
    if job != "overlay":
        compose_frame(kind, view, sim, render, round(poster * fps)).save(
            output / f"{name}.jpg", quality=93, subsampling=0)
        (output / f"metricas_{kind}.json").write_text(
            json.dumps(sim["metrics"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def view_study(output, fps, ffmpeg):
    sim = build_demo("tracking", fps)
    render = DemoRenderer(sim)
    start, stop = round(2.0 * fps), round(5.15 * fps)
    fps_hold = fps // 3

    def frames():
        for view in FORMATS:
            yield from (compose_frame("tracking", view, sim, render, index, True)
                        for index in range(start, stop))
            last = compose_frame("tracking", view, sim, render, stop-1, True)
            yield from itertools.repeat(last, fps_hold)

    encode(output / "04_comparativa_de_encuadres.mp4", frames(), fps, ffmpeg)

    sheet = Image.new("RGB", (1600, 964), "#0C1520")
    for i, view in enumerate(FORMATS):
        full = compose_frame("tracking", view, sim, render, round(3.6 * fps), True)
        frame = full.resize((772, 434), Image.Resampling.LANCZOS)
        x, y = 18 + (i % 2) * 792, 58 + (i // 2) * 448
        sheet.paste(frame, (x, y))
    ImageDraw.Draw(sheet).text((18, 14), "Comparativa de encuadres · mismo instante",
                               fill="#EDF3F7", font=_font(28, "title"))
    sheet.save(output / "04_comparativa_de_encuadres.jpg", quality=93, subsampling=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("jobs", nargs="*", metavar="CLIP")
    parser.add_argument("--out", type=Path, default=OUTPUT)
    parser.add_argument("--fps", type=int, default=24)
    args = parser.parse_args()
    if set(args.jobs) - {*CLIPS, "study"}:
        parser.error("Clips válidos: tracking, pick, overlay, study")
    if args.fps < 10 or not (ffmpeg := shutil.which("ffmpeg")):
        parser.error("Usa al menos 10 fps y añade ffmpeg al PATH.")
    args.out.mkdir(parents=True, exist_ok=True)
    cv2.setNumThreads(1)
    for job in args.jobs or [*CLIPS, "study"]:
        start = perf_counter()
        if job == "study":
            view_study(args.out, args.fps, ffmpeg)
        else:
            movie(args.out, job, args.fps, ffmpeg)
        print(f"{job}: {perf_counter() - start:.1f} s", flush=True)


if __name__ == "__main__":
    main()
