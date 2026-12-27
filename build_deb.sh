#!/usr/bin/env bash
# PC HW Monitor - Debian package for the Linux GUI binary
set -euo pipefail

VERSION="1.7"
ARCH="amd64"
PACKAGE="pchwmonitor_${VERSION}_${ARCH}.deb"
STAGING="dist/deb-root"

if [[ ! -x dist/PcHwMonitor ]]; then
  echo "ERROR: dist/PcHwMonitor not found; run build_linux.sh first" >&2
  exit 1
fi

rm -rf "$STAGING"
mkdir -p "$STAGING/usr/bin" \
         "$STAGING/usr/share/applications" \
         "$STAGING/usr/share/icons/hicolor/256x256/apps" \
         "$STAGING/DEBIAN"

install -m 0755 dist/PcHwMonitor "$STAGING/usr/bin/PcHwMonitor"
install -m 0644 .github/debian/pchwmonitor.desktop "$STAGING/usr/share/applications/pchwmonitor.desktop"
install -m 0644 server/app_icon_256.png "$STAGING/usr/share/icons/hicolor/256x256/apps/pchwmonitor.png"

cat > "$STAGING/DEBIAN/control" <<EOF
Package: pchwmonitor
Version: $VERSION
Section: utils
Priority: optional
Architecture: $ARCH
Depends: libgtk-3-0, gir1.2-gtk-3.0, gir1.2-ayatanaappindicator3-0.1, libayatana-appindicator3-1
Maintainer: Obscrum <kaanturan4206@gmail.com>
Description: PC HW Monitor hardware monitoring server
 PC HW Monitor exposes PC hardware metrics to the Android app and
 starts a desktop tray on graphical Linux sessions.
EOF

mkdir -p dist
dpkg-deb --build --root-owner-group "$STAGING" "dist/$PACKAGE" >/dev/null
chmod 0644 "dist/$PACKAGE"
echo "Built dist/$PACKAGE"
