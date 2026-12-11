"""Operaciones end-to-end contra el proveedor real que esté instalado."""

import csv

import pytest

from robot_testbed.security.native import KEMS, SIGNATURES
from robot_testbed.security.primitives import BackendUnavailable, CryptoBackend, run_primitives


@pytest.fixture(scope="module")
def backend():
    try:
        return CryptoBackend()
    except BackendUnavailable as exc:
        pytest.skip(str(exc))


def pair(backend, algorithm):
    try:
        return backend.generate_keypair(algorithm)
    except BackendUnavailable as exc:
        pytest.skip(str(exc))


@pytest.mark.parametrize("algorithm", SIGNATURES)
def test_sign_verify_and_reject(backend, algorithm):
    message = b"joint-offsets-v1\x00\x01"
    private, public = pair(backend, algorithm)
    signature = backend.sign(algorithm, private, message)
    assert backend.verify(algorithm, public, message, signature)
    assert not backend.verify(algorithm, public, message[:-1], signature)
    assert not backend.verify(algorithm, public, message, signature[:-1])
    assert not backend.verify(algorithm, public + b"extra DER", message, signature)
    assert not backend.verify(algorithm, b"invalid key", message, signature)
    assert not backend.verify(algorithm, pair(backend, algorithm)[1], message, signature)


def test_algorithm_bound_to_key(backend):
    private, public = pair(backend, "Ed25519")
    signature = backend.sign("Ed25519", private, b"m")
    assert not backend.verify("ML-DSA-65", public, b"m", signature)
    with pytest.raises(ValueError):
        backend.sign("ML-DSA-65", private, b"m")


def test_x25519_agreement(backend):
    left_private, left_public = pair(backend, "X25519")
    right_private, right_public = pair(backend, "X25519")
    assert left_public != right_public
    with backend.decoded_key("X25519", left_private, private=True) as private:
        with backend.decoded_key("X25519", right_public) as public:
            secret = backend.derive(private, public)
    with backend.decoded_key("X25519", right_private, private=True) as private:
        with backend.decoded_key("X25519", left_public) as public:
            assert secret == backend.derive(private, public)
    assert len(secret) == 32


@pytest.mark.parametrize("algorithm,size", list(zip(KEMS, [768, 1088, 1568])))
def test_kem_roundtrip(backend, algorithm, size):
    private_der, public_der = pair(backend, algorithm)
    with backend.decoded_key(algorithm, public_der) as public:
        ciphertext, secret = backend.encapsulate(public)
    assert len(secret) == 32 and len(ciphertext) == size
    with backend.decoded_key(algorithm, private_der, private=True) as private:
        assert backend.decapsulate(private, ciphertext) == secret
        different = bytes([ciphertext[0] ^ 1]) + ciphertext[1:]
        assert backend.decapsulate(private, different) != secret


def test_smoke_records_real_attempts(tmp_path, backend):
    report = run_primitives("smoke", tmp_path)
    assert report["backend"] == backend.version
    assert report["seeds"] == [20261]
    assert not report["warmup_errors"]
    assert report["batches"] and all(row["failures"] == 0 for row in report["batches"])
    with (tmp_path / "primitive_samples.csv").open(encoding="utf-8", newline="") as raw:
        samples = list(csv.DictReader(raw))
    assert len(samples) == sum(row["n"] for row in report["operations"])
    assert all(int(row["wall_ns"]) > 0 for row in samples)
