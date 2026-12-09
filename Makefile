# Installs the game below PREFIX. System-wide: sudo make install
# Per user: make install PREFIX="$HOME/.local"   Packages: make install PREFIX=/usr DESTDIR=<root>
PREFIX ?= /usr/local
APPDIR = $(PREFIX)/share/wayland-warheads
DEST = $(DESTDIR)$(APPDIR)

.PHONY: install uninstall

install:
	install -d $(DEST)/src/warheads $(DEST)/assets/fonts $(DESTDIR)$(PREFIX)/bin
	install -m644 src/warheads/*.py src/warheads/*.qml $(DEST)/src/warheads/
	install -m644 assets/wayland-warheads.png $(DEST)/assets/
	install -m644 assets/fonts/* $(DEST)/assets/fonts/
	install -m755 wayland-warheads $(DEST)/
	ln -sfn ../share/wayland-warheads/wayland-warheads $(DESTDIR)$(PREFIX)/bin/wayland-warheads
	install -Dm644 assets/wayland-warheads.png \
		$(DESTDIR)$(PREFIX)/share/icons/hicolor/256x256/apps/wayland-warheads.png
	install -d $(DESTDIR)$(PREFIX)/share/applications
	# Absolute Exec, so the menu entry works even when PREFIX/bin is not on PATH.
	# shortcut: PREFIX must not contain spaces or "|"; quote the Exec path if that is ever needed.
	sed 's|^Exec=wayland-warheads|Exec=$(PREFIX)/bin/wayland-warheads|' wayland-warheads.desktop \
		> $(DESTDIR)$(PREFIX)/share/applications/wayland-warheads.desktop
	chmod 644 $(DESTDIR)$(PREFIX)/share/applications/wayland-warheads.desktop

uninstall:
	rm -rf $(DEST)
	rm -f $(DESTDIR)$(PREFIX)/bin/wayland-warheads \
		$(DESTDIR)$(PREFIX)/share/icons/hicolor/256x256/apps/wayland-warheads.png \
		$(DESTDIR)$(PREFIX)/share/applications/wayland-warheads.desktop
