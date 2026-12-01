from pathlib import Path

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel, QLineEdit

from core import config
from core.totp import generate_totp
from utils.notifications import notify


class SettingsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("DNEG VPN Settings")
        self.setWindowFlags(Qt.Tool | Qt.WindowStaysOnTopHint)

        layout = QFormLayout(self)
        self.profile_combo = QComboBox()
        profiles = config.discover_vpn_profiles()
        for profile in profiles:
            self.profile_combo.addItem(profile.name, str(profile))
        selected_index = self.profile_combo.findData(str(config.VPN_CONFIG))
        self.profile_combo.setCurrentIndex(selected_index)
        if not profiles:
            self.profile_combo.addItem("No VPN profiles found", "")

        self.username_edit = QLineEdit(config.APP_CONFIG.get("vpn", "username", fallback=""))
        self.password_edit = QLineEdit(config.APP_CONFIG.get("vpn", "password", fallback=""))
        self.password_edit.setEchoMode(QLineEdit.Password)
        self.totp_edit = QLineEdit(config.APP_CONFIG.get("vpn", "totp_secret", fallback=""))
        self.totp_edit.setEchoMode(QLineEdit.Password)
        self.totp_edit.setPlaceholderText("Base32 authenticator setup key")

        layout.addRow("Default profile:", self.profile_combo)
        layout.addRow("Username:", self.username_edit)
        layout.addRow("Password:", self.password_edit)
        layout.addRow("Security code (TOTP):", self.totp_edit)
        layout.addRow(QLabel(f"Config file: {config.APP_CONFIG_FILE}"))

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.save_settings)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def save_settings(self):
        profile = self.profile_combo.currentData()
        if not profile:
            notify("❌ VPN", "No VPN profile is available.")
            return
        secret = self.totp_edit.text().strip()
        if secret:
            try:
                generate_totp(secret)
            except ValueError:
                notify("❌ VPN", "Invalid TOTP secret. Enter the Base32 setup key.")
                return
        config.save_app_config(profile, self.username_edit.text(), self.password_edit.text(), secret)
        config.APP_CONFIG = config.load_app_config()
        config.VPN_CONFIG = Path(profile)
        notify("✅ VPN", "Settings saved.")
        self.accept()