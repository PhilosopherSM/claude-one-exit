#!/usr/bin/env bash
# Register custom WSLg taskbar icons and .desktop entries in /usr/share/applications
# so Windows 11 taskbar shows custom icons instead of the default Linux penguin.
# Run with: sudo bash scripts/register-wslg-icons.sh
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SIBLING_DASH="$(cd "$ROOT_DIR/.." && pwd)/wslg-dashboard"
PIXMAP_DIR="/usr/share/pixmaps"
APP_DIR="/usr/share/applications"

if [[ "$(id -u)" -ne 0 ]]; then
  echo "Please run with sudo: sudo bash $0" >&2
  exit 1
fi

render_png() {
  local svg="$1" png="$2"
  python3 - "$svg" "$png" << 'PYEOF'
import sys, gi
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf
pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(sys.argv[1], 256, 256, True)
pb.savev(sys.argv[2], "png", [], [])
PYEOF
}

mkdir -p "$PIXMAP_DIR" "$APP_DIR" /usr/local/share/applications /usr/local/share/wslg-dashboard/icons
# Allow docker-group / WSL user to auto-sync newly installed container app icons without sudo
if getent group docker >/dev/null 2>&1; then
  chgrp docker /usr/local/share/applications /usr/local/share/wslg-dashboard/icons
  chmod 2775 /usr/local/share/applications /usr/local/share/wslg-dashboard/icons
fi

if [[ -f "$ROOT_DIR/assets/one-exit.svg" ]]; then
  render_png "$ROOT_DIR/assets/one-exit.svg" "$PIXMAP_DIR/one-exit.png"
  cat > "$APP_DIR/one-exit.desktop" << EOF
[Desktop Entry]
Type=Application
Name=One Exit
Comment=Single-exit network status and mode control
Exec=/usr/bin/python3 $ROOT_DIR/gnome-wslg/one-exit-app.py
Icon=$PIXMAP_DIR/one-exit.png
Terminal=false
Categories=System;Network;
EOF
  echo "Registered one-exit taskbar icon -> $APP_DIR/one-exit.desktop"
fi

if [[ -f "$SIBLING_DASH/assets/wslg-dashboard.svg" ]]; then
  render_png "$SIBLING_DASH/assets/wslg-dashboard.svg" "$PIXMAP_DIR/wslg-dashboard.png"
  cat > "$APP_DIR/wslg-dashboard.desktop" << EOF
[Desktop Entry]
Type=Application
Name=WSLg Dashboard
Comment=Native Wayland app launcher
Exec=/usr/local/bin/wslg-dashboard
Icon=$PIXMAP_DIR/wslg-dashboard.png
Terminal=false
Categories=System;Utility;
EOF
  echo "Registered wslg-dashboard taskbar icon -> $APP_DIR/wslg-dashboard.desktop"
fi
