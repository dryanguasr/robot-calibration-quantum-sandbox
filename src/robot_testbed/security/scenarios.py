"""Campaña defensiva emparejada sobre lecturas sintéticas de seis encoders."""

from __future__ import annotations

import base64
import copy
import csv
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import random
import statistics
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from .artifacts import CalibrationStore, make_calibration, sign_calibration
from .primitives import BackendUnavailable, CryptoBackend


SEED_COUNT = {"smoke": 1, "pilot": 5, "full": 30}
SIGNATURES = ("Ed25519", "ML-DSA-65")
TREATMENTS = {
    "S0": ("plain", None),
    "S1": ("X25519", "Ed25519"),
    "S2": ("X25519MLKEM768", "Ed25519"),
    "S3": ("X25519", "ML-DSA-65"),
    "S4": ("X25519MLKEM768", "ML-DSA-65"),
}
NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


def _json_bytes(data):
    return json.dumps(data, sort_keys=True, allow_nan=False, separators=(",", ":")).encode("utf-8")


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False, ensure_ascii=False) + "\n", encoding="utf-8")


def _write_csv(path, rows, fields):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def seeds(profile):
    return range(20261, 20261 + SEED_COUNT[profile])


def calibration_fixture(seed):
    """Estima seis offsets aditivos con 24 pares referencia/encoder en radianes."""
    rng = random.Random(seed)
    offsets = [rng.uniform(-0.025, 0.025) for _ in range(6)]
    readings = []
    for _ in range(24):
        reference = [rng.uniform(-1, 1) for _ in range(6)]
        encoder = [q - bias + rng.gauss(0, 0.0002) for q, bias in zip(reference, offsets)]
        readings.append((reference, encoder))
    estimates = [
        statistics.mean(ref[j] - enc[j] for ref, enc in readings)
        for j in range(6)
    ]
    return make_calibration(
        f"robot-{seed}", estimates, version=1, dataset_id=f"encoder-pairs-{seed}",
        dataset_sha256=sha256(_json_bytes(readings)).hexdigest(), signer_id="metrologia",
        fit_algorithm="mean-angular-difference", timestamp=NOW.isoformat(),
    )


def _elapsed_ms(start_ns):
    return (perf_counter_ns() - start_ns) / 1_000_000


class _OfflineVerifier:
    def verify(self, *args):
        raise RuntimeError("backend de prueba desconectado")


