import base64
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
import multiprocessing
import sqlite3

import pytest

from robot_testbed.security.artifacts import CalibrationStore, make_calibration, sign_calibration
from robot_testbed.security.native import BackendUnavailable, CryptoBackend


DATASET = hashlib.sha256(b"synthetic-poses-20261").hexdigest()
OFFSETS = [0.003, -0.005, 0.0, 0.15, -0.15, 0.001]
STAMP = "2026-01-01T00:00:00Z"


def payload(version=1, previous=None):
    return make_calibration(
        "robot-20261", OFFSETS, version=version, previous_sha256=previous,
        dataset_id="experiment-20261", dataset_sha256=DATASET, signer_id="metrology",
        validation_rmse_m=0.001, timestamp=STAMP,
    )


def make_store(path, backend, public, algorithm="Ed25519", **kwargs):
    return CalibrationStore(
        path, robot_id="robot-20261", backend=backend,
        trusted_keys={"metrology": (algorithm, public)}, **kwargs,
    )


def setup_case(path, algorithm="Ed25519", **kwargs):
    try:
        backend = CryptoBackend()
        private, public = backend.generate_keypair(algorithm)
    except BackendUnavailable as exc:
        pytest.skip(str(exc))
    store = make_store(path, backend, public, algorithm, **kwargs)

    def sign(document):
        return sign_calibration(document, algorithm=algorithm, private_der=private, backend=backend)

    return store, sign, public


