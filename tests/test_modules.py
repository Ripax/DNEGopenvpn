import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


class ModuleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.home = tempfile.TemporaryDirectory()
        cls.home_patch = patch.dict(os.environ, {"HOME": cls.home.name})
        cls.home_patch.start()
        from core import config, settings_dialog, vpn
        from utils import log_viewer
        from PyQt5.QtWidgets import QApplication

        cls.config = config
        cls.log_viewer = log_viewer
        cls.settings_dialog = settings_dialog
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
            dialog.save_settings()

        self.assertEqual(self.config.VPN_CONFIG, profile)
        self.assertEqual(self.config.APP_CONFIG.get("vpn", "username"), "user")
        with patch.object(self.vpn, "is_vpn_running", return_value=False), \
             patch.object(self.vpn.subprocess, "Popen") as launch:
            self.assertTrue(self.vpn.connect_vpn())
        self.assertIn(str(profile), launch.call_args.args[0][-1])
        self.assertEqual(self.config.AUTH_FILE.read_text(), "user\nsecret\n")
        self.assertEqual(self.config.AUTH_FILE.stat().st_mode & 0o777, 0o600)

    def test_log_viewer_loads_and_clears_text(self):
        log_file = Path(self.home.name) / "test.log"
        log_file.write_text("ERROR test\n")
        viewer = self.log_viewer.LogViewer(log_file)
        self.assertIn("ERROR test", viewer.text_edit.toPlainText())
        viewer.clear_log()
        self.assertEqual(viewer.text_edit.toPlainText(), "")

    def test_vpn_is_connected_requires_successful_initialization_log(self):
        self.config.LOG_FILE.write_text("OpenVPN process starting\n", encoding="utf-8")
        with patch.object(self.vpn, "is_vpn_running", return_value=True):
            self.assertFalse(self.vpn.is_vpn_connected())

        with self.config.LOG_FILE.open("a", encoding="utf-8") as log:
            log.write("Initialization Sequence Completed\n")
        with patch.object(self.vpn, "is_vpn_running", return_value=True):
            self.assertTrue(self.vpn.is_vpn_connected())


if __name__ == "__main__":
    unittest.main()