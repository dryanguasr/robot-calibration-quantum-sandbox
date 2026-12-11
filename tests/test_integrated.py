import tempfile
import unittest
from hashlib import sha256
from pathlib import Path

import numpy as np

from robot_testbed.integrated.protection import prepare_receiver
from robot_testbed.integrated.scenario import altered_offsets, pose_errors, timed_targets, trajectory
from robot_testbed.integrated.timing import delivery_ticks, paced_replay
from robot_testbed.security.native import CryptoBackend


class IntegratedTests(unittest.TestCase):
    def test_reads_exact_held_out_commands_from_observation_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp) / "datasets" / "19"
            directory.mkdir(parents=True)
            q = np.arange(24, dtype="<f8").reshape(4, 6) / 100
            np.savez(directory / "observed.npz", q_cmd=q, q_enc=q,
                     T_measured=np.broadcast_to(np.eye(4), (4, 4, 4)),
                     group=["a", "b", "c", "c"], split=["train", "validation", "test", "test"],
                     seed=[19] * 4, profile=["L2"] * 4, robot_id=["synthetic-19"] * 4)
            path = trajectory(19, Path(tmp))
            self.assertEqual(path["source"], "stored_npz")
            self.assertEqual(path["sha256"], sha256(q[2:].tobytes()).hexdigest())
            np.testing.assert_array_equal(path["q"], q[2:])

    def test_delivery_has_serialization_and_reproducible_jitter(self):
        fixed = delivery_ticks(5, 100, 0, 0, 100, 80, 1)
        np.testing.assert_array_equal(fixed, [-1, 0, 1, 2, 3])
        a = delivery_ticks(30, 100, 3, 2, 2000, 400, 10)
        b = delivery_ticks(30, 100, 3, 2, 2000, 400, 10)
        np.testing.assert_array_equal(a, b)
        self.assertTrue((np.diff(a) >= 0).all())
        self.assertLess(a[-1], 15)

    def test_rotation_and_position_errors(self):
        target = np.eye(4)[None, :, :]
        actual = target.copy()
        actual[0, :2, :2] = [[0, -1], [1, 0]]
        actual[0, 0, 3] = .003
        observed = pose_errors(actual, target)
        self.assertAlmostEqual(observed["orientation_rmse_deg"], 90)
        self.assertAlmostEqual(observed["position_rmse_mm"], 3)

    def test_replay_returns_received_trace_and_management_result(self):
        cfg = dict(ticks=4, control_hz=1000, telemetry_hz=500, jitter_ms=0, latency_ms=0,
                   packet_bytes=100, bandwidth_kbps=10000)
        desired = timed_targets({"q": np.array([[0] * 6, [0] * 6, [.04] * 6])}, 4)
        result, delivered = paced_replay(desired, cfg, lambda: ["done"], 1)
        np.testing.assert_array_equal(delivered, desired[[0, 0, 1, 2]])
        self.assertEqual(result["management"], ["done"])
        self.assertEqual(result["telemetry_packets"], 2)

    def test_signed_update_keeps_calibration_after_each_invalid_candidate(self):
        fitted = [.002] * 6
        changed = altered_offsets(fitted)
        self.assertAlmostEqual(changed[0] - fitted[0], -.025)
        with tempfile.TemporaryDirectory() as tmp:
            store, verify = prepare_receiver(Path(tmp), CryptoBackend(), "Ed25519", 20261,
                                             fitted, "a" * 64, "synthetic-20261")
            events = verify()
            self.assertEqual(sum(e["accepted"] for e in events), 1)
            self.assertEqual(store.current()["offsets_rad"], fitted)
            self.assertEqual(store.current()["version"], 2)
            self.assertEqual([e["version"] for e in store.events()], [1, 1, 1, 1, 2, 2])


if __name__ == "__main__":
    unittest.main()
