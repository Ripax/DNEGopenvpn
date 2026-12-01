PREFIX ?= /usr/local
BINDIR ?= $(PREFIX)/bin
DATADIR ?= /usr/share
SOFTWAREDIR ?= /software
APPNAME ?= dneg-vpn
VERSION ?= $(shell sed -n 's/^[[:space:]]*version="\([^"]*\)".*/\1/p' setup.py | head -n 1)
ifeq ($(strip $(VERSION)),)
VERSION := unknown
endif
APPDIR ?= $(SOFTWAREDIR)/$(APPNAME)/$(VERSION)
APPLICATIONSDIR ?= $(DATADIR)/applications
ICONSDIR ?= $(DATADIR)/icons/hicolor/scalable/apps
ICON := dneg-vpn.png
PROGRAM := $(APPNAME)
DESKTOP := $(APPLICATIONSDIR)/dneg-vpn.desktop
VPN_USER ?= $(if $(SUDO_USER),$(SUDO_USER),$(shell id -un))
OPENVPN_PATH ?= $(shell command -v openvpn 2>/dev/null)
SUDOERS_FILE ?= /etc/sudoers.d/dneg-vpn
INSTALL_SUDOERS ?= 1
export VPN_USER OPENVPN_PATH

.PHONY: all install install-files install-sudoers uninstall update-desktop-db

all:
	@echo "Run 'make install' to install DNEG VPN $(VERSION)."

install:
	@if [ -z "$(DESTDIR)" ] && [ "$$(id -u)" -ne 0 ]; then \
		echo "System installation requires administrator privileges."; \
		sudo $(MAKE) install-files VPN_USER="$$VPN_USER" INSTALL_SUDOERS="$(INSTALL_SUDOERS)" \
			PREFIX="$(PREFIX)" BINDIR="$(BINDIR)" DATADIR="$(DATADIR)" SOFTWAREDIR="$(SOFTWAREDIR)" \
			APPNAME="$(APPNAME)" VERSION="$(VERSION)" APPDIR="$(APPDIR)" \
			APPLICATIONSDIR="$(APPLICATIONSDIR)" ICONSDIR="$(ICONSDIR)" \
			OPENVPN_PATH="$$OPENVPN_PATH" SUDOERS_FILE="$(SUDOERS_FILE)"; \
	else \
		$(MAKE) install-files; \
	fi

