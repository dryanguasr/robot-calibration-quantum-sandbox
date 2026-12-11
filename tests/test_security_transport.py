"""Identidad, negociación y flujo real de mensajes exclusivamente en loopback."""

import json
from pathlib import Path
import tempfile
import unittest

from robot_testbed.security.transport import TlsLibrary, TransportError, _session, loopback_session, run_transport


class TransportTests(unittest.TestCase):
    def test_plain_exact_frames(self):
        with loopback_session("plain") as channel:
            self.assertEqual(channel.info["protocol"], "TCP")
            self.assertEqual(channel.exchange(b""), b"")
            payload = bytes(range(256)) * 64
            self.assertEqual(channel.exchange(payload), payload)

    def test_reject_unknown_group(self):
        with self.assertRaises(ValueError):
            with loopback_session("unknown"):
                pass

    def _backend(self):
        try:
            return TlsLibrary()
        except TransportError as exc:
            self.skipTest(str(exc))

    def test_classical_and_hybrid_negotiations(self):
        lib = self._backend()
        with lib.identity() as cert:
            for group in ("X25519", "X25519MLKEM768"):
                with self.subTest(group=group):
                    try:
                        with lib.contexts(group, cert) as contexts, _session(group, lib, contexts) as channel:
                            payload = b"calibracion\x00" * 2000
                            self.assertEqual(channel.exchange(payload), payload)
                            self.assertEqual(channel.info["protocol"], "TLSv1.3")
                            self.assertEqual(channel.info["group"].lower(), group.lower())
                            self.assertEqual(channel.info["cipher"], "TLS_AES_128_GCM_SHA256")
                            self.assertEqual(channel.info["signature"].upper(), "ED25519")
                            self.assertEqual(channel.info["verified_host"], "localhost")
                            self.assertFalse(channel.info["session_reused"])
                            self.assertGreater(channel.info["handshake_tx_bytes"], 0)
                            self.assertGreater(channel.info["handshake_rx_bytes"], 0)
                    except TransportError as exc:
                        if group == "X25519MLKEM768" and str(exc).startswith("TLS group "):
                            self.skipTest(str(exc))
                        raise

    def test_reject_untrusted_certificate_and_wrong_name(self):
        lib = self._backend()
        for trusted, name in ((True, b"incorrect.invalid"), (False, b"localhost")):
            with self.subTest(trusted=trusted, name=name), lib.identity() as cert:
                with lib.contexts("X25519", cert, trusted=trusted) as contexts:
                    with self.assertRaisesRegex(TransportError, "certificate verify failed"):
                        with _session("X25519", lib, contexts, hostname=name):
                            self.fail("Se aceptó una identidad sin confianza.")

    def test_writes_measured_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            run_transport("smoke", out)
            result = json.loads((out / "transport.json").read_text(encoding="utf8"))
            self.assertEqual(result["summary"]["plain"]["successes"], 1)
            self.assertEqual(result["summary"]["plain"]["messages"]["64"]["rtt_ns"]["n"], 3)
            self.assertTrue((out / "transport_sessions.csv").is_file())
            self.assertTrue((out / "transport_messages.csv").is_file())
