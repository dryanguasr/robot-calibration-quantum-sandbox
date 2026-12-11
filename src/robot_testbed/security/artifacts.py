"""Artefactos de calibración 6R y receptor experimental con confianza local.

El almacén representa un robot y un modelo. SQLite confirma la configuración y
su evento de aceptación en la misma transacción antes de devolver el resultado.
La lista de claves públicas autorizadas procede del supervisor local.
"""

from __future__ import annotations

import base64
import binascii
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import re
import sqlite3


MODEL_VERSION = "6R-v1"
SCHEMA = "robot-calibration.v1"
MAX_OFFSET_RAD = 0.15
MAX_TCP_SHIFT_M = 0.025
MAX_BACKLASH_RAD = 0.05
MAX_ENVELOPE_BYTES = 64 * 1024
ALGORITHMS = {"Ed25519", "ML-DSA-44", "ML-DSA-65", "ML-DSA-87"}
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}\Z")
_HASH = re.compile(r"[0-9a-f]{64}\Z")
_UNITS = {"length": "m", "angle": "rad"}
_FIELDS = {
    "schema", "robot_id", "model_version", "calibration_id", "version",
    "offsets_rad", "kinematic_parameters", "compensation_parameters", "units",
    "dataset_id", "dataset_sha256", "fit_algorithm", "validation_metrics",
    "timestamp", "signer_id", "previous_sha256",
}


class _Reject(Exception):
    """Motivo de rechazo público y estable."""


def _utc_now():
    return datetime.now(timezone.utc)


def _valid_id(value):
    return isinstance(value, str) and _ID.fullmatch(value) is not None


def _valid_hash(value):
    return isinstance(value, str) and _HASH.fullmatch(value) is not None


def _canonical(value):
    return json.dumps(
        value, ensure_ascii=True, allow_nan=False, sort_keys=True, separators=(",", ":")
    ).encode("ascii")


def _unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("campo duplicado")
        result[key] = value
    return result


def _invalid_constant(value):
    raise ValueError("constante JSON inválida")


def _decode(envelope):
    if isinstance(envelope, dict):
        data = _canonical(envelope)
    elif isinstance(envelope, str):
        data = envelope.encode("utf-8")
    elif isinstance(envelope, bytes):
        data = envelope
    else:
        raise _Reject("malformed")
    if len(data) > MAX_ENVELOPE_BYTES:
        raise _Reject("malformed")
    result = json.loads(
        data.decode("utf-8"), object_pairs_hook=_unique_keys, parse_constant=_invalid_constant
    )
    if not isinstance(result, dict) or set(result) != {"algorithm", "payload", "signature"}:
        raise _Reject("malformed")
    return result


def _signing_bytes(algorithm, payload):
    return b"robot-testbed.calibration.v1\x00" + algorithm.encode("ascii") + b"\x00" + _canonical(payload)


def make_calibration(
    robot_id, offsets_rad, *, version, dataset_id, dataset_sha256, signer_id,
    previous_sha256=None, model_version=MODEL_VERSION, calibration_id=None,
    fit_algorithm="offset-fit", validation_rmse_m=None, timestamp=None,
    tcp_shift_m=None, backlash_rad=None,
):
    """Construye el documento SI. El receptor siempre comprueba sus parámetros.

    Los campos opcionales de compensación representan correcciones del TCP y
    magnitudes de holgura por eje. Un diccionario vacío indica que no se aplican.
    """
    metrics = {} if validation_rmse_m is None else {"position_rmse_m": validation_rmse_m}
    return {
        "schema": SCHEMA,
        "robot_id": robot_id,
        "model_version": model_version,
        "calibration_id": f"cal-{version}" if calibration_id is None else calibration_id,
        "version": version,
        "offsets_rad": list(offsets_rad),
        "kinematic_parameters": {} if tcp_shift_m is None else {"tcp_shift_m": list(tcp_shift_m)},
        "compensation_parameters": {} if backlash_rad is None else {"backlash_rad": list(backlash_rad)},
        "units": _UNITS.copy(),
        "dataset_id": dataset_id,
        "dataset_sha256": dataset_sha256,
        "fit_algorithm": fit_algorithm,
        "validation_metrics": metrics,
        "timestamp": _utc_now().isoformat() if timestamp is None else timestamp,
        "signer_id": signer_id,
        "previous_sha256": previous_sha256,
    }


