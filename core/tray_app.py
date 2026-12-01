import time
from pathlib import Path

from PyQt5.QtCore import QTimer
from PyQt5.QtGui import QIcon
from PyQt5.QtWidgets import QAction, QApplication, QDialog, QMenu, QSystemTrayIcon

from core import config
from core.ping import PingMonitor
from core.settings_dialog import SettingsDialog
from core.vpn import connect_vpn, disconnect_vpn, is_vpn_connected, is_vpn_running
from utils.log_viewer import LogViewer
from utils.notifications import NotificationDispatcher, notify


def _read_log():
    try:
        return config.LOG_FILE.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


class VPNTrayApp(QApplication):
    def __init__(self, argv):
        super().__init__(argv)
        self.setApplicationName("DNEG VPN")
        self.setApplicationDisplayName("DNEG VPN")
        self.setDesktopFileName("dneg-vpn")
        self.setQuitOnLastWindowClosed(False)

        self.tray = QSystemTrayIcon()
        self.notification_dispatcher = NotificationDispatcher(self)
        self.tray.setToolTip("DNEG VPN")
        self.icon_connected = QIcon(config.ICON_CONNECTED)
        self.icon_disconnected = QIcon(config.ICON_DISCONNECTED)
        self.icon_connecting = QIcon(config.ICON_CONNECTING)
        self.tray.setIcon(self.icon_disconnected)

        self.menu = QMenu()
        self.ping_action = QAction("VPN ping: disconnected")
        self.ping_action.setEnabled(False)
        self.menu.addAction(self.ping_action)
        self.ping_monitor = PingMonitor(config.LOG_FILE, self)
        self.ping_monitor.status_changed.connect(self.ping_action.setText)
        self.aboutToQuit.connect(self.ping_monitor.shutdown)
        self.menu.addSeparator()
        self.connect_action = QAction("Connect")
        self.connect_action.triggered.connect(self.on_connect)
        self.menu.addAction(self.connect_action)

        self.disconnect_action = QAction("Disconnect")
        self.disconnect_action.triggered.connect(self.on_disconnect)
        self.menu.addAction(self.disconnect_action)

        self.menu.addSeparator()
        self.profile_menu = self.menu.addMenu("VPN Configurations")
        self.rebuild_profile_menu()
        self.menu.addSeparator()

        self.settings_action = QAction("Settings...")
        self.settings_action.triggered.connect(self.show_settings)
        self.menu.addAction(self.settings_action)

        self.show_log_action = QAction("Show Log")
        self.show_log_action.triggered.connect(self.show_log_window)
        self.menu.addAction(self.show_log_action)

        self.exit_action = QAction("Exit")
        self.exit_action.triggered.connect(self.quit)
        self.menu.addAction(self.exit_action)

        self.tray.setContextMenu(self.menu)
        self.tray.show()
        self.log_window = None
        self.last_vpn_state = None
        self.connection_pending = False
        self.connection_started_at = 0.0
        self.connection_log_before = ""

        self.timer = QTimer()
        self.timer.timeout.connect(self.update_icon)
        self.timer.start(3000)
        self.update_icon()

    def update_icon(self):
        running = is_vpn_running()
        connected = is_vpn_connected()
        self.ping_monitor.set_connected(connected)
        if connected:
            self.tray.setIcon(self.icon_connected)
            self.tray.setToolTip(f"DNEG VPN (Connected): {config.VPN_CONFIG.name}")
        elif self.connection_pending:
            self.tray.setIcon(self.icon_connecting)
            self.tray.setToolTip(f"DNEG VPN (Connecting): {config.VPN_CONFIG.name}")
        else:
            self.tray.setIcon(self.icon_disconnected)
            self.tray.setToolTip(f"DNEG VPN (Disconnected): {config.VPN_CONFIG.name}")

        if self.connection_pending and connected:
            self.connection_pending = False
            notify("✅ VPN", f"Connected to {config.VPN_CONFIG.stem}.")
        elif self.connection_pending:
            log_text = _read_log()
            if log_text.startswith(self.connection_log_before):
                log_text = log_text[len(self.connection_log_before):]
            if "AUTH_FAILED" in log_text:
                self.connection_pending = False
                notify("❌ VPN", "Authentication failed. Check username and password in Settings.")
            elif not running and (
                time.monotonic() - self.connection_started_at > 30
                or "process exiting" in log_text.lower()
            ):
                self.connection_pending = False
                notify("❌ VPN", "Connection failed. Open Show Log for details.")

        if self.last_vpn_state and not connected and not self.connection_pending:
            notify("🔌 VPN", "Disconnected.")
        self.last_vpn_state = connected

    def rebuild_profile_menu(self):
        self.profile_menu.clear()
        profiles = config.discover_vpn_profiles()
        if not profiles:
            action = self.profile_menu.addAction("No VPN configurations found")
            action.setEnabled(False)
            return

        for profile in profiles:
            label = profile.stem.replace("_", " ")
            action = self.profile_menu.addAction(label)
            action.setCheckable(True)
            action.setChecked(profile == config.VPN_CONFIG)
            action.setToolTip(str(profile))
            action.triggered.connect(lambda checked, value=profile: self.select_profile(value))

    def select_profile(self, profile):
        config.save_app_config(
            profile,
            config.APP_CONFIG.get("vpn", "username", fallback=""),
            config.APP_CONFIG.get("vpn", "password", fallback=""),
            config.APP_CONFIG.get("vpn", "totp_secret", fallback=""),
        )
        config.VPN_CONFIG = Path(profile)
        config.APP_CONFIG = config.load_app_config()
        for action in self.profile_menu.actions():
            action.setChecked(action.toolTip() == str(profile))
        self.update_icon()
        if not is_vpn_running():
            self.on_connect()

    def show_settings(self):
        dialog = SettingsDialog()
        if dialog.exec_() == QDialog.Accepted:
            self.rebuild_profile_menu()
            self.update_icon()

    def on_connect(self):
        previous_log = _read_log()
        if connect_vpn():
            self.connection_log_before = previous_log
            self.connection_pending = True
            self.connection_started_at = time.monotonic()
            self.tray.setIcon(self.icon_connecting)
            self.tray.setToolTip(f"DNEG VPN (Connecting): {config.VPN_CONFIG.name}")

    def on_disconnect(self):
        if disconnect_vpn():
            self.connection_pending = False

    def show_log_window(self):
        if self.log_window is None:
            self.log_window = LogViewer(config.LOG_FILE)
        self.log_window.show()
        self.log_window.raise_()
        self.log_window.activateWindow()

    def show_settings_dialog(self):
        dialog = SettingsDialog(self)
        dialog.exec_()