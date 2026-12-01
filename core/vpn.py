import base64
import re
import shutil
import socket
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from core import config
from core.totp import generate_totp
from utils.notifications import notify

_managed_process = None


def _management_quote(value):
    if "\n" in value or "\r" in value or "\x00" in value:
        raise ValueError("Credentials cannot contain line breaks or null bytes")
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _auth_commands(request, username, password, secret):
    challenge = re.search(r"\bSC:(\d+),", request)
    if challenge:
        if not secret:
            raise ValueError("Set the TOTP secret in Settings.")
        code = generate_totp(secret)
        if int(challenge.group(1)) & 2:
            password += code
        else:
            encoded_password = base64.b64encode(password.encode()).decode()
            encoded_code = base64.b64encode(code.encode()).decode()
            password = f"SCRV1:{encoded_password}:{encoded_code}"
    return (f'username "Auth" {_management_quote(username)}\n'
            f'password "Auth" {_management_quote(password)}\n').encode()


def _manage_vpn(server, directory, process, startup_errors, username, password, secret):
    try:
        server.settimeout(0.25)
        deadline = time.monotonic() + 15
        while True:
            try:
                connection, _ = server.accept()
                break
            except socket.timeout:
                if process.poll() is not None:
                    startup_errors.seek(0)
                    if startup_errors.read(4096).lstrip().startswith(b"sudo:"):
                        raise ValueError("Passwordless sudo authorization for OpenVPN is required.")
                    raise ValueError("OpenVPN could not start. Check sudo authorization and the VPN log.")
                if time.monotonic() >= deadline:
                    raise ValueError("OpenVPN management connection timed out.")
        with connection, connection.makefile("r", encoding="utf-8", errors="replace") as messages:
            for message in messages:
                if message.startswith(">PASSWORD:Need 'Auth' username/password"):
                    connection.sendall(_auth_commands(message, username, password, secret))
                elif message.startswith(">PASSWORD:Need "):
                    raise ValueError("The VPN requested an unsupported credential.")
    except (OSError, ValueError) as error:
        with config.LOG_FILE.open("a", encoding="utf-8") as log:
            log.write(f"ERROR: Unable to authenticate OpenVPN: {error}\n")
        notify("❌ VPN", f"Unable to authenticate OpenVPN: {error}")
    finally:
        startup_errors.close()
        server.close()
        (Path(directory) / "management.sock").unlink(missing_ok=True)
        Path(directory).rmdir()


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

    connected = False
    for line in log_text.splitlines():
        if "Initialization Sequence Completed" in line:
            connected = True
        elif "received" in line and any(
            signal in line for signal in ("SIGUSR1", "SIGHUP", "SIGTERM", "SIGINT")
        ):
            connected = False
        elif "AUTH_FAILED" in line:
            connected = False
    return connected


def connect_vpn():
    global _managed_process
    if not config.VPN_CONFIG.is_file():
        notify("❌ VPN", f"Config not found: {config.VPN_CONFIG}")
        return False

    running = is_vpn_running()
    if running and is_vpn_connected():
        notify("✅ VPN", "Already connected.")
        return False
    username = config.APP_CONFIG.get("vpn", "username", fallback="").strip()
    password = config.APP_CONFIG.get("vpn", "password", fallback="")
    secret = config.APP_CONFIG.get("vpn", "totp_secret", fallback="").strip()
    if not username or not password:
        notify("❌ VPN", "Set your VPN username and password in Settings.")
        return False

    if not shutil.which("openvpn"):
        notify("❌ VPN", "OpenVPN executable was not found.")
        return False

    try:
        _management_quote(username)
        _management_quote(password)
        if secret:
            generate_totp(secret)
    except ValueError as error:
        notify("❌ VPN", str(error))
        return False
    if running:
        if _managed_process is None or _managed_process.poll() is not None:
            notify("❌ VPN", "Disconnect the existing OpenVPN process before connecting.")
            return False
        return _signal_vpn("USR1")

    config.LOG_FILE.write_text("Starting OpenVPN...\n", encoding="utf-8")
    directory = tempfile.mkdtemp(prefix="vpn-", dir=config.CONFIG_DIR)
    socket_path = Path(directory) / "management.sock"
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    startup_errors = tempfile.TemporaryFile()
    try:
        server.bind(str(socket_path))
        server.listen(1)
        process = subprocess.Popen(
            ["sudo", "-n", shutil.which("openvpn"), "--config", str(config.VPN_CONFIG),
             "--log", str(config.LOG_FILE), "--auth-user-pass", "--auth-nocache",
             "--management", str(socket_path), "unix", "--management-client",
             "--management-query-passwords"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=startup_errors,
        )
        _managed_process = process
        threading.Thread(target=_manage_vpn, args=(server, directory, process, startup_errors, username, password, secret),
                         daemon=True).start()
        return True
    except OSError as error:
        startup_errors.close()
        server.close()
        socket_path.unlink(missing_ok=True)
        Path(directory).rmdir()
        with config.LOG_FILE.open("a", encoding="utf-8") as log:
            log.write(f"ERROR: Unable to start OpenVPN: {error}\n")
        notify("❌ VPN", f"Unable to start OpenVPN: {error}")
        return False


def _signal_vpn(signal):
    try:
        output = subprocess.check_output(["pgrep", "-x", "openvpn"])
        pids = output.decode().split()
    except (subprocess.CalledProcessError, FileNotFoundError, OSError):
        notify("🔌 VPN", "No VPN process found.")
        return False

    if not pids:
        notify("🔌 VPN", "No VPN process found.")
        return False

    try:
        result = subprocess.run(["sudo", "-n", "kill", f"-{signal}", "--", *pids],
                                stdin=subprocess.DEVNULL, capture_output=True, text=True, check=False)
        if result.returncode:
            notify("❌ VPN", "Unable to signal OpenVPN without sudo authorization.")
            return False
        return True
    except OSError as error:
        notify("❌ VPN", f"Unable to signal OpenVPN: {error}")
        return False


def disconnect_vpn():
    return _signal_vpn("TERM")