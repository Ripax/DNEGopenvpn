import sys

from PyQt5.QtWidgets import QApplication, QSystemTrayIcon


def notify(title, message):
    app = QApplication.instance()
    tray = getattr(app, "tray", None) if app else None
    if tray is not None:
        if "❌" in title:
            icon = QSystemTrayIcon.Critical
        elif "⚠" in title:
            icon = QSystemTrayIcon.Warning
        else:
            icon = QSystemTrayIcon.Information
        tray.showMessage(title, message, icon, 5000)
    else:
        print(f"{title}: {message}", file=sys.stderr)