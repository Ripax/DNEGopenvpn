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
