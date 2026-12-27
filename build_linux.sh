#!/usr/bin/env bash
# PC HW Monitor - single-file Linux server build (run from repo root)
set -euo pipefail

# cloudflared version is single-sourced from .github/workflows/linux.yml env:
# the workflow pins it, verifies its sha256, and downloads cloudflared into
# server/vendor/ before build_linux.sh runs. This default only applies to
# local/manual builds; in CI the env var is already set.
CLOUDFLARED_LINUX_VERSION="${CLOUDFLARED_LINUX_VERSION:-2026.9.3}"
CLOUDFLARED_LINUX_SHA256="${CLOUDFLARED_LINUX_SHA256:-77e26d8d900e0b8469f416239d14b5f296525fdf79fee6f511ef55609e3fbac2}"

PY=python3
if [[ -x server/.venv/bin/python ]]; then
  PY=server/.venv/bin/python
elif ! "$PY" -m venv --help >/dev/null 2>&1; then
  echo "ERROR: python3-venv is required to build PcHwMonitor" >&2
  exit 1
else
  python3 -m venv server/.venv
  PY=server/.venv/bin/python
fi

VENDOR=server/vendor
CLOUDFLARED="$VENDOR/cloudflared-linux-amd64"
URL="https://github.com/cloudflare/cloudflared/releases/download/$CLOUDFLARED_LINUX_VERSION/cloudflared-linux-amd64"

mkdir -p "$VENDOR"

verify_hash() {
    local actual
    actual=$(sha256sum "$1" | awk '{print $1}')
    [[ "$actual" == "$CLOUDFLARED_LINUX_SHA256" ]]
}

if [[ -f "$CLOUDFLARED" ]]; then
    if verify_hash "$CLOUDFLARED"; then
        echo "cloudflared $CLOUDFLARED_LINUX_VERSION already present in $VENDOR (sha256 matches) - skipping download"
    else
        echo "WARNING: existing cloudflared hash mismatch - re-downloading"
        rm -f "$CLOUDFLARED"
    fi
fi

if [[ ! -f "$CLOUDFLARED" ]]; then
    echo "Downloading cloudflared $CLOUDFLARED_LINUX_VERSION into $VENDOR..."
    curl -fsSL -o "$CLOUDFLARED" "$URL"
    if ! verify_hash "$CLOUDFLARED"; then
        echo "ERROR: SHA-256 mismatch for cloudflared $CLOUDFLARED_LINUX_VERSION" >&2
        rm -f "$CLOUDFLARED"
        exit 1
    fi
fi
chmod +x "$CLOUDFLARED"

# embed cloudflared so the tunnel works without a side-by-side binary
# shortcut: LHM and PresentMon are Windows-only; Linux build carries neither

"$PY" -m pip install --upgrade pip
"$PY" -m pip install pyinstaller

"$PY" -m PyInstaller --onefile --name PcHwMonitor --hidden-import psutil --hidden-import pystray --hidden-import PIL --hidden-import qrcode --hidden-import gi --hidden-import tkinter --add-binary "$CLOUDFLARED:vendor" server/main.py
