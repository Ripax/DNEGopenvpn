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

.PHONY: all install uninstall update-desktop-db

all:
	@echo "Run 'sudo make install' to install DNEG VPN $(VERSION)."

install:
	@test -n "$(VERSION)" || (echo "Unable to determine project version." >&2; exit 1)
	install -d "$(DESTDIR)$(BINDIR)" "$(DESTDIR)$(APPDIR)/icon" \
		"$(DESTDIR)$(APPDIR)/core" "$(DESTDIR)$(APPDIR)/utils" \
		"$(DESTDIR)$(APPLICATIONSDIR)" "$(DESTDIR)$(ICONSDIR)"
	install -m 0755 openVPN.py "$(DESTDIR)$(APPDIR)/openVPN.py"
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
	printf '%s\n' '#!/bin/sh' 'exec /usr/bin/python3 "$(APPDIR)/openVPN.py" "$$@"' \
		> "$(DESTDIR)$(BINDIR)/$(PROGRAM)"
	chmod 0755 "$(DESTDIR)$(BINDIR)/$(PROGRAM)"
	@echo "Installed DNEG VPN $(VERSION) to $(APPDIR)"
	@echo "Launch with: $(PROGRAM)"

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
