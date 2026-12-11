"""Eco TCP en loopback y mediciones con sesión establecida o reconexión completa."""

import csv
import ctypes as ct
import json
import os
import platform
import random
import socket
import statistics
import struct
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
from pathlib import Path

from .transport_openssl import TlsLibrary, TransportError


GROUPS = ("plain", "X25519", "X25519MLKEM768")
MAX_MESSAGE = 16 * 1024 * 1024
_STOP = 0xffffffff
PROFILES = {"smoke": (1, 1, 3), "pilot": (5, 5, 12), "full": (30, 8, 40)}


def _configure(sock):
    sock.setblocking(True)
    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    timeout = 5000 if os.name == "nt" else struct.pack("@ll", 5, 0)
    for opt in (socket.SO_SNDTIMEO, socket.SO_RCVTIMEO):
        sock.setsockopt(socket.SOL_SOCKET, opt, timeout)


def _read_socket(sock, size):
    data = bytearray()
    while len(data) < size:
        chunk = sock.recv(size - len(data))
        if not chunk:
            raise EOFError("Fin de conexión antes del mensaje completo.")
        data.extend(chunk)
    return bytes(data)


def _peak_process_bytes():
    if os.name == "nt":
        # PROCESS_MEMORY_COUNTERS, métrica PeakWorkingSetSize de Win32.
        class ProcessMemoryCounters(ct.Structure):
            _fields_ = [("cb", ct.c_uint32), ("page_faults", ct.c_uint32),
                        ("peak_working_set", ct.c_size_t), ("other", ct.c_size_t * 7)]
        counters = ProcessMemoryCounters()
        counters.cb = ct.sizeof(counters)
        query = ct.windll.kernel32.K32GetProcessMemoryInfo
        query.argtypes = [ct.c_void_p, ct.POINTER(ProcessMemoryCounters), ct.c_uint32]
        if query(ct.c_void_p(-1), ct.byref(counters), counters.cb):
            return counters.peak_working_set
        return None
    import resource
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return rss if sys.platform == "darwin" else rss * 1024


def _io(lib, tls, sock):
    if lib is None:
        return sock.sendall, lambda size: _read_socket(sock, size)
    return lambda data: lib.send(tls, data), lambda size: lib.receive(tls, size)


class EchoChannel:
    def __init__(self, info, send, receive):
        self.info = info
        self._send = send
        self._receive = receive

    def exchange(self, data: bytes) -> bytes:
        if not isinstance(data, bytes) or len(data) > MAX_MESSAGE:
            raise ValueError("Se esperan bytes con longitud máxima de 16 MiB.")
        self._send(struct.pack("!I", len(data)) + data)
        size = int.from_bytes(self._receive(4), "big")
        if size != len(data):
            raise TransportError("El tamaño recibido difiere del enviado.")
        reply = self._receive(size)
        if data != reply:
            raise TransportError("El eco difiere del mensaje enviado.")
        return reply


@contextmanager
def _session(group, lib=None, contexts=None, hostname=b"localhost"):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        listener.settimeout(5)
        def serve():
            sock, _ = listener.accept()
            with sock, ExitStack() as stack:
                _configure(sock)
                tls = None
                if lib:
                    tls = stack.enter_context(lib.connection(contexts[0], sock))
                    lib.check(lib.SSL_accept(tls), "SSL_accept")
                send, receive = _io(lib, tls, sock)
                while True:
                    size = int.from_bytes(receive(4), "big")
                    if size == _STOP:
                        if lib and lib.SSL_shutdown(tls) < 0:
                            raise TransportError("Fallo de cierre TLS del servidor.")
                        return
                    if size > MAX_MESSAGE:
                        raise TransportError("Longitud recibida fuera del rango.")
                    send(struct.pack("!I", size) + receive(size))
        with ThreadPoolExecutor(max_workers=1) as server:
            worker = server.submit(serve)
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock, ExitStack() as stack:
                _configure(sock)
                started = time.perf_counter_ns()
                sock.connect(listener.getsockname())
                connect_ns = time.perf_counter_ns() - started
                tls = None
                if lib:
                    tls = stack.enter_context(lib.connection(contexts[1], sock))
                    lib.check(lib.SSL_set1_host(tls, hostname), "verify hostname")
                    started = time.perf_counter_ns()
                    lib.check(lib.SSL_connect(tls), "SSL_connect")
                    handshake_ns = time.perf_counter_ns() - started
                    info = lib.negotiated(tls, group)
                else:
                    handshake_ns = 0
                    info = dict(group="plain", protocol="TCP", cipher=None, signature=None,
                                verified_host=None, session_reused=False,
                                handshake_rx_bytes=0, handshake_tx_bytes=0)
                info.update(tcp_connect_ns=connect_ns, handshake_ns=handshake_ns)
                send, receive = _io(lib, tls, sock)
                yield EchoChannel(info, send, receive)
                send(struct.pack("!I", _STOP))
                if lib and lib.SSL_shutdown(tls) < 0:
                    raise TransportError("Fallo de cierre TLS del cliente.")
                worker.result(timeout=6)


