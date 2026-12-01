# DNEGopenvpn
openvpn helper

Enter your enrolled Base32 authenticator setup key in Settings under Security
code (TOTP). The app uses PyOTP to generate a fresh code for each OpenVPN
static challenge. The settings file contains the secret and is restricted to
your user; keep it private.

Installing with Python packaging installs PyOTP as a dependency. If using
`make install`, install PyQt5 and PyOTP for `/usr/bin/python3` using your
distribution's package manager first; the Makefile does not install Python
dependencies. Connecting without a sudo prompt requires existing passwordless
sudo authorization for OpenVPN and the signal command.

For a personal machine, the Makefile can install a passwordless sudo rule as an
explicit opt-in:

```sh
sudo make install INSTALL_SUDOERS=1 VPN_USER=your_username
```

If the app is already installed, run `sudo make install-sudoers
VPN_USER=your_username` instead. The rule is validated with `visudo` and will
not overwrite an existing `/etc/sudoers.d/dneg-vpn` file. Review or remove that
file manually if an existing rule needs to change. Staged installs can use
`DESTDIR` without changing the host's sudoers policy.

**Security warning:** This rule permits the specified user to run OpenVPN and
kill with arbitrary arguments as root, effectively granting broad root access.
Do not install it on a shared or managed machine without administrator approval.
Prefer an administrator-managed VPN service with restricted authorization.