install-files:
	@test -n "$(VERSION)" || (echo "Unable to determine project version." >&2; exit 1)
	install -d "$(DESTDIR)$(BINDIR)" "$(DESTDIR)$(APPDIR)/icon" \
		"$(DESTDIR)$(APPDIR)/core" "$(DESTDIR)$(APPDIR)/utils" \
		"$(DESTDIR)$(APPLICATIONSDIR)" "$(DESTDIR)$(ICONSDIR)"
	install -m 0755 dneg_vpn.py "$(DESTDIR)$(APPDIR)/dneg_vpn.py"
	install -m 0644 setup.py "$(DESTDIR)$(APPDIR)/setup.py"
	install -m 0644 core/*.py "$(DESTDIR)$(APPDIR)/core/"
	install -m 0644 utils/*.py "$(DESTDIR)$(APPDIR)/utils/"
	install -m 0644 icon/*.png "$(DESTDIR)$(APPDIR)/icon/"
	install -m 0644 icon/dneg.png "$(DESTDIR)$(ICONSDIR)/$(ICON)"
	printf '%s\n' \
		'[Desktop Entry]' \
		'Type=Application' \
		'Name=DNEG VPN' \
		'Comment=Connect to and monitor the DNEG VPN' \
		'Exec=$(BINDIR)/$(PROGRAM)' \
		'TryExec=$(BINDIR)/$(PROGRAM)' \
		'Icon=$(ICON:.png=)' \
		'Terminal=false' \
		'Categories=Network;Utility;' \
		'NoDisplay=false' \
		'StartupNotify=false' \
		'X-GNOME-Autostart-enabled=false' \
		> "$(DESTDIR)$(DESKTOP)"
	chmod 0644 "$(DESTDIR)$(DESKTOP)"
	@if [ -z "$(DESTDIR)" ]; then \
		command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$(APPLICATIONSDIR)" || true; \
		command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -f -t "$(DATADIR)/icons/hicolor" || true; \
	fi
	printf '%s\n' '#!/bin/sh' 'exec /usr/bin/python3 "$(APPDIR)/dneg_vpn.py" "$$@"' \
		> "$(DESTDIR)$(BINDIR)/$(PROGRAM)"
	chmod 0755 "$(DESTDIR)$(BINDIR)/$(PROGRAM)"
	@echo "Installed DNEG VPN $(VERSION) to $(APPDIR)"
	@echo "Launch with: $(PROGRAM)"
	@if [ "$(INSTALL_SUDOERS)" = "1" ]; then \
		$(MAKE) install-sudoers; \
	else \
		echo "Passwordless VPN access is not configured."; \
	fi

install-sudoers:
	@set -eu; \
	if [ -z "$$VPN_USER" ] || [ "$$VPN_USER" = root ] || ! printf '%s\n' "$$VPN_USER" | grep -Eq '^[a-z_][a-z0-9_-]*$$'; then \
		echo "Set VPN_USER to the account that will use the tray app." >&2; exit 1; \
	fi; \
	if ! id "$$VPN_USER" >/dev/null 2>&1; then \
		echo "Unknown VPN_USER: $$VPN_USER" >&2; exit 1; \
	fi; \
	if [ -z "$$OPENVPN_PATH" ] || [ ! -x "$$OPENVPN_PATH" ]; then \
		echo "OpenVPN not found; set OPENVPN_PATH to its absolute executable path." >&2; exit 1; \
	fi; \
	if ! printf '%s\n' "$$OPENVPN_PATH" | grep -Eq '^/[a-zA-Z0-9_./-]+$$'; then \
		echo "OPENVPN_PATH must be an absolute path without sudoers special characters." >&2; exit 1; \
	fi; \
	echo "WARNING: This grants $$VPN_USER broad passwordless root access via OpenVPN and kill." >&2; \
	if [ ! -d "$(DESTDIR)$(dir $(SUDOERS_FILE))" ]; then \
		install -d -m 0750 "$(DESTDIR)$(dir $(SUDOERS_FILE))"; \
	fi; \
	tmp=$$(mktemp "$(DESTDIR)$(dir $(SUDOERS_FILE)).dneg-vpn.XXXXXX"); \
	trap 'rm -f "$$tmp"' EXIT HUP INT TERM; \
	printf '%s ALL=(root) NOPASSWD: %s, /usr/sbin/kill, /usr/bin/kill\n' "$$VPN_USER" "$$OPENVPN_PATH" > "$$tmp"; \
	chmod 0440 "$$tmp"; \
	visudo -c -f "$$tmp"; \
	target="$(DESTDIR)$(SUDOERS_FILE)"; \
	if [ -e "$$target" ] || [ -L "$$target" ]; then \
		if [ ! -L "$$target" ] && cmp -s "$$tmp" "$$target"; then \
			echo "Sudoers rule already installed for $$VPN_USER."; exit 0; \
		fi; \
		echo "Preserving existing sudoers file: $$target"; \
		target="$$target-$$VPN_USER"; \
	fi; \
	if [ -e "$$target" ] || [ -L "$$target" ]; then \
		if [ ! -L "$$target" ] && cmp -s "$$tmp" "$$target"; then \
			echo "Sudoers rule already installed for $$VPN_USER."; exit 0; \
		fi; \
		echo "Refusing to overwrite existing sudoers file: $$target" >&2; exit 1; \
	fi; \
	mv -n "$$tmp" "$$target"; \
	if [ -e "$$tmp" ]; then echo "Sudoers file already exists; not overwriting." >&2; exit 1; fi; \
	echo "Installed sudoers rule for $$VPN_USER at $$target."

uninstall:
	rm -f "$(DESTDIR)$(BINDIR)/$(PROGRAM)" "$(DESTDIR)$(DESKTOP)" \
		"$(DESTDIR)$(ICONSDIR)/$(ICON)"
	rm -rf "$(DESTDIR)$(APPDIR)"
	@if [ -z "$(DESTDIR)" ]; then \
		rmdir "$(SOFTWAREDIR)/$(APPNAME)" 2>/dev/null || true; \
		command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$(APPLICATIONSDIR)" || true; \
		command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -f -t "$(DATADIR)/icons/hicolor" || true; \
	fi
	@echo "DNEG VPN $(VERSION) uninstalled."