@contextmanager
def loopback_session(group="X25519"):
    """Abre un eco 127.0.0.1 y devuelve un canal con exchange(bytes) e info."""
    if group not in GROUPS:
        raise ValueError(f"Grupo desconocido {group!r}")
    with ExitStack() as stack:
        lib, contexts = None, None
        if group != "plain":
            lib = TlsLibrary()
            identity = stack.enter_context(lib.identity())
            contexts = stack.enter_context(lib.contexts(group, identity))
        yield stack.enter_context(_session(group, lib, contexts))


def _summary(values):
    values = sorted(values)
    def percentile(p):
        index = (len(values) - 1) * p
        low = int(index)
        return values[low] + (values[min(low + 1, len(values) - 1)] - values[low]) * (index - low)
    return {"n": len(values), "mean": statistics.mean(values),
            "std": statistics.stdev(values) if len(values) > 1 else None,
            "median": statistics.median(values), "iqr": percentile(.75) - percentile(.25),
            "p95": percentile(.95), "p99": percentile(.99)}


def _csv(path, rows, fields):
    with path.open("w", encoding="utf8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def _paired_handshakes(sessions):
    """Compara el híbrido y X25519 en reconexiones con la misma semilla y época."""
    paired = {}
    for row in sessions:
        if row["group_requested"] != "plain":
            paired.setdefault((row["seed"], row["epoch"]), {})[row["group_requested"]] = row
    by_seed = {}
    for (seed, _), groups in paired.items():
        if len(groups) == 2:
            hybrid, classic = groups["X25519MLKEM768"], groups["X25519"]
            by_seed.setdefault(seed, []).append(hybrid["handshake_ns"] - classic["handshake_ns"])
    per_seed = {seed: statistics.median(values) for seed, values in sorted(by_seed.items())}
    if not per_seed:
        return None
    values = list(per_seed.values())
    interval = None
    if len(values) > 1:
        rng = random.Random(20261)
        draws = sorted(statistics.mean(rng.choices(values, k=len(values))) for _ in range(2000))
        interval = [draws[49], draws[1949]]
    return dict(median_paired_difference_ns_by_seed=per_seed, mean_of_seed_medians_ns=statistics.mean(values),
                bootstrap_seed_mean_95pct_ns=interval, bootstrap_draws=2000 if interval else 0,
                bootstrap_seed=20261)


def run_transport(profile, out: Path):
    """Guarda sesiones, mensajes y parámetros sin material secreto."""
    count, renewals, echoes = PROFILES[profile]
    sizes = (64, 512, 4096)
    sessions, messages, errors = [], [], []
    init = time.perf_counter_ns()
    init_cpu = time.process_time_ns()
    with ExitStack() as stack:
        prepared = {"plain": (None, None)}
        version, libraries = None, []
        try:
            lib = TlsLibrary()
            version, libraries = lib.version, lib.libraries
            identity = stack.enter_context(lib.identity())
            for group in GROUPS[1:]:
                try:
                    contexts = stack.enter_context(lib.contexts(group, identity))
                    prepared[group] = (lib, contexts)
                except TransportError as exc:
                    errors.append(dict(stage="setup", group=group, error=str(exc)))
        except (AttributeError, OSError, TransportError) as exc:
            errors.append(dict(stage="setup", group="TLS", error=str(exc)))
        setup_ns = time.perf_counter_ns() - init
        for group, args in list(prepared.items()):
            try:
                with _session(group, *args) as channel:
                    for size in sizes:
                        channel.exchange(bytes(size))
            except (TransportError, OSError, EOFError) as exc:
                errors.append(dict(stage="warmup", group=group, error=str(exc)))
                del prepared[group]
        for seed in range(20261, 20261 + count):
            rng = random.Random(seed)
            payloads = {size: rng.randbytes(size) for size in sizes}
            for epoch in range(renewals):
                order = list(prepared)
                rng.shuffle(order)
                for group in order:
                    index = dict(group_requested=group, seed=seed, epoch=epoch)
                    try:
                        cpu_start = time.process_time_ns()
                        with _session(group, *prepared[group]) as channel:
                            batch = []
                            for size in sizes:
                                channel.exchange(payloads[size])  # calentamiento por tamaño
                                for repeat in range(echoes):
                                    started = time.perf_counter_ns()
                                    channel.exchange(payloads[size])
                                    elapsed = time.perf_counter_ns() - started
                                    batch.append(dict(**index, payload_bytes=size, repeat=repeat, rtt_ns=elapsed))
                            info = channel.info
                        messages.extend(batch)
                        sessions.append(dict(**index, **info, session_process_cpu_ns=time.process_time_ns()-cpu_start))
                    except (TransportError, OSError, EOFError) as exc:
                        errors.append(dict(stage="measurement", **index, error=str(exc)))
    summary = {}
    for group in GROUPS:
        rows = [row for row in sessions if row["group_requested"] == group]
        if not rows:
            continue
        summary[group] = {field: _summary([r[field] for r in rows]) for field in
                          ("handshake_ns", "tcp_connect_ns", "handshake_rx_bytes", "handshake_tx_bytes",
                           "session_process_cpu_ns")}
        failures = sum(e.get("group_requested") == group for e in errors)
        summary[group].update(successes=len(rows), failures=failures,
                              failure_rate=failures / (len(rows) + failures), messages={})
        for size in sizes:
            values = [row["rtt_ns"] for row in messages
                      if row["group_requested"] == group and row["payload_bytes"] == size]
            # RTTs consecutivos dentro de cada sesión y tamaño; nunca entre reconexiones.
            differences = [abs(value - values[i - 1]) for i, value in enumerate(values) if i % echoes]
            summary[group]["messages"][str(size)] = dict(
                rtt_ns=_summary(values), mean_abs_rtt_diff_ns=statistics.mean(differences),
                echo_goodput_Bps=(2 * size * len(values)) / (sum(values) * 1e-9))
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    _csv(out / "transport_sessions.csv", sessions, [
        "group_requested", "seed", "epoch", "protocol", "group", "cipher", "signature",
        "verified_host", "session_reused", "handshake_rx_bytes", "handshake_tx_bytes",
        "tcp_connect_ns", "handshake_ns", "session_process_cpu_ns"])
    _csv(out / "transport_messages.csv", messages, ["group_requested", "seed", "epoch",
                                                     "payload_bytes", "repeat", "rtt_ns"])
    result = dict(profile=profile, openssl=version, libraries=libraries, os=platform.platform(),
                  python=sys.version, hostname="localhost", address="127.0.0.1", setup_ns=setup_ns,
                  seeds=list(range(20261, 20261 + count)), renewals=renewals, echoes_per_size=echoes,
                  payload_bytes=sizes, summary=summary, errors=errors, elapsed_ns=time.perf_counter_ns()-init,
                  process_cpu_ns=time.process_time_ns()-init_cpu, process_peak_rss_bytes=_peak_process_bytes(),
                  hybrid_minus_classic_handshake=_paired_handshakes(sessions))
    (out / "transport.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")
    return result
