import configparser
import os
from io import StringIO
from pathlib import Path

VPN_PROFILE_DIRS = (Path("/etc/openvpn/server"), Path("/software/vpn/servers"))
CONFIG_DIR = Path.home() / ".config" / "dneg-vpn"
APP_CONFIG_FILE = CONFIG_DIR / "config.ini"
AUTH_FILE = CONFIG_DIR / "auth.txt"
LOG_FILE = Path.home() / "vpn-connection.log"
TERMINAL = "kitty"

CONFIG_DIR.mkdir(parents=True, exist_ok=True)
os.chmod(CONFIG_DIR, 0o700)
LOG_FILE.touch(exist_ok=True)


def _atomic_write(path, content):
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        temporary.write_text(content, encoding="utf-8")
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def load_app_config():
    config = configparser.ConfigParser()
    config.read(APP_CONFIG_FILE)
    if not config.has_section("vpn"):
        config.add_section("vpn")
        config.set("vpn", "default_profile", "")
        config.set("vpn", "username", "")
        config.set("vpn", "password", "")
        with APP_CONFIG_FILE.open("w", encoding="utf-8") as file_handle:
            config.write(file_handle)
        os.chmod(APP_CONFIG_FILE, 0o600)
    return config


def save_app_config(profile, username, password, totp_secret=""):
    config = configparser.ConfigParser()
    config["vpn"] = {
        "default_profile": str(profile),
        "username": username,
        "password": password,
        "totp_secret": totp_secret,
    }
    content = StringIO()
    config.write(content)
    _atomic_write(APP_CONFIG_FILE, content.getvalue())


def write_auth_file(username, password):
    if not username or not password:
        return None
    _atomic_write(AUTH_FILE, f"{username}\n{password}\n")
    return AUTH_FILE


def discover_vpn_profiles():
    profiles = set()
    for directory in VPN_PROFILE_DIRS:
        try:
            for profile in directory.iterdir():
                if profile.is_file() and profile.suffix.lower() in (".ovpn", ".conf"):
                    profiles.add(profile.resolve())
        except (FileNotFoundError, PermissionError, OSError):
            pass
    return sorted(profiles, key=lambda item: (item.stem.lower(), str(item)))


APP_CONFIG = load_app_config()
configured_profile = Path(APP_CONFIG.get("vpn", "default_profile", fallback=""))
VPN_CONFIG = configured_profile if configured_profile.is_file() else Path()

ICON_DIR = Path(__file__).resolve().parent.parent / "icon"
ICON_CONNECTED = str(ICON_DIR / "vpn_connected.png")
ICON_DISCONNECTED = str(ICON_DIR / "vpn_disconnected.png")
ICON_CONNECTING = str(ICON_DIR / "vpn_connecting.png")