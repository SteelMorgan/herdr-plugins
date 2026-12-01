import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


SCRIPT = Path(__file__).parents[1] / "bin" / "guard.py"
SPEC = importlib.util.spec_from_file_location("capacity_guard_reconnect", SCRIPT)
guard = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(guard)


class ReconnectScheduleTests(unittest.TestCase):
    def test_five_attempts_with_growing_delays(self):
        delays = guard.RECONNECT_DELAYS_SECONDS
        self.assertEqual(len(delays), 5)
        self.assertEqual(list(delays), sorted(delays))
        self.assertEqual(len(set(delays)), len(delays))
        self.assertGreater(delays[-1], delays[0])

    def test_total_wait_stays_bounded(self):
        # The guard must stop hammering within a few minutes, not loop forever.
        self.assertLess(sum(guard.RECONNECT_DELAYS_SECONDS), 6 * 60)


class ConnectionStateTests(unittest.TestCase):
    def test_state_roundtrip(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(guard, "state_dir", return_value=Path(directory)):
                guard.write_connection_state(
                    "suspended", attempt=4, reason="manual kick required"
                )
                state = guard.read_connection_state()
        self.assertEqual(state["state"], "suspended")
        self.assertEqual(state["attempt"], 4)
        self.assertIn("manual kick", state["reason"])

    def test_missing_state_is_empty(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(guard, "state_dir", return_value=Path(directory)):
                self.assertEqual(guard.read_connection_state(), {})


class KickTests(unittest.TestCase):
    def test_wait_for_kick_consumes_the_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            with patch.object(guard, "state_dir", return_value=path), patch.object(
                guard.herdr_app, "stop_requested", return_value=False
            ):
                guard.request_kick()
                self.assertTrue(guard.kick_requested())
                self.assertTrue(guard.wait_for_kick(path))
                self.assertFalse(guard.kick_requested())

    def test_wait_for_kick_stops_on_stop_request(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            with patch.object(guard, "state_dir", return_value=path), patch.object(
                guard.herdr_app, "stop_requested", return_value=True
            ):
                self.assertFalse(guard.wait_for_kick(path))


class MachineBreakerTests(unittest.TestCase):
    def setUp(self):
        guard.MACHINE_FAILURES.clear()
        guard.MACHINE_PAUSED.clear()
        guard.SUSPENDED.clear()

    def tearDown(self):
        guard.MACHINE_FAILURES.clear()
        guard.MACHINE_PAUSED.clear()
        guard.SUSPENDED.clear()

    def test_machine_is_detected_from_address_and_on_flag(self):
        self.assertEqual(guard._machine_of(("read", "dev/t3ck")), "dev")
        self.assertEqual(guard._machine_of(("send", "--on", "1c", "t3", "x")), "1c")
        self.assertIsNone(guard._machine_of(("ls", "--json")))
        self.assertIsNone(guard._machine_of(("read", "/tmp/x")))

    def test_five_consecutive_failures_pause_the_machine(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(guard, "state_dir", return_value=Path(directory)):
                for _ in range(guard.HC_FAILURE_LIMIT - 1):
                    guard.record_hc_failure("dev", "dev didn't answer within 3 s")
                self.assertFalse(guard.machine_paused("dev"))
                guard.record_hc_failure("dev", "dev didn't answer within 3 s")
                self.assertTrue(guard.machine_paused("dev"))
                self.assertIn("manual kick", guard.read_connection_state()["reason"])
                guard.resume_paused_machines()
                self.assertFalse(guard.machine_paused("dev"))

    def test_success_resets_the_counter(self):
        guard.record_hc_failure("dev", "boom")
        guard.record_hc_success("dev")
        self.assertEqual(guard.MACHINE_FAILURES.get("dev", 0), 0)

    def test_paused_machine_fails_fast_without_hc(self):
        guard.MACHINE_PAUSED.add("dev")
        with patch.object(guard.herdr_app, "hc") as hc:
            with self.assertRaises(RuntimeError):
                guard.hc_cli("read", "dev/t3ck")
            hc.assert_not_called()


if __name__ == "__main__":
    unittest.main()
