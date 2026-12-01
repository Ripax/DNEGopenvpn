import fcntl
import os
import pty
import select
import shutil
import subprocess
import sys
import tempfile
import termios
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


class ModuleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.home = tempfile.TemporaryDirectory()
        cls.home_patch = patch.dict(os.environ, {"HOME": cls.home.name})
        cls.home_patch.start()
        from core import config, settings_dialog, tray_app, vpn
        from utils import log_viewer
        from PyQt5.QtWidgets import QApplication

        cls.config = config
        cls.log_viewer = log_viewer
        cls.settings_dialog = settings_dialog
        cls.tray_app = tray_app
        cls.vpn = vpn
        cls.app = QApplication.instance() or QApplication([])

    @classmethod
    def tearDownClass(cls):
        cls.home_patch.stop()
        cls.home.cleanup()

    def test_settings_are_shared_with_vpn(self):
        profile = Path(self.home.name) / "test.ovpn"
        profile.touch()
        with patch.object(self.config, "VPN_PROFILE_DIRS", (profile.parent,)), \
             patch.object(self.settings_dialog, "notify"):
            dialog = self.settings_dialog.SettingsDialog()
            dialog.profile_combo.setCurrentIndex(dialog.profile_combo.findData(str(profile)))
            dialog.username_edit.setText("user")
            dialog.password_edit.setText("secret")
            dialog.totp_edit.setText("GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ")
            dialog.save_settings()

        self.assertEqual(self.config.VPN_CONFIG, profile)
        self.assertEqual(self.config.APP_CONFIG.get("vpn", "username"), "user")
        self.assertEqual(self.config.APP_CONFIG.get("vpn", "totp_secret"), "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ")
        with patch.object(self.vpn, "is_vpn_running", return_value=False), \
             patch.object(self.vpn.subprocess, "Popen") as launch, \
             patch.object(self.vpn.threading, "Thread") as thread:
            self.assertTrue(self.vpn.connect_vpn())
            command = launch.call_args.args[0]
            self.assertEqual(command[:2], ["sudo", "-n"])
            self.assertIn(str(profile), command)
            self.assertIn("--management-query-passwords", command)
            self.assertEqual(self.config.APP_CONFIG_FILE.stat().st_mode & 0o777, 0o600)
            secret = thread.call_args.kwargs["args"][-1]
            with patch("pyotp.TOTP.now", lambda totp: totp.at(59)):
                response = self.vpn._auth_commands(">PASSWORD:Need 'Auth' username/password SC:0,OTP", "user", "secret", secret)
            self.assertIn(b'SCRV1:c2VjcmV0:Mjg3MDgy', response)
            server, directory = thread.call_args.kwargs["args"][:2]
            thread.call_args.kwargs["args"][3].close()
            server.close()
            (Path(directory) / "management.sock").unlink()
            Path(directory).rmdir()

    def test_security_code_is_masked_and_restored(self):
        profile = Path(self.home.name) / "security-test.ovpn"
        profile.touch()
        secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
        with patch.object(self.config, "VPN_PROFILE_DIRS", (profile.parent,)), \
             patch.object(self.settings_dialog, "notify"):
            dialog = self.settings_dialog.SettingsDialog()
            dialog.profile_combo.setCurrentIndex(dialog.profile_combo.findData(str(profile)))
            dialog.totp_edit.setText(secret)
            dialog.save_settings()
            reopened = self.settings_dialog.SettingsDialog()
        self.assertEqual(reopened.totp_edit.text(), secret)
        self.assertEqual(reopened.totp_edit.echoMode(), self.settings_dialog.QLineEdit.Password)

    def test_log_viewer_loads_and_clears_text(self):
        log_file = Path(self.home.name) / "test.log"
        log_file.write_text("ERROR test\n")
        viewer = self.log_viewer.LogViewer(log_file)
        self.assertIn("ERROR test", viewer.text_edit.toPlainText())
        viewer.clear_log()
        self.assertEqual(viewer.text_edit.toPlainText(), "")

    def test_log_viewer_refreshes_appended_lines(self):
        from PyQt5.QtTest import QTest

        log_file = Path(self.home.name) / "live-test.log"
        log_file.write_text("Starting\n", encoding="utf-8")
        viewer = self.log_viewer.LogViewer(log_file)
        with log_file.open("a", encoding="utf-8") as log:
            log.write("Initialization Sequence Completed\n")
        QTest.qWait(750)
        self.assertIn("Initialization Sequence Completed", viewer.text_edit.toPlainText())
        viewer.timer.stop()

    def test_vpn_is_connected_requires_successful_initialization_log(self):
        self.config.LOG_FILE.write_text("OpenVPN process starting\n", encoding="utf-8")
        with patch.object(self.vpn, "is_vpn_running", return_value=True):
            self.assertFalse(self.vpn.is_vpn_connected())

        with self.config.LOG_FILE.open("a", encoding="utf-8") as log:
            log.write("Initialization Sequence Completed\n")
        with patch.object(self.vpn, "is_vpn_running", return_value=True):
            self.assertTrue(self.vpn.is_vpn_connected())

    def test_vpn_status_tracks_restart_and_recovery(self):
        self.config.LOG_FILE.write_text(
            "Initialization Sequence Completed\n"
            "SIGUSR1[soft,ping-restart] received, process restarting\n",
            encoding="utf-8",
        )
        with patch.object(self.vpn, "is_vpn_running", return_value=True):
            self.assertFalse(self.vpn.is_vpn_connected())
            with self.config.LOG_FILE.open("a", encoding="utf-8") as log:
                log.write("Initialization Sequence Completed\n")
            self.assertTrue(self.vpn.is_vpn_connected())

    def test_connect_restarts_a_running_disconnected_vpn(self):
        profile = Path(self.home.name) / "retry.ovpn"
        profile.touch()
        self.config.APP_CONFIG.set("vpn", "username", "user")
        self.config.APP_CONFIG.set("vpn", "password", "secret")
        with patch.object(self.config, "VPN_CONFIG", profile), \
             patch.object(self.vpn, "is_vpn_running", return_value=True), \
             patch.object(self.vpn, "is_vpn_connected", return_value=False), \
             patch.object(self.vpn, "_managed_process", Mock(poll=Mock(return_value=None))), \
             patch.object(self.vpn.shutil, "which", return_value="/usr/bin/openvpn"), \
             patch.object(self.vpn.subprocess, "check_output", return_value=b"123\n"), \
             patch.object(self.vpn.subprocess, "run", return_value=SimpleNamespace(returncode=0)) as signal:
            self.assertTrue(self.vpn.connect_vpn())
        self.assertEqual(signal.call_args.args[0], ["sudo", "-n", "kill", "-USR1", "--", "123"])

    def test_connect_warns_when_running_vpn_is_unmanaged(self):
        profile = Path(self.home.name) / "daemon.ovpn"
        profile.touch()
        with patch.object(self.config, "VPN_CONFIG", profile), \
             patch.object(self.vpn, "is_vpn_running", return_value=True), \
             patch.object(self.vpn, "is_vpn_connected", return_value=False), \
             patch.object(self.vpn, "_managed_process", None), \
             patch.object(self.vpn.shutil, "which", return_value="/usr/bin/openvpn"), \
             patch.object(self.vpn, "_signal_vpn") as signal_vpn, \
             patch.object(self.vpn, "notify") as notify:
            self.assertFalse(self.vpn.connect_vpn())
        signal_vpn.assert_not_called()
        self.assertIn("Disconnect", notify.call_args.args[1])

    def test_disconnect_signals_running_process(self):
        with patch.object(self.vpn.subprocess, "check_output", return_value=b"123\n"), \
             patch.object(self.vpn.subprocess, "run", return_value=SimpleNamespace(returncode=0)) as signal:
            self.assertTrue(self.vpn.disconnect_vpn())
        self.assertEqual(signal.call_args.args[0], ["sudo", "-n", "kill", "-TERM", "--", "123"])

    def test_worker_notification_runs_on_gui_thread(self):
        from PyQt5.QtCore import QThread
        from utils.notifications import NotificationDispatcher

        dispatcher = NotificationDispatcher(self.app)
        displayed_threads = []
        tray = Mock()
        tray.showMessage.side_effect = lambda *args: displayed_threads.append(QThread.currentThread())
        server = Mock()
        server.accept.side_effect = OSError("test failure")
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(self.app, "tray", tray, create=True), \
             patch.object(self.app, "notification_dispatcher", dispatcher, create=True):
            worker = threading.Thread(target=self.vpn._manage_vpn,
                                      args=(server, directory, Mock(), tempfile.TemporaryFile(), "user", "password", ""))
            worker.start()
            worker.join(timeout=5)
            self.assertFalse(worker.is_alive())
            tray.showMessage.assert_not_called()
            self.app.processEvents()
            tray.showMessage.assert_called_once()
            self.assertEqual(displayed_threads, [self.app.thread()])

    def test_sudo_authorization_failure_is_reported(self):
        import socket

        server = Mock()
        server.accept.side_effect = socket.timeout()
        process = Mock()
        process.poll.return_value = 1
        errors = tempfile.TemporaryFile()
        errors.write(b"sudo: a password is required\n")
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(self.config, "LOG_FILE", Path(self.home.name) / "sudo-test.log"), \
             patch.object(self.vpn, "notify") as notify:
            self.vpn._manage_vpn(server, directory, process, errors, "user", "password", "")
            self.assertIn("Passwordless sudo authorization", self.config.LOG_FILE.read_text())
        self.assertIn("Passwordless sudo authorization", notify.call_args.args[1])

    def test_static_challenge_generates_fresh_totp(self):
        secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
        with patch.object(self.vpn, "generate_totp", side_effect=["123456", "654321"]):
            first = self.vpn._auth_commands(">PASSWORD:Need 'Auth' username/password SC:0,OTP", "user", "secret", secret)
            second = self.vpn._auth_commands(">PASSWORD:Need 'Auth' username/password SC:2,OTP", "user", "secret", secret)
        self.assertIn(b'password "Auth" "SCRV1:c2VjcmV0:MTIzNDU2"', first)
        self.assertIn(b'password "Auth" "secret654321"', second)

    def test_static_challenge_requires_secret_without_prompting(self):
        with self.assertRaisesRegex(ValueError, "TOTP secret"):
            self.vpn._auth_commands(">PASSWORD:Need 'Auth' username/password SC:0,OTP", "user", "secret", "")

    def test_management_credentials_are_escaped(self):
        commands = self.vpn._auth_commands("request", 'user"name', r"pass\word", "")
        self.assertIn(b'username "Auth" "user\\"name"', commands)
        self.assertIn(b'password "Auth" "pass\\\\word"', commands)

    def test_retry_ignores_authentication_failures_from_previous_attempt(self):
        self.config.LOG_FILE.write_text("AUTH_FAILED\n", encoding="utf-8")
        app = SimpleNamespace(
            tray=Mock(), icon_connecting=Mock(), icon_disconnected=Mock(),
            icon_connected=Mock(), ping_monitor=Mock(), connection_pending=False, last_vpn_state=False,
        )
        with patch.object(self.tray_app, "connect_vpn", return_value=True), \
             patch.object(self.tray_app, "is_vpn_running", return_value=True), \
             patch.object(self.tray_app, "is_vpn_connected", return_value=False), \
             patch.object(self.tray_app, "notify") as notify:
            self.tray_app.VPNTrayApp.on_connect(app)
            self.tray_app.VPNTrayApp.update_icon(app)
            self.assertTrue(app.connection_pending)
            notify.assert_not_called()
            with self.config.LOG_FILE.open("a", encoding="utf-8") as log:
                log.write("AUTH_FAILED\n")
            self.tray_app.VPNTrayApp.update_icon(app)
            self.assertFalse(app.connection_pending)
            notify.assert_called_once()

    def test_disconnect_clears_pending_connection(self):
        app = SimpleNamespace(connection_pending=True)
        with patch.object(self.tray_app, "disconnect_vpn", return_value=True):
            self.tray_app.VPNTrayApp.on_disconnect(app)
        self.assertFalse(app.connection_pending)

    def test_running_connection_can_wait_for_challenge(self):
        self.config.LOG_FILE.write_text("", encoding="utf-8")
        app = SimpleNamespace(
            tray=Mock(), icon_connecting=Mock(), icon_disconnected=Mock(),
            icon_connected=Mock(), ping_monitor=Mock(), connection_pending=True, last_vpn_state=False,
            connection_started_at=0, connection_log_before="",
        )
        with patch.object(self.tray_app, "is_vpn_running", return_value=True), \
             patch.object(self.tray_app, "is_vpn_connected", return_value=False), \
             patch.object(self.tray_app.time, "monotonic", return_value=60), \
             patch.object(self.tray_app, "notify") as notify:
            self.tray_app.VPNTrayApp.update_icon(app)
        self.assertTrue(app.connection_pending)
        notify.assert_not_called()

    @unittest.skipUnless(shutil.which("openvpn"), "OpenVPN is not installed")
    def test_openvpn_displays_static_challenge_in_terminal(self):
        auth_file = Path(self.home.name) / "challenge-auth.txt"
        log_file = Path(self.home.name) / "challenge-test.log"
        auth_file.write_text("dummy-user\ndummy-password\n", encoding="utf-8")
        auth_file.chmod(0o600)
        master, slave = pty.openpty()
        process = subprocess.Popen(
            [shutil.which("openvpn"), "--client", "--dev", "null", "--nobind",
             "--remote", "127.0.0.1", "--auth-user-pass", str(auth_file),
             "--peer-fingerprint", ":".join(["00"] * 32),
             "--static-challenge", "Enter test code", "0", "--log", str(log_file)],
            stdin=slave, stdout=slave, stderr=slave, start_new_session=True,
            preexec_fn=lambda: fcntl.ioctl(0, termios.TIOCSCTTY, 0),
        )
        os.close(slave)
        try:
            output = b""
            deadline = time.monotonic() + 5
            while b"Enter test code" not in output and time.monotonic() < deadline:
                ready, _, _ = select.select([master], [], [], max(0, deadline - time.monotonic()))
                if not ready:
                    break
                try:
                    output += os.read(master, 4096)
                except OSError:
                    break
            self.assertIn(b"Enter test code", output, log_file.read_text() if log_file.exists() else "")
        finally:
            process.kill()
            process.wait(timeout=5)
            os.close(master)


if __name__ == "__main__":
    unittest.main()