def sign_calibration(payload, *, algorithm, private_der, backend):
    """Firma con una clave DER experimental en memoria y devuelve JSON serializable."""
    algorithm = "Ed25519" if algorithm == "ED25519" else algorithm
    if algorithm not in ALGORITHMS:
        raise ValueError("algoritmo de firma no soportado")
    snapshot = json.loads(_canonical(payload))
    signature = backend.sign(algorithm, private_der, _signing_bytes(algorithm, snapshot))
    return {
        "algorithm": algorithm, "payload": snapshot,
        "signature": base64.b64encode(signature).decode("ascii"),
    }


def _bounded_number(value, low, high):
    # Las comparaciones también rechazan NaN e infinitos. bool es un subtipo de int.
    return type(value) in (float, int) and low <= value <= high


def _vector(value, count, low, high):
    return isinstance(value, list) and len(value) == count and all(
        _bounded_number(x, low, high) for x in value
    )


def _optional_vector(mapping, key, count, low, high):
    return mapping == {} or (
        isinstance(mapping, dict) and set(mapping) == {key}
        and _vector(mapping[key], count, low, high)
    )


def _validate(payload, robot_id, model_version):
    if set(payload) != _FIELDS or payload["schema"] != SCHEMA or payload["units"] != _UNITS:
        raise _Reject("malformed")
    for field in ("robot_id", "model_version", "calibration_id", "dataset_id", "fit_algorithm", "signer_id"):
        if not _valid_id(payload[field]):
            raise _Reject("malformed")
    if payload["robot_id"] != robot_id:
        raise _Reject("wrong_robot")
    if payload["model_version"] != model_version:
        raise _Reject("wrong_model")
    if not _valid_hash(payload["dataset_sha256"]):
        raise _Reject("malformed")
    if payload["previous_sha256"] is not None and not _valid_hash(payload["previous_sha256"]):
        raise _Reject("malformed")
    if type(payload["version"]) != int or not 0 < payload["version"] <= 2**63 - 1:
        raise _Reject("malformed")
    if not _vector(payload["offsets_rad"], 6, -MAX_OFFSET_RAD, MAX_OFFSET_RAD):
        raise _Reject("invalid_parameters")
    if not _optional_vector(payload["kinematic_parameters"], "tcp_shift_m", 3, -MAX_TCP_SHIFT_M, MAX_TCP_SHIFT_M):
        raise _Reject("invalid_parameters")
    if not _optional_vector(payload["compensation_parameters"], "backlash_rad", 6, 0, MAX_BACKLASH_RAD):
        raise _Reject("invalid_parameters")
    metrics = payload["validation_metrics"]
    if metrics != {}:
        if not isinstance(metrics, dict) or set(metrics) != {"position_rmse_m"}:
            raise _Reject("malformed")
        # RMSE es una métrica informativa finita; no acredita aptitud operacional.
        value = metrics["position_rmse_m"]
        if type(value) not in (int, float) or value < 0 or not math.isfinite(value):
            raise _Reject("malformed")
    try:
        stamp = datetime.fromisoformat(payload["timestamp"].replace("Z", "+00:00"))
        if stamp.utcoffset() is None:
            raise ValueError
        return stamp.astimezone(timezone.utc)
    except (ValueError, TypeError, AttributeError, OverflowError):
        raise _Reject("malformed") from None


