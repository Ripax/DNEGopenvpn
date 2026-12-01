import pyotp


def generate_totp(secret, timestamp=None):
    normalized = "".join(secret.split()).upper()
    if not normalized:
        raise ValueError("TOTP secret is empty")
    try:
        totp = pyotp.TOTP(normalized)
        return totp.now() if timestamp is None else totp.at(timestamp)
    except (ValueError, TypeError) as error:
        raise ValueError("Invalid TOTP secret") from error