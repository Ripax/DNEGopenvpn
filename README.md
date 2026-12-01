# DNEGopenvpn
openvpn helper

Enter your enrolled Base32 authenticator setup key in Settings under Security
code (TOTP). The app uses PyOTP to generate a fresh code for each OpenVPN
static challenge. The settings file contains the secret and is restricted to
your user; keep it private.

While connected, the tray shows an ICMP ping to the VPN tunnel gateway every
five seconds. Each request carries a 16-byte payload. A missing reply can mean
that the gateway blocks ICMP, and does not by itself mean the VPN is down.
The system `ping` utility is required for this status.

Installing with Python packaging installs PyOTP as a dependency. If using
`make install`, install PyQt5 and PyOTP for `/usr/bin/python3` using your
distribution's package manager first; the Makefile does not install Python
dependencies. Connecting without a sudo prompt requires existing passwordless
sudo authorization for OpenVPN and the signal command.

**Security warning:** By default, installation permits the invoking user to run
OpenVPN and kill with arbitrary arguments as root, effectively granting broad
root access. Do not install this rule on a shared or managed machine without
administrator approval. Prefer an administrator-managed VPN service with
restricted authorization.

For a personal machine, install the app and sudo rule with:

```sh
make install
```

The installer requests administrator authentication when needed and selects
the invoking account automatically. Set `VPN_USER=your_username` to choose
another account or `INSTALL_SUDOERS=0` to skip the rule. The rule is validated
with `visudo`. If `/etc/sudoers.d/dneg-vpn` already contains a different
rule, it is preserved and the new rule is installed in a separate per-user
file. Other sudoers policies may still affect the effective permissions.
Staged installs can use `DESTDIR` without changing the host's sudoers policy.