class CalibrationStore:
    """Autoriza y publica una configuración por robot en un archivo SQLite local.

    `max_age_s` habilita la comparación con el reloj civil UTC de recepción.
    La versión y el hash de la calibración previa se comprueban siempre.
    """

    def __init__(
        self, path, *, robot_id, trusted_keys, backend, model_version=MODEL_VERSION,
        max_age_s=None, clock=None,
    ):
        if not _valid_id(robot_id) or not _valid_id(model_version):
            raise ValueError("identificador de robot o modelo inválido")
        if max_age_s is not None and (
            type(max_age_s) not in (int, float) or not math.isfinite(max_age_s) or max_age_s < 0
        ):
            raise ValueError("max_age_s debe ser finito y no negativo")
        self.path = Path(path)
        self.robot_id = robot_id
        self.model_version = model_version
        self.backend = backend
        self.max_age_s = max_age_s
        self.clock = _utc_now if clock is None else clock
        self._trusted = {}
        for signer, (algorithm, public_der) in trusted_keys.items():
            algorithm = "Ed25519" if algorithm == "ED25519" else algorithm
            if not _valid_id(signer) or algorithm not in ALGORITHMS or not isinstance(public_der, bytes) or not public_der:
                raise ValueError("entrada de confianza inválida")
            self._trusted[signer] = algorithm, public_der
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                "CREATE TABLE IF NOT EXISTS active (id INTEGER PRIMARY KEY CHECK(id=1), "
                "robot TEXT NOT NULL, model TEXT NOT NULL, version INTEGER NOT NULL, digest TEXT, payload BLOB)"
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS audit (event_id INTEGER PRIMARY KEY, timestamp TEXT NOT NULL, "
                "accepted INTEGER NOT NULL, reason TEXT NOT NULL, version INTEGER NOT NULL, digest TEXT)"
            )
            db.execute(
                "INSERT OR IGNORE INTO active VALUES (1, ?, ?, 0, NULL, NULL)",
                (robot_id, model_version),
            )
            if db.execute("SELECT robot, model FROM active WHERE id=1").fetchone() != (robot_id, model_version):
                raise ValueError("el archivo de estado pertenece a otro robot o modelo")

    def _connect(self):
        db = sqlite3.connect(self.path, timeout=30)
        db.execute("PRAGMA synchronous=FULL")
        return db

    def current(self):
        """Devuelve una copia independiente de los parámetros activos o None."""
        with closing(self._connect()) as db:
            (payload,) = db.execute("SELECT payload FROM active WHERE id=1").fetchone()
        return None if payload is None else json.loads(payload)

    def events(self):
        with closing(self._connect()) as db:
            rows = db.execute(
                "SELECT event_id,timestamp,accepted,reason,version,digest FROM audit ORDER BY event_id"
            ).fetchall()
        return [
            dict(event_id=i, timestamp=t, accepted=bool(a), reason=r, version=v, sha256=d)
            for i, t, a, r, v, d in rows
        ]

    def _verify(self, envelope):
        parsed = _decode(envelope)
        payload = parsed["payload"]
        if not isinstance(payload, dict) or not _valid_id(payload.get("signer_id")):
            raise _Reject("malformed")
        trusted = self._trusted.get(payload["signer_id"])
        if trusted is None:
            raise _Reject("unauthorized_signer")
        algorithm, public_der = trusted
        if parsed["algorithm"] != algorithm:
            raise _Reject("unauthorized_algorithm")
        signature = base64.b64decode(parsed["signature"], validate=True)
        message = _signing_bytes(algorithm, payload)
        try:
            valid = self.backend.verify(algorithm, public_der, message, signature)
        except Exception:
            # Una avería del proveedor conserva los parámetros anteriores.
            raise _Reject("verification_error") from None
        if not valid:
            raise _Reject("bad_signature")
        stamp = _validate(payload, self.robot_id, self.model_version)
        return payload, stamp

    def apply(self, envelope):
        """Aplica un sobre JSON (dict, str o bytes UTF-8) o conserva el estado."""
        try:
            candidate = self._verify(envelope)
        except _Reject as exc:
            return self._commit(None, str(exc))
        except (ValueError, TypeError, RecursionError, OverflowError, binascii.Error):
            return self._commit(None, "malformed")
        return self._commit(candidate, "accepted")

    def delivery_failure(self):
        """Registra una entrega perdida sin sustituir los parámetros."""
        return self._commit(None, "communication_lost")

    def _commit(self, candidate, reason):
        with closing(self._connect()) as db, db:
            # Lectura y decisión bajo un bloqueo de escritura entre procesos.
            db.execute("BEGIN IMMEDIATE")
            now = self.clock()
            if now.utcoffset() is None:
                raise ValueError("el reloj del receptor debe incluir zona horaria")
            version, digest = db.execute("SELECT version, digest FROM active WHERE id=1").fetchone()
            if candidate is not None:
                payload, stamp = candidate
                requested = payload["version"]
                if self.max_age_s is not None and not 0 <= (now - stamp).total_seconds() <= self.max_age_s:
                    reason = "expired"
                elif requested <= version:
                    reason = "stale_version"
                elif requested != version + 1:
                    reason = "version_gap"
                elif payload["previous_sha256"] != digest:
                    reason = "previous_mismatch"
                else:
                    encoded = _canonical(payload)
                    version = requested
                    digest = hashlib.sha256(encoded).hexdigest()
                    db.execute("UPDATE active SET version=?, digest=?, payload=? WHERE id=1", (version, digest, encoded))
            accepted = reason == "accepted"
            timestamp = now.astimezone(timezone.utc).isoformat()
            cursor = db.execute(
                "INSERT INTO audit(timestamp,accepted,reason,version,digest) VALUES (?,?,?,?,?)",
                (timestamp, int(accepted), reason, version, digest),
            )
            return dict(event_id=cursor.lastrowid, timestamp=timestamp, accepted=accepted,
                        reason=reason, version=version, sha256=digest)
