"""Replay en reloj monotónico con validación en un hilo de gestión independiente."""

import math
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np


def delivery_ticks(samples, control_hz, latency_ms, jitter_ms, packet_bytes, bandwidth_kbps, seed):
    """Enlace FIFO virtual, con serialización, latencia y jitter independientes por paquete."""
    if (samples < 1 or not all(math.isfinite(v) for v in
            (control_hz, latency_ms, jitter_ms, packet_bytes, bandwidth_kbps))
            or min(control_hz, packet_bytes, bandwidth_kbps) <= 0
            or min(latency_ms, jitter_ms) < 0):
        raise ValueError("Configuración de enlace inválida.")
    generated = np.arange(samples) / control_hz
    serialization = packet_bytes * 8 / (1000 * bandwidth_kbps)
    generator = np.random.default_rng(seed)
    transport = np.maximum(0, latency_ms + generator.uniform(-jitter_ms, jitter_ms, samples)) / 1000
    delivered = np.zeros(samples)
    free = 0.0
    for index, sent in enumerate(generated):
        free = max(sent, free) + serialization
        delivered[index] = max(delivered[index - 1] if index else 0, free + transport[index])
    return np.searchsorted(delivered, generated, side="right") - 1


def paced_replay(commands, config, verify_batch, seed):
    """Mide un lazo de entrega de comandos; la física se evalúa por separado."""
    ticks = config["ticks"]
    hz = config["control_hz"]
    interval = 1e9 / hz
    # El primer comando se precarga antes de t=0; su edad virtual inicial es cero.
    delivered = delivery_ticks(ticks, hz, config["latency_ms"], config["jitter_ms"],
                               config["packet_bytes"], config["bandwidth_kbps"], seed)
    indices = np.maximum(delivered, 0)
    trace = np.asarray(commands)
    if trace.shape != (ticks, 6):
        raise ValueError("Se requieren seis consignas por tick.")
    ages_ms = (np.arange(ticks) - indices) * 1000 / hz
    wake_lag_ms = []
    missed = 0
    telemetry = 0
    next_telemetry = 0.0
    start_work = threading.Event()

    def worker():
        start_work.wait()
        return verify_batch()

    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(worker)
        origin = time.perf_counter_ns()
        start_work.set()
        for tick in range(ticks):
            release = origin + round(tick * interval)
            remaining = release - time.perf_counter_ns()
            if remaining > 0:
                time.sleep(remaining * 1e-9)
            wake_lag_ms.append((time.perf_counter_ns() - release) * 1e-6)
            last = trace[indices[tick]].copy()
            if tick / hz >= next_telemetry:
                last.astype("<f8", copy=False).tobytes().ljust(config["packet_bytes"], b"\0")
                telemetry += 1
                next_telemetry = telemetry / config["telemetry_hz"]
            missed += time.perf_counter_ns() > release + interval
        loop_end = time.perf_counter_ns()
        updates = future.result()
    return {
        "ticks": ticks,
        "control_hz": hz,
        "telemetry_packets": telemetry,
        "virtual_duration_s": ticks / hz,
        "elapsed_to_last_tick_s": (loop_end - origin) / 1e9,
        "deadlines_missed": int(missed),
        "wake_lag_median_ms": float(np.median(wake_lag_ms)),
        "wake_lag_p95_ms": float(np.percentile(wake_lag_ms, 95)),
        "wake_lag_max_ms": float(max(wake_lag_ms)),
        "virtual_command_age_p95_ms": float(np.percentile(ages_ms, 95)),
        "management": updates,
    }, trace[indices]
