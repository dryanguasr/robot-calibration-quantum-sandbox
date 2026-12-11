"""Actualizaciones del almacén verificado sobre fixtures de calibración locales."""

from copy import deepcopy
from time import perf_counter_ns

from robot_testbed.security.artifacts import CalibrationStore, make_calibration, sign_calibration

from .scenario import altered_offsets


def prepare_receiver(directory, backend, algorithm, seed, offsets, training_hash, robot):
    signer = "metrologia"
    private, public = backend.generate_keypair(algorithm)
    store = CalibrationStore(directory / "active.sqlite", robot_id=robot, backend=backend,
                             trusted_keys={signer: (algorithm, public)})

    def signed(values, version, previous=None, robot_id=robot):
        payload = make_calibration(robot_id, values, version=version, signer_id=signer,
                                   dataset_id=f"L2-{seed}-train", dataset_sha256=training_hash,
                                   fit_algorithm="soft_l1", previous_sha256=previous)
        return sign_calibration(payload, algorithm=algorithm, private_der=private, backend=backend)

    # El servo comienza con una calibración válida ya disponible, idéntica en los dos tratamientos.
    initial = store.apply(signed(offsets, 1))
    if not initial["accepted"]:
        raise RuntimeError(f"Se rechazó la calibración válida inicial: {initial['reason']}")
    renewal = signed(offsets, 2, initial["sha256"])
    changed = deepcopy(renewal)
    changed["payload"]["offsets_rad"] = altered_offsets(offsets).tolist()
    wrong = signed(offsets, 2, initial["sha256"], robot_id=f"otro-{seed}")
    invalid = signed([0.30, *offsets[1:]], 2, initial["sha256"])
    candidates = [
        ("changed", changed, "bad_signature"), ("robot", wrong, "wrong_robot"),
        ("limits", invalid, "invalid_parameters"), ("renewal", renewal, "accepted"),
        ("duplicate", renewal, "stale_version"),
    ]

    def verify_batch():
        events = []
        for case, envelope, expected in candidates:
            start = perf_counter_ns()
            event = store.apply(envelope)
            elapsed = (perf_counter_ns() - start) * 1e-6
            if event["reason"] != expected or bool(event["accepted"]) != (case == "renewal"):
                raise RuntimeError(f"{algorithm}/{case}: {event['reason']} (esperado {expected})")
            events.append({"fixture": case, "accepted": event["accepted"],
                           "reason": event["reason"], "apply_ms": elapsed})
        return events

    return store, verify_batch
