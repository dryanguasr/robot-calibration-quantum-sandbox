# Interfaz de calibración firmada

El coordinador puede usar las mismas seis estimaciones de offset, en radianes y orden articular 1–6, para comparar `Ed25519` y `ML-DSA-65`. Cada tratamiento usa su almacén local y su propio par de claves experimental. La primera versión es 1. La clave privada se genera en memoria y el receptor recibe una copia confiable de la clave pública por un canal de aprovisionamiento independiente.

```python
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from robot_testbed.security.artifacts import (
    CalibrationStore, make_calibration, sign_calibration,
)
from robot_testbed.security.primitives import CryptoBackend

backend = CryptoBackend()
offsets = [0.003, -0.002, 0.001, 0.0, -0.004, 0.002]
# En la integración, pasar los bytes exactos del dataset utilizado.
dataset = b"ejemplo sintetico 20261"
with TemporaryDirectory() as tmp:
    for algorithm in ("Ed25519", "ML-DSA-65"):
        private_der, public_der = backend.generate_keypair(algorithm)
        store = CalibrationStore(
            Path(tmp) / f"{algorithm}.sqlite", robot_id="robot-20261",
            trusted_keys={"metrologia": (algorithm, public_der)}, backend=backend,
        )
        payload = make_calibration(
            "robot-20261", offsets, version=1, dataset_id="L2-20261",
            dataset_sha256=sha256(dataset).hexdigest(), signer_id="metrologia",
        )
        envelope = sign_calibration(
            payload, algorithm=algorithm, private_der=private_der, backend=backend,
        )
        event = store.apply(envelope)
        assert event["accepted"], event["reason"]
        assert store.current()["offsets_rad"] == offsets
        assert not store.apply(envelope)["accepted"]
```

`make_calibration` admite `model_version` (valor inicial `6R-v1`), `fit_algorithm`, `calibration_id`, `validation_rmse_m`, `timestamp` y `previous_sha256`. Para actualizar, incrementar la versión en uno y pasar el digest activo `event["sha256"]` como `previous_sha256`. La política sintética admite seis offsets finitos de magnitud máxima 0,15 rad. La carga se realiza fuera del bucle servo. El receptor decide la activación tras comprobar la firma y la política. `store.current()` da el último conjunto aceptado o `None` antes de la primera aceptación.

Para medir solo la interfaz de firma y verificación de bytes, llamar a `backend.sign(algorithm, private_der, message)` y `backend.verify(algorithm, public_der, message, signature)`. El tiempo de `store.apply` incluye las comprobaciones y la transacción local. El CLI de la campaña admite `python -m robot_testbed.security --profile pilot --out results/security`.

En este equipo, el intérprete `C:\Users\User\AppData\Local\Python\pythoncore-3.14-64\python.exe` dispone de NumPy, SciPy y OpenSSL 3.5.7. El piloto usó sus bibliotecas nativas. La biblioteca alternativa de Git `C:\Program Files\Git\mingw64\bin\libcrypto-3-x64.dll` informa OpenSSL 3.5.6. Esto permite ejecutar la integración robótica y la criptográfica en el mismo proceso de Windows. En Ubuntu 24.04 de WSL la instalación de sistema informa OpenSSL 3.0.13 y ofrece la referencia clásica. Para usar un OpenSSL alternativo en las primitivas y las firmas, `ROBOT_TESTBED_LIBCRYPTO` selecciona la biblioteca cargada por `CryptoBackend`. El canal carga su propio par compatible de bibliotecas `libcrypto` y `libssl`. Sus rutas constan en `transport.json`.

El canal expone un eco TCP experimental sobre `127.0.0.1`. Cada sesión acepta múltiples mensajes. El tratamiento S0 utiliza `"plain"`, S1 y S3 usan `"X25519"` y S2 y S4 usan `"X25519MLKEM768"`. En los cuatro tratamientos TLS el cliente verifica el certificado de servidor para `localhost`. La firma del artefacto protege los parámetros después de terminar TLS.

```python
import json
from robot_testbed.security.transport import loopback_session

def deliver_signed(envelope, store, group="X25519MLKEM768"):
    message = json.dumps(envelope, separators=(",", ":")).encode()
    with loopback_session(group) as channel:
        received = channel.exchange(message)
        negotiated = dict(channel.info)
    return store.apply(received), negotiated
```

En el ejemplo inicial, sustituir `event = store.apply(envelope)` por `event, negotiated = deliver_signed(envelope, store)` para incluir el eco en la entrega de la primera versión. `channel.info` registra la suite, la firma del servidor, el grupo negociado y los bytes del handshake. El ejemplo representa emisor, eco y receptor lógico en un mismo proceso de escritorio.

El receptor acepta también `bytes` o texto JSON del sobre. Para activar el control de antigüedad, pasar `max_age_s` al constructor. `store.delivery_failure()` registra una pérdida, `store.events()` recupera la auditoría. La transacción conserva juntos los parámetros activos y la decisión. El aprovisionamiento de confianza y el archivo SQLite pertenecen al entorno local confiable.

La evidencia del piloto está disponible para el informe integrado y el dashboard. `primitives.json` publica operaciones, latencias en µs y tamaños DER. `transport_sessions.csv` conserva las propiedades negociadas y tiempos en ns. `artifact_events.csv` contiene las decisiones y el estado activo. `channel_updates.csv` registra las activaciones por tratamiento y las etapas en ms. [Informe del piloto](../reports/04_post_quantum_security_pilot.md) · [Manifiesto](../results/security/run.json)
