import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import QProcess
from PyQt5.QtTest import QSignalSpy, QTest
from PyQt5.QtWidgets import QApplication

from core.ping import PingMonitor, tunnel_target


class PingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_gateway_uses_latest_pushed_address_and_tunnel(self):
        with tempfile.TemporaryDirectory() as directory:
            log = Path(directory) / "vpn.log"
            log.write_text(
                "PUSH_REPLY,route-gateway 10.1.0.1,ping 4\n"
                "TUN/TAP device tun0 opened\n"
                "PUSH_REPLY,route-gateway 10.2.0.1,ping 4\n"
                "TUN/TAP device tun1 opened\n",
                encoding="utf-8",
            )
            self.assertEqual(tunnel_target(log), ("tun1", "10.2.0.1"))
            with log.open("a", encoding="utf-8") as file_handle:
                file_handle.write("PUSH_REPLY,ping 4\n")
            self.assertIsNone(tunnel_target(log))

    def test_monitor_sends_one_small_interface_bound_probe_every_five_seconds(self):
        monitor = PingMonitor(Path("unused"))
        statuses = QSignalSpy(monitor.status_changed)
        with patch("core.ping.tunnel_target", return_value=("tun0", "10.8.0.1")), \
             patch("core.ping.shutil.which", return_value="/usr/bin/ping"), \
             patch.object(monitor.process, "start") as start:
            monitor.set_connected(True)
            start.assert_called_once_with(
                "/usr/bin/ping", ["-n", "-c", "1", "-W", "2", "-s", "16", "-I", "tun0", "10.8.0.1"]
            )
            self.assertEqual(monitor.timer.interval(), 5000)
            self.assertTrue(monitor.timer.isActive())
            monitor.set_connected(False)
        self.assertFalse(monitor.timer.isActive())
        self.assertEqual(statuses[-1][0], "VPN ping: disconnected")

    def test_missing_gateway_is_unavailable_without_starting_process(self):
        monitor = PingMonitor(Path("unused"))
        statuses = QSignalSpy(monitor.status_changed)
        with patch("core.ping.tunnel_target", return_value=None), \
             patch.object(monitor.process, "start") as start:
            monitor.set_connected(True)
        start.assert_not_called()
        self.assertEqual(statuses[-1][0], "VPN ping: unavailable")
        self.assertEqual(monitor.process.state(), QProcess.NotRunning)
        monitor.shutdown()

    def test_timer_repeats_until_disconnected(self):
        monitor = PingMonitor(Path("unused"))
        monitor.timer.setInterval(20)
        with patch("core.ping.tunnel_target", return_value=("tun0", "10.8.0.1")), \
             patch("core.ping.shutil.which", return_value="/usr/bin/ping"), \
             patch.object(monitor.process, "start") as start:
            monitor.set_connected(True)
            QTest.qWait(100)
            self.assertGreaterEqual(start.call_count, 2)
            monitor.set_connected(False)
            count = start.call_count
            QTest.qWait(60)
            self.assertEqual(start.call_count, count)

    def test_completed_probe_reports_latency_or_no_reply(self):
        monitor = PingMonitor(Path("unused"))
        statuses = QSignalSpy(monitor.status_changed)
        monitor.connected = True
        with patch.object(monitor.process, "readAllStandardOutput", return_value=b"icmp_seq=1 time=44.7 ms\n"):
            monitor._finished(0, QProcess.NormalExit)
        self.assertEqual(statuses[-1][0], "VPN ping: 44.7 ms")
        with patch.object(monitor.process, "readAllStandardOutput", return_value=b"icmp_seq=1 time<1 ms\n"):
            monitor._finished(0, QProcess.NormalExit)
        self.assertEqual(statuses[-1][0], "VPN ping: <1 ms")
        monitor._finished(1, QProcess.NormalExit)
        self.assertEqual(statuses[-1][0], "VPN ping: no reply")
        monitor.set_connected(False)
        monitor._finished(1, QProcess.NormalExit)
        self.assertEqual(statuses[-1][0], "VPN ping: disconnected")