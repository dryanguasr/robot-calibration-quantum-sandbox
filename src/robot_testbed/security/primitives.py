"""Microbenchmark EVP en el proceso local; el muestreo usa reloj monotónico."""

from collections import defaultdict
from contextlib import ExitStack
import csv
import hashlib
import hmac
import json
import math
import os
from pathlib import Path
import platform
import random
import statistics
import sys
import time

from .native import ALGORITHMS, CryptoBackend, BackendUnavailable, SIGNATURES


PROFILE = {
    # Bloques independientes de orden/carga útil, calentamientos y repeticiones.
    "smoke": (1, 2, 8),
    "pilot": (5, 5, 40),
    "full": (30, 8, 80),
}


def _quantile(samples, fraction):
    ordered = sorted(samples)
    position = fraction * (len(ordered) - 1)
    lo = math.floor(position)
    hi = math.ceil(position)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (position - lo)


def _peak_rss():
    if os.name != "nt":
        import resource
        size = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return size if sys.platform == "darwin" else size * 1024
    import ctypes as ct
    from ctypes.wintypes import DWORD, HANDLE

    class ProcessMemory(ct.Structure):
        _fields_ = [("cb", DWORD), ("PageFaultCount", DWORD)] + [
            (name, ct.c_size_t) for name in (
                "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
                "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage",
                "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage",
            )
        ]

    counts = ProcessMemory()
    counts.cb = ct.sizeof(counts)
    get_memory = ct.windll.psapi.GetProcessMemoryInfo
    get_memory.argtypes = [HANDLE, ct.POINTER(ProcessMemory), DWORD]
    if get_memory(HANDLE(-1), ct.byref(counts), counts.cb):
        return counts.PeakWorkingSetSize
    return None


def _trial(backend, algorithm, message):
    durations = {}

    def timed(label, function, *args):
        start = time.perf_counter_ns()
        value = function(*args)
        durations[label] = time.perf_counter_ns() - start
        return value

    with ExitStack() as keys:
        key = timed("keygen", keys.enter_context, backend.generated_key(algorithm))
        private, public = backend.encode_keypair(key)
        public_handle = keys.enter_context(backend.decoded_key(algorithm, public))
        sizes = {"private_pkcs8_der_bytes": len(private), "public_spki_der_bytes": len(public)}
        if algorithm in SIGNATURES:
            signature = timed("sign", backend.sign_key, key, message)
            if not timed("verify", backend.verify_key, public_handle, message, signature):
                raise RuntimeError("valid signature rejected")
            sizes["signature_bytes"] = len(signature)
        elif algorithm == "X25519":
            peer = keys.enter_context(backend.generated_key(algorithm))
            _, peer_public = backend.encode_keypair(peer)
            peer_handle = keys.enter_context(backend.decoded_key(algorithm, peer_public))
            secret = timed("derive", backend.derive, key, peer_handle)
            if not hmac.compare_digest(secret, backend.derive(peer, public_handle)):
                raise RuntimeError("X25519 agreement mismatch")
            sizes["shared_secret_bytes"] = len(secret)
        else:
            ciphertext, secret = timed("encapsulate", backend.encapsulate, public_handle)
            recovered = timed("decapsulate", backend.decapsulate, key, ciphertext)
            if not hmac.compare_digest(secret, recovered):
                raise RuntimeError("ML-KEM agreement mismatch")
            sizes.update(ciphertext_bytes=len(ciphertext), shared_secret_bytes=len(secret))
    return durations, sizes


def _bootstrap_median_ci(values):
    # Remuestreo de medianas por bloque con semilla de análisis.
    generator = random.Random(6172)
    bootstrap = [statistics.median(generator.choices(values, k=len(values))) for _ in range(2000)]
    return [_quantile(bootstrap, 0.025), _quantile(bootstrap, 0.975)]


