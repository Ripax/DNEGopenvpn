import sys

from PyQt5.QtCore import QObject, Qt, pyqtSignal, pyqtSlot
from PyQt5.QtWidgets import QApplication, QSystemTrayIcon


class NotificationDispatcher(QObject):
    message_requested = pyqtSignal(str, str)

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.message_requested.connect(self.show_message, Qt.QueuedConnection)

    @pyqtSlot(str, str)
    def show_message(self, title, message):
        tray = getattr(self.app, "tray", None)
        if tray is None:
            print(f"{title}: {message}", file=sys.stderr)
            return
        if "❌" in title:
            icon = QSystemTrayIcon.Critical
        elif "⚠" in title:
            icon = QSystemTrayIcon.Warning
        else:
            icon = QSystemTrayIcon.Information
        tray.showMessage(title, message, icon, 5000)


def notify(title, message):
    app = QApplication.instance()
    dispatcher = getattr(app, "notification_dispatcher", None) if app else None
    if dispatcher is not None:
        dispatcher.message_requested.emit(title, message)
    else:
        print(f"{title}: {message}", file=sys.stderr)