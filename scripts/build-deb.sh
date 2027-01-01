#!/usr/bin/env bash
# Build a Debian/Ubuntu .deb package for Claude One Exit so users can install via APT:
#   sudo apt install ./dist/claude-one-exit.deb
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="${1:-0.2.1}"
PKG="claude-one-exit"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT

APP_DIR="$STAGE/usr/lib/$PKG"
mkdir -p \
  "$STAGE/DEBIAN" \
  "$APP_DIR" \
  "$STAGE/usr/bin" \
  "$STAGE/usr/share/applications" \
  "$STAGE/usr/share/pixmaps" \
  "$STAGE/usr/share/icons/hicolor/scalable/apps"

# Copy tracked/clean project files (never include local secrets or .env)
for dir in direct upstream-proxy gnome-wslg scripts assets; do
  if [[ -d "$ROOT_DIR/$dir" ]]; then
    cp -a "$ROOT_DIR/$dir" "$APP_DIR/"
  fi
done
for f in profile.py setup.sh workbench.example.toml LICENSE README.md README.zh-CN.md CHANGELOG.md; do
  if [[ -f "$ROOT_DIR/$f" ]]; then
    cp -a "$ROOT_DIR/$f" "$APP_DIR/"
  fi
done

# Strip any local/untracked runtime artifacts from the staging tree
find "$APP_DIR" -type f \( \
  -name '.env' -o -name '*.local' -o -name '*.local.yaml' -o -name '*.local.json' \
  -o -name 'workbench.local.toml' -o -name '*.log' -o -name '*.pyc' \
\) -delete
find "$APP_DIR" -type d -name '__pycache__' -exec rm -rf {} +

# DrvFS can report the entire checkout as 0777. Never package writable code.
chmod -R go-w "$APP_DIR"
chmod 0644 "$APP_DIR/gnome-wslg/better_weston.py"
chmod 0755 "$APP_DIR/setup.sh" "$APP_DIR/gnome-wslg/one-exit-app.py" \
  "$APP_DIR/gnome-wslg/Open-Upstream-Docker-App.sh" "$APP_DIR/gnome-wslg/Open-Docker-App.sh" \
  "$APP_DIR/scripts/t3-claude-bridge.py" "$APP_DIR/upstream-proxy/generate-upstream.py" 2>/dev/null || true

# Icons (SVG + 256x256 PNG for WSLg taskbar & Start Menu)
cp "$ROOT_DIR/assets/one-exit.svg" "$STAGE/usr/share/icons/hicolor/scalable/apps/one-exit.svg"
python3 - "$ROOT_DIR/assets/one-exit.svg" "$STAGE/usr/share/pixmaps/one-exit.png" << 'PYEOF'
import sys, gi
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf
pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(sys.argv[1], 256, 256, True)
pb.savev(sys.argv[2], "png", [], [])
PYEOF

cat > "$STAGE/usr/bin/one-exit" << 'EOF'
#!/usr/bin/env bash
exec /usr/bin/python3 /usr/lib/claude-one-exit/gnome-wslg/one-exit-app.py "$@"
EOF
chmod 0755 "$STAGE/usr/bin/one-exit"

cat > "$STAGE/usr/bin/claude-one-exit-setup" << 'EOF'
#!/usr/bin/env bash
cd /usr/lib/claude-one-exit
exec /usr/bin/env bash /usr/lib/claude-one-exit/setup.sh "$@"
EOF
chmod 0755 "$STAGE/usr/bin/claude-one-exit-setup"

cat > "$STAGE/usr/share/applications/one-exit.desktop" << 'EOF'
[Desktop Entry]
Type=Application
Name=One Exit
Comment=Fail-closed single-exit WSLg + Docker workbench control panel
Exec=/usr/bin/one-exit
Icon=/usr/share/pixmaps/one-exit.png
Terminal=false
Categories=System;Network;Utility;
EOF

cat > "$STAGE/DEBIAN/control" << EOF
Package: $PKG
Version: $VERSION
Section: utils
Priority: optional
Architecture: all
Depends: python3, python3-gi, gir1.2-gtk-3.0, python3-yaml, adwaita-icon-theme
Maintainer: Claude One Exit Contributors
Description: Fail-closed single-exit WSLg + Docker workbench & One Exit control panel
 Isolated WSLg + Docker workbench on Windows with zero-leak single-exit routing
 (Tailscale + optional Mihomo upstream proxy), built-in subscription & node
 selector, and T3 Code hybrid multi-agent bridge.
EOF

mkdir -p "$ROOT_DIR/dist"
OUT="$ROOT_DIR/dist/${PKG}.deb"
dpkg-deb --build --root-owner-group "$STAGE" "$OUT"
echo "Built $OUT"