def _check_updates(backend, seed, algorithm, keys, directory):
    private_der, public_der = keys
    payload = calibration_fixture(seed)
    options = dict(
        robot_id=payload["robot_id"], model_version=payload["model_version"],
        trusted_keys={payload["signer_id"]: (algorithm, public_der)},
        clock=lambda: NOW, max_age_s=60,
    )
    state_path = directory / "state.sqlite"
    store = CalibrationStore(state_path, **options, backend=backend)
    rows = []

    def signed(document):
        return sign_calibration(document, algorithm=algorithm, private_der=private_der, backend=backend)

    def record(label, receiver, expected, message=None, sign_ms=None):
        before = receiver.current()
        start = perf_counter_ns()
        event = receiver.delivery_failure() if message is None else receiver.apply(message)
        latency = _elapsed_ms(start)
        after = receiver.current()
        intended = expected == "accepted"
        preserved = after == before
        correct_state = after == message["payload"] if intended else preserved
        rows.append({
            "seed": seed, "algorithm": algorithm, "case": label, "expected_reason": expected,
            "reason": event["reason"], "accepted": event["accepted"], "active_version": event["version"],
            "active_sha256": event["sha256"], "state_preserved": preserved,
            "check_passed": correct_state and event["accepted"] == intended and event["reason"] == expected,
            "sign_ms": sign_ms, "apply_ms": latency,
        })
        return event

    start = perf_counter_ns()
    initial = signed(payload)
    event = record("valid_initial", store, "accepted", initial, _elapsed_ms(start))
    next_payload = dict(payload, version=2, calibration_id="cal-2", previous_sha256=event["sha256"])
    corrected = signed(next_payload)
    altered = copy.deepcopy(corrected)
    altered["payload"]["offsets_rad"][0] += 0.001
    record("changed_after_signing", store, "bad_signature", altered)
    signature = bytearray(base64.b64decode(corrected["signature"]))
    signature[0] ^= 1
    bad_sig = dict(corrected, signature=base64.b64encode(signature).decode("ascii"))
    record("invalid_signature", store, "bad_signature", bad_sig)
    other_private_der, _ = backend.generate_keypair(algorithm)
    foreign = dict(next_payload, signer_id="externo")
    for name, document, reason in [
        ("unauthorized_identity", foreign, "unauthorized_signer"),
        ("wrong_key_for_identity", next_payload, "bad_signature"),
    ]:
        other = sign_calibration(document, algorithm=algorithm, private_der=other_private_der, backend=backend)
        record(name, store, reason, other)
    for name, edits, reason in [
        ("other_robot", {"robot_id": "robot-externo"}, "wrong_robot"),
        ("other_model", {"model_version": "6R-v2"}, "wrong_model"),
        ("inadmissible_offset", {"offsets_rad": [0.16] + payload["offsets_rad"][1:]}, "invalid_parameters"),
        ("out_of_order", {"version": 3}, "version_gap"),
        ("wrong_predecessor", {"previous_sha256": "0" * 64}, "previous_mismatch"),
        ("arrived_late", {"timestamp": "2025-12-31T23:58:00Z"}, "expired"),
    ]:
        record(name, store, reason, signed(dict(next_payload, **edits)))
    record("duplicate", store, "stale_version", initial)
    record("truncated_json", store, "malformed", _json_bytes(corrected)[:-5])
    record("delivery_lost", store, "communication_lost")
    offline = CalibrationStore(state_path, **options, backend=_OfflineVerifier())
    record("verifier_unavailable", offline, "verification_error", corrected)
    start = perf_counter_ns()
    corrected = signed(next_payload)
    record("valid_next", store, "accepted", corrected, _elapsed_ms(start))
    restarted = CalibrationStore(state_path, **options, backend=backend)
    record("rollback_after_restart", restarted, "stale_version", initial)
    audit = restarted.events()
    if [entry["reason"] for entry in audit] != [entry["reason"] for entry in rows]:
        raise RuntimeError("registro de eventos inconsistente")
    return rows


def run_artifacts(profile, out: Path):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    rows, blocked, fixtures = [], [], []
    try:
        backend = CryptoBackend()
    except BackendUnavailable as exc:
        backend = None
        blocked.append({"algorithms": list(SIGNATURES), "reason": str(exc)})
    for seed in seeds(profile):
        payload = calibration_fixture(seed)
        fixtures.append({k: payload[k] for k in ("robot_id", "dataset_id", "dataset_sha256", "offsets_rad")})
        order = list(SIGNATURES)
        random.Random(seed).shuffle(order)
        for algorithm in order:
            if backend is None:
                continue
            try:
                keys = backend.generate_keypair(algorithm)
            except BackendUnavailable as exc:
                blocked.append({"seed": seed, "algorithm": algorithm, "reason": str(exc)})
                continue
            with TemporaryDirectory(prefix="robot-calibration-") as tmp:
                rows.extend(_check_updates(backend, seed, algorithm, keys, Path(tmp)))
    fields = ["seed", "algorithm", "case", "expected_reason", "reason", "accepted", "active_version",
              "active_sha256", "state_preserved", "check_passed", "sign_ms", "apply_ms"]
    _write_csv(out / "artifact_events.csv", rows, fields)
    summary = {
        "profile": profile, "seeds": list(seeds(profile)), "backend": backend.version if backend else None,
        "fixture_reading_pairs": 24, "fixture_noise_rad_sd": 0.0002,
        "max_age_s": 60, "receiver_clock_utc": NOW.isoformat(), "fixtures": fixtures,
        "cases": len(rows), "accepted": sum(r["accepted"] for r in rows),
        "rejected": sum(not r["accepted"] for r in rows),
        "unexpected": sum(not r["check_passed"] for r in rows), "blocked": blocked,
    }
    write_json(out / "artifacts.json", summary)
    return summary


