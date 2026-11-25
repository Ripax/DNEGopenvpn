import shlex
import shutil
import subprocess

from core import config
from utils.notifications import notify


def _find_terminal():
    configured = shutil.which(config.TERMINAL)
    if configured:
        return configured

    for terminal in ("kitty", "gnome-terminal", "konsole", "xfce4-terminal", "xterm"):
        resolved = shutil.which(terminal)
        if resolved:
            return resolved
    return None


def is_vpn_running():
    try:
        result = subprocess.run(
            ["pgrep", "-x", "openvpn"],
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return result.returncode == 0
    except (FileNotFoundError, OSError):
        return False


def is_vpn_connected():
    """Return True only after OpenVPN has completed tunnel initialization."""
    if not is_vpn_running():
        return False

    try:
        log_text = config.LOG_FILE.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False

    return "Initialization Sequence Completed" in log_text


def connect_vpn():
    if not config.VPN_CONFIG.is_file():
        notify("❌ VPN", f"Config not found: {config.VPN_CONFIG}")
        return False

    if is_vpn_running():
        notify("✅ VPN", "Already connected.")
        return False

    username = config.APP_CONFIG.get("vpn", "username", fallback="").strip()
    password = config.APP_CONFIG.get("vpn", "password", fallback="")
    if not username or not password:
        notify("❌ VPN", "Set your VPN username and password in Settings.")
        return False

    if not shutil.which("openvpn"):
        notify("❌ VPN", "OpenVPN executable was not found.")
        return False

    auth_file = config.write_auth_file(username, password)
    config.LOG_FILE.write_text("", encoding="utf-8")
    command = [
        "sudo", "openvpn", "--config", str(config.VPN_CONFIG), "--daemon",
        "--log", str(config.LOG_FILE), "--auth-user-pass", str(auth_file),
        "--auth-nocache",
    ]

    terminal = _find_terminal()
    if not terminal:
        notify("❌ VPN", "No supported terminal emulator was found.")
        return False

    try:
        subprocess.Popen([terminal, "--", "bash", "-c", shlex.join(command)])
        return True
    except OSError as error:
        notify("❌ VPN", f"Unable to start OpenVPN: {error}")
        return False


def disconnect_vpn():
    try:
        output = subprocess.check_output(["pgrep", "-x", "openvpn"])
        pids = output.decode().split()
    except (subprocess.CalledProcessError, FileNotFoundError, OSError):
        notify("🔌 VPN", "No VPN process found.")
        return

    terminal = _find_terminal()
    if not terminal:
        notify("❌ VPN", "No supported terminal emulator was found.")
        return

    try:
        subprocess.Popen([terminal, "--", "bash", "-c", shlex.join(["sudo", "kill", "--", *pids])])
    except OSError as error:
        notify("❌ VPN", f"Unable to stop OpenVPN: {error}")