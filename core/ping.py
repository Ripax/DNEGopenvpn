import ipaddress
import re
import shutil

from PyQt5.QtCore import QObject, QProcess, QTimer, pyqtSignal


def tunnel_target(log_file):
    try:
        log_text = log_file.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None

    gateway = None
    interface = None
    for line in log_text.splitlines():
        if "PUSH_REPLY" in line:
            match = re.search(r"(?:^|,)route-gateway\s+([^,\s']+)", line)
            gateway = match.group(1) if match else None
        match = re.search(r"TUN/TAP device ([a-zA-Z0-9_.:-]{1,15}) opened", line)
        if match:
            interface = match.group(1)
    try:
        address = ipaddress.IPv4Address(gateway)
    except (ipaddress.AddressValueError, TypeError):
        return None
    if not interface or address.is_unspecified or address.is_multicast:
        return None
    return interface, str(address)


class PingMonitor(QObject):
    status_changed = pyqtSignal(str)

    def __init__(self, log_file, parent=None):
        super().__init__(parent)
        self.log_file = log_file
        self.connected = False
        self.process = QProcess(self)
        self.process.finished.connect(self._finished)
        self.process.errorOccurred.connect(self._error)
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self.probe)

    def set_connected(self, connected):
        if self.connected == connected:
            return
        self.connected = connected
        if connected:
            self.status_changed.emit("VPN ping: checking...")
            self.timer.start()
            self.probe()
        else:
            self.timer.stop()
            if self.process.state() != QProcess.NotRunning:
                self.process.kill()
            self.status_changed.emit("VPN ping: disconnected")

    def probe(self):
        if not self.connected or self.process.state() != QProcess.NotRunning:
            return
        target = tunnel_target(self.log_file)
        executable = shutil.which("ping")
        if not target or not executable:
            self.status_changed.emit("VPN ping: unavailable")
            return
        interface, gateway = target
        self.process.start(executable, ["-n", "-c", "1", "-W", "2", "-s", "16", "-I", interface, gateway])

    def _finished(self, exit_code, exit_status):
        if not self.connected:
            return
        if exit_status == QProcess.NormalExit and exit_code == 0:
            output = bytes(self.process.readAllStandardOutput()).decode("utf-8", errors="replace")
            match = re.search(r"time([=<])([\d.]+)\s*ms", output)
            latency = ("<" if match and match.group(1) == "<" else "")
            self.status_changed.emit(f"VPN ping: {latency}{match.group(2)} ms" if match else "VPN ping: reachable")
        else:
            self.status_changed.emit("VPN ping: no reply")

    def _error(self, error):
        if self.connected and error == QProcess.FailedToStart:
            self.status_changed.emit("VPN ping: unavailable")

    def shutdown(self):
        self.set_connected(False)
        if self.process.state() != QProcess.NotRunning:
            self.process.waitForFinished(1000)