def _channel_update(row, payload, channel, backend, keys, directory):
    algorithm = row["signature_algorithm"]
    if algorithm is None:
        received = channel.exchange(_json_bytes(payload))
        changed = copy.deepcopy(payload)
        changed["offsets_rad"][0] += 0.001
        delivered_change = channel.exchange(_json_bytes(changed))
        if json.loads(received) != payload or json.loads(delivered_change) != changed:
            raise RuntimeError("el eco plano devolvió bytes inesperados")
        row.update(outcome="observed_only", wire_payload_bytes=len(received))
        return
    private_der, public_der = keys
    store = CalibrationStore(directory / "state.sqlite", robot_id=payload["robot_id"],
                             trusted_keys={payload["signer_id"]: (algorithm, public_der)}, backend=backend)
    start = perf_counter_ns()
    envelope = sign_calibration(payload, algorithm=algorithm, private_der=private_der, backend=backend)
    row["sign_ms"] = _elapsed_ms(start)
    wire = _json_bytes(envelope)
    start = perf_counter_ns()
    received = channel.exchange(wire)
    row["echo_ms"] = _elapsed_ms(start)
    start = perf_counter_ns()
    valid = store.apply(received)
    row["apply_ms"] = _elapsed_ms(start)
    candidate = dict(payload, version=2, calibration_id="cal-2", previous_sha256=valid["sha256"])
    modified = sign_calibration(candidate, algorithm=algorithm, private_der=private_der, backend=backend)
    modified["payload"]["offsets_rad"][0] += 0.001
    rejected = store.apply(channel.exchange(_json_bytes(modified)))
    passed = valid["accepted"] and rejected["reason"] == "bad_signature" and store.current() == payload
    row.update(
        outcome="applied" if passed else "failed", wire_payload_bytes=len(wire),
        valid_accepted=valid["accepted"], modified_rejected=rejected["reason"] == "bad_signature",
        state_preserved=store.current() == payload, detail=rejected["reason"],
    )


def run_channel_updates(profile, out: Path, transport):
    from .transport import TransportError, loopback_session

    rows = []
    try:
        backend = CryptoBackend()
        backend_error = None
    except BackendUnavailable as exc:
        backend, backend_error = None, str(exc)
    for seed in seeds(profile):
        order = list(TREATMENTS)
        random.Random(seed).shuffle(order)
        payload = calibration_fixture(seed)
        for name in order:
            group, algorithm = TREATMENTS[name]
            row = dict(seed=seed, treatment=name, group_requested=group, signature_algorithm=algorithm)
            rows.append(row)
            if group not in transport["summary"]:
                errors = [e for e in transport["errors"] if
                          e.get("group", e.get("group_requested")) in (group, "TLS")]
                setup_only = errors and all(e["stage"] == "setup" for e in errors)
                row.update(outcome="blocked" if setup_only else "failed",
                           detail=" | ".join(e["error"] for e in errors))
                continue
            if algorithm and backend is None:
                row.update(outcome="blocked", detail=backend_error)
                continue
            try:
                keys = backend.generate_keypair(algorithm) if algorithm else None
            except BackendUnavailable as exc:
                row.update(outcome="blocked", detail=str(exc))
                continue
            try:
                with TemporaryDirectory(prefix="robot-channel-") as tmp, loopback_session(group) as channel:
                    row.update(group=channel.info["group"], protocol=channel.info["protocol"],
                               tls_signature=channel.info["signature"], cipher=channel.info["cipher"])
                    _channel_update(row, payload, channel, backend, keys, Path(tmp))
            except (TransportError, OSError, EOFError, RuntimeError) as exc:
                row.update(outcome="failed", detail=str(exc))
    fields = ["seed", "treatment", "group_requested", "signature_algorithm", "protocol", "group",
              "tls_signature", "cipher", "outcome", "wire_payload_bytes", "sign_ms", "echo_ms",
              "apply_ms", "valid_accepted", "modified_rejected", "state_preserved", "detail"]
    _write_csv(Path(out) / "channel_updates.csv", rows, fields)
    return {status: sum(row["outcome"] == status for row in rows)
            for status in ("applied", "observed_only", "blocked", "failed")}
