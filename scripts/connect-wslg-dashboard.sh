#!/usr/bin/env bash
# Recommended companion helper: install or connect WSLg Dashboard for Claude One Exit.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SIBLING_DASHBOARD="$(cd "$ROOT_DIR/.." && pwd)/wslg-dashboard"
DASHBOARD_REPO="${WSLG_DASHBOARD_REPO:-https://github.com/PhilosopherSM/wslg-dashboard.git}"
DASHBOARD_DIR="${WSLG_DASHBOARD_DIR:-$HOME/.local/share/wslg-dashboard}"
CFG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/wslg-dashboard"
CFG_FILE="$CFG_DIR/config.json"

install_dashboard() {
  if command -v wslg-dashboard >/dev/null || [[ -x "$HOME/.local/bin/wslg-dashboard" ]]; then
    echo 'Using the installed WSLg Dashboard.'
    return 0
  fi
  if [[ -x "$SIBLING_DASHBOARD/install.sh" ]]; then
    bash "$SIBLING_DASHBOARD/install.sh"
    return 0
  fi
  if [[ ! -d "$DASHBOARD_DIR/.git" ]]; then
    echo "Cloning WSLg Dashboard into $DASHBOARD_DIR ..."
    git clone --depth 1 "$DASHBOARD_REPO" "$DASHBOARD_DIR"
  fi
  bash "$DASHBOARD_DIR/install.sh"
}

write_profile() {
  mkdir -p "$CFG_DIR"
  python3 - "$CFG_FILE" "$ROOT_DIR" << 'PYEOF'
import json, pathlib, sys
cfg_path = pathlib.Path(sys.argv[1])
root = pathlib.Path(sys.argv[2])
one_exit = root / "gnome-wslg" / "one-exit-app.py"
existing = {}
if cfg_path.is_file():
    try:
        existing = json.loads(cfg_path.read_text(encoding="utf-8"))
    except Exception:
        existing = {}
existing.setdefault("title", "WSLg Dashboard")
existing.setdefault("show_docker_sidebar", "auto")
existing.setdefault("pinned", [])
custom = existing.setdefault("custom_apps", [])
existing_ids = {item.get("id") for item in custom if isinstance(item, dict)}
for item in [
    {
        "id": "custom:one-exit-claude",
        "name": "Claude",
        "command": f"/usr/bin/python3 '{one_exit}' --launch claude",
        "icon": "claude-docker",
        "terminal": False,
        "source": "custom",
    },
    {
        "id": "custom:one-exit-firefox",
        "name": "Firefox",
        "command": f"/usr/bin/python3 '{one_exit}' --launch firefox",
        "icon": "firefox-docker",
        "terminal": False,
        "source": "custom",
    },
]:
    if item["id"] not in existing_ids:
        custom.append(item)
cfg_path.write_text(json.dumps(existing, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"Configured WSLg Dashboard profile -> {cfg_path}")
PYEOF
}

if [[ "${1:-}" == "--profile-only" ]]; then
  write_profile
  exit 0
fi

install_dashboard
write_profile