@pytest.mark.parametrize("algorithm", ["Ed25519", "ML-DSA-65"])
def test_signed_chain_restart_duplicate_rollback_and_gaps(tmp_path, algorithm):
    path = tmp_path / "robot.sqlite"
    store, sign, public = setup_case(path, algorithm)
    first = payload()
    envelope = sign(first)
    assert store.current() is None
    raw = json.dumps(envelope, sort_keys=True, indent=2).encode()
    event = store.apply(raw)
    expected_hash = hashlib.sha256(
        json.dumps(first, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("ascii")
    ).hexdigest()
    assert event["accepted"] and event["sha256"] == expected_hash
    assert store.apply(envelope)["reason"] == "stale_version"
    reopened = make_store(path, CryptoBackend(), public, algorithm)
    assert reopened.current() == first
    second = payload(2, event["sha256"])
    second["kinematic_parameters"] = {"tcp_shift_m": [0.001, -0.025, 0.025]}
    second["compensation_parameters"] = {"backlash_rad": [0.001] * 6}
    assert reopened.apply(sign(payload(3, event["sha256"])))["reason"] == "version_gap"
    assert reopened.apply(sign(payload(2, "0" * 64)))["reason"] == "previous_mismatch"
    assert reopened.apply(sign(second))["accepted"]
    assert reopened.apply(envelope)["reason"] == "stale_version"
    assert store.current() == second
    assert [e["version"] for e in store.events()] == [1, 1, 1, 1, 2, 2]
    with pytest.raises(ValueError, match="otro robot"):
        CalibrationStore(path, robot_id="robot-other", trusted_keys={}, backend=CryptoBackend())


@pytest.mark.parametrize(("field", "value", "reason"), [
    ("signer_id", "intern", "unauthorized_signer"),
    ("robot_id", "robot-other", "wrong_robot"),
    ("model_version", "old-model", "wrong_model"),
    ("version", True, "malformed"),
    ("offsets_rad", [0.15001] * 6, "invalid_parameters"),
    ("offsets_rad", [False] * 6, "invalid_parameters"),
    ("offsets_rad", [0.0] * 5, "invalid_parameters"),
    ("kinematic_parameters", {"tcp_shift_m": [0.026] * 3}, "invalid_parameters"),
    ("compensation_parameters", {"backlash_rad": [-0.001] * 6}, "invalid_parameters"),
    ("compensation_parameters", {"extra": 0}, "invalid_parameters"),
    ("units", {"length": "mm", "angle": "rad"}, "malformed"),
    ("dataset_sha256", "broken", "malformed"),
    ("timestamp", "2026-01-01", "malformed"),
    ("validation_metrics", {"position_rmse_m": -0.02}, "malformed"),
])
def test_reject_signed_invalid_fields_and_keep_last(tmp_path, field, value, reason):
    store, sign, _ = setup_case(tmp_path / "robot.sqlite")
    first = payload()
    event = store.apply(sign(first))
    bad = payload(2, event["sha256"])
    bad[field] = value
    refused = store.apply(sign(bad))
    assert not refused["accepted"] and refused["reason"] == reason
    assert refused["sha256"] == event["sha256"] and store.current() == first


def test_authentication_schema_and_provider_failure(tmp_path, monkeypatch):
    store, sign, _ = setup_case(tmp_path / "robot.sqlite")
    signed = sign(payload())
    altered = dict(signed, payload=dict(signed["payload"], offsets_rad=[0.003] * 6))
    assert store.apply(altered)["reason"] == "bad_signature"
    corrupted = bytearray(base64.b64decode(signed["signature"]))
    corrupted[0] ^= 1
    assert store.apply(dict(signed, signature=base64.b64encode(corrupted).decode()))["reason"] == "bad_signature"
    assert store.apply(dict(signed, algorithm="ML-DSA-65"))["reason"] == "unauthorized_algorithm"
    _, other_sign, _ = setup_case(tmp_path / "other.sqlite")
    assert store.apply(other_sign(payload()))["reason"] == "bad_signature"
    duplicate = json.dumps(signed).replace('"schema":', '"schema": "duplicado", "schema":')
    for broken in ({}, b"{", duplicate, dict(signed, signature="@@"), b"x" * 65537):
        assert store.apply(broken)["reason"] == "malformed"

    def unavailable(*args):
        raise RuntimeError("provider unavailable")

    monkeypatch.setattr(store.backend, "verify", unavailable)
    assert store.apply(signed)["reason"] == "verification_error"
    assert store.current() is None


def test_freshness_and_transport_loss(tmp_path):
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    store, sign, _ = setup_case(tmp_path / "robot.sqlite", clock=lambda: now, max_age_s=60)
    event = store.apply(sign(payload()))
    for timestamp in ("2025-12-31T23:58:59Z", "2026-01-01T00:00:01Z"):
        delayed = dict(payload(2, event["sha256"]), timestamp=timestamp)
        assert store.apply(sign(delayed))["reason"] == "expired"
    assert store.delivery_failure()["sha256"] == event["sha256"]
    assert store.events()[-1]["reason"] == "communication_lost"
    assert store.current() == payload()


def _submit_from_process(args):
    path, public, envelope = args
    store = make_store(path, CryptoBackend(), public)
    return store.apply(envelope)["reason"]


def test_two_writers_commit_only_one_successor(tmp_path):
    path = tmp_path / "robot.sqlite"
    store, sign, public = setup_case(path)
    first = store.apply(sign(payload()))
    second = payload(2, first["sha256"])
    alternate = dict(second, offsets_rad=[0.001] * 6)
    candidates = [(path, public, sign(doc)) for doc in (second, alternate)]
    with ProcessPoolExecutor(max_workers=2, mp_context=multiprocessing.get_context("spawn")) as pool:
        reasons = sorted(pool.map(_submit_from_process, candidates))
    assert reasons == ["accepted", "stale_version"]
    assert store.current() in (second, alternate)
    assert len(store.events()) == 3


def test_storage_failure_rolls_back_state_and_event(tmp_path):
    path = tmp_path / "robot.sqlite"
    store, sign, _ = setup_case(path)
    first = store.apply(sign(payload()))
    # Reproduce una escritura de auditoría fallida tras la escritura de parámetros.
    with sqlite3.connect(path) as db:
        db.execute("CREATE TRIGGER fail_audit BEFORE INSERT ON audit "
                   "BEGIN SELECT RAISE(ABORT,'synthetic storage fault'); END")
    with pytest.raises(sqlite3.DatabaseError, match="synthetic storage fault"):
        store.apply(sign(payload(2, first["sha256"])))
    assert store.current() == payload() and store.events() == [first]