def _summaries(rows):
    series = defaultdict(lambda: defaultdict(list))
    for row in rows:
        series[(row["algorithm"], row["operation"])][row["seed"]].append(row["wall_ns"] / 1000)
    summaries = []
    medians = {}
    for (algorithm, operation), blocks in sorted(series.items()):
        values = [v for block in blocks.values() for v in block]
        median = statistics.median(values)
        block_values = {seed: statistics.median(v) for seed, v in blocks.items()}
        medians[algorithm, operation] = block_values
        summaries.append(dict(
            algorithm=algorithm, operation=operation, n=len(values),
            mean_us=statistics.mean(values), sd_us=statistics.stdev(values) if len(values) > 1 else 0,
            median_us=median, q1_us=_quantile(values, .25), q3_us=_quantile(values, .75),
            p95_us=_quantile(values, .95), p99_us=_quantile(values, .99),
            median_of_block_medians_ci95_us=(
                _bootstrap_median_ci(list(block_values.values())) if len(block_values) >= 2 else None
            ),
        ))
    paired = []
    for algorithm in SIGNATURES[1:]:
        for operation in ("sign", "verify"):
            reference = medians.get(("Ed25519", operation), {})
            target = medians.get((algorithm, operation), {})
            common = sorted(reference.keys() & target.keys())
            if common:
                delta = [target[seed] - reference[seed] for seed in common]
                paired.append(dict(
                    algorithm=algorithm, baseline="Ed25519", operation=operation,
                    blocks=len(common), median_delta_us=statistics.median(delta),
                    median_ratio=statistics.median(target[s] / reference[s] for s in common),
                    bootstrap_delta_ci95_us=_bootstrap_median_ci(delta) if len(common) >= 2 else None,
                ))
    return summaries, paired


def run_primitives(profile, out: Path):
    """Guarda muestras, tamaños, verificaciones y límites temporales en archivos públicos."""
    blocks, warmups, repetitions = PROFILE[profile]
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    rows, batches = [], []
    sizes, unavailable, warmup_errors = {}, {}, []
    start = time.perf_counter_ns()
    try:
        backend = CryptoBackend()
    except BackendUnavailable as exc:
        backend = None
        unavailable.update({name: str(exc) for name in ALGORITHMS})
    load_ns = time.perf_counter_ns() - start
    for seed in range(20261, 20261 + blocks):
        algorithms = list(ALGORITHMS)
        random.Random(seed).shuffle(algorithms)
        # Solo semilla del mensaje público y del orden. Claves y nonces vía OpenSSL.
        message = hashlib.shake_256(str(seed).encode("ascii")).digest(512)
        for algorithm in algorithms:
            if algorithm in unavailable:
                continue
            for warmup in range(warmups):
                try:
                    _trial(backend, algorithm, message)
                except BackendUnavailable as exc:
                    unavailable[algorithm] = str(exc)
                    break
                except (RuntimeError, ValueError) as exc:
                    warmup_errors.append(dict(algorithm=algorithm, seed=seed, iteration=warmup,
                                              error=str(exc)))
            if algorithm in unavailable:
                continue
            errors = defaultdict(int)
            cpu_start, wall_start = time.process_time_ns(), time.perf_counter_ns()
            for repetition in range(repetitions):
                try:
                    durations, sizes[algorithm] = _trial(backend, algorithm, message)
                except (RuntimeError, ValueError) as exc:
                    errors[str(exc)] += 1
                    continue
                for operation, duration in durations.items():
                    rows.append(dict(seed=seed, repetition=repetition, algorithm=algorithm,
                                     operation=operation, wall_ns=duration))
            batches.append(dict(
                algorithm=algorithm, seed=seed, attempts=repetitions, failures=sum(errors.values()),
                errors=dict(errors), process_cpu_ns=time.process_time_ns() - cpu_start,
                wall_ns=time.perf_counter_ns() - wall_start,
            ))
    elapsed = time.perf_counter_ns() - start
    summaries, paired = _summaries(rows)
    result = dict(
        profile=profile, backend=getattr(backend, "version", None), library=getattr(backend, "library", None),
        python=sys.version.split()[0], os=platform.platform(), processor=platform.processor(),
        message_bytes=512, seeds=list(range(20261, 20261 + blocks)), repeats_per_block=repetitions,
        warmups_per_algorithm_per_block=warmups, load_and_bind_wall_ns=load_ns, elapsed_ns=elapsed,
        peak_process_rss_bytes=_peak_rss(), clock=time.get_clock_info("perf_counter").implementation,
        scope="Python ctypes + EVP, buffers y contextos por operación; importación DER fuera de la ventana.",
        cpu_scope="Proceso por bloque, incluye DER, validación y recogida de muestras.",
        unavailable=unavailable, warmup_errors=warmup_errors, batches=batches, sizes=sizes,
        operations=summaries, paired_signatures=paired,
    )
    with (out / "primitive_samples.csv").open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=["seed", "repetition", "algorithm", "operation", "wall_ns"])
        writer.writeheader()
        writer.writerows(rows)
    (out / "primitives.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return result
