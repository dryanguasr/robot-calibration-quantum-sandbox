"""Comprobación integrada del hito cinemático, sin generar datasets."""

import numpy as np
from scipy.spatial.transform import Rotation

from .kinematics import fk, geometric_jacobian, inverse_kinematics
from .model import evaluate_commands
from .plant import simulate_commands
from .sensors import measure_poses, sense_encoders


def validate_simulator(seed=20261):
    rng = np.random.default_rng(seed)
    commands = rng.uniform(-0.9, 0.9, (32, 6))
    ideal = simulate_commands(seed, commands, 0, dynamic=True, dt=0.05)
    physical = evaluate_commands(seed, commands, "L0")
    encoder = sense_encoders(seed, ideal["q_motor"], ideal["q_true"], 0)
    measured = measure_poses(seed, physical, 0)
    checks = {
        "ideal_fk_max_abs": float(np.max(np.abs(physical - fk(commands)))),
        "ideal_motor_max_rad": float(np.max(np.abs(ideal["q_motor"] - commands))),
        "ideal_enc_max_rad": float(np.max(np.abs(encoder["q_enc"] - commands))),
        "ideal_metrology_max_abs": float(np.max(np.abs(measured["T_measured"] - physical))),
    }
    q = np.array([0.15, 0.45, -0.8, 0.25, 0.7, -0.3])
    step = 1e-6
    plus, minus = fk(q + step * np.eye(6)), fk(q - step * np.eye(6))
    linear = (plus[:, :3, 3] - minus[:, :3, 3]) / (2 * step)
    angular = Rotation.from_matrix(plus[:, :3, :3] @ minus[:, :3, :3].transpose(0, 2, 1))
    numeric = np.column_stack([linear, angular.as_rotvec() / (2 * step)]).T
    checks["jacobian_max_abs"] = float(np.max(np.abs(numeric - geometric_jacobian(q))))
    solution = inverse_kinematics(fk(q), q + 0.04)
    checks["ik_pose_max_abs"] = float(np.max(np.abs(fk(solution.x) - fk(q))))
    # El mismo destino se alcanza desde signos opuestos y con la misma carga.
    approach = np.array([q - 0.10, q, q + 0.10, q])
    state = simulate_commands(seed, approach, 1, load=0.3, dt=1.0)
    checks["reversal_output_difference_rad"] = float(np.linalg.norm(
        state["q_true"][1] - state["q_true"][3]))
    response = simulate_commands(seed, commands, 4, dynamic=True, dt=0.05)
    checks["severe_response_finite"] = bool(np.isfinite(response["q_true"]).all())
    checks["realization_repeatable"] = bool(np.array_equal(
        evaluate_commands(seed, commands), evaluate_commands(seed, commands)))
    passed = (
        max(checks[k] for k in checks if k.startswith("ideal_")) < 1e-12
        and checks["jacobian_max_abs"] < 2e-7 and solution.success
        and checks["ik_pose_max_abs"] < 2e-6
        and checks["reversal_output_difference_rad"] > 1e-5
        and checks["severe_response_finite"] and checks["realization_repeatable"]
    )
    if not passed:
        raise RuntimeError(f"Validación del hito 1 fallida: {checks}")
    return {"seed": seed, "passed": True, "checks": checks}
