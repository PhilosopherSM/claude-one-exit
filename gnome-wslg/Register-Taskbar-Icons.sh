#!/bin/bash
set -euo pipefail

launcher=$(realpath "$(dirname "$0")/Open-Docker-App.sh")
# Escape a quoted Exec argument, then escape backslashes for the desktop file.
quoted=$(printf '%s' "$launcher" | sed 's/[%]/%%/g; s/["`$\\]/\\&/g; s/\\/\\\\/g')
container=hk-browser-session-browser-1
icons=/usr/local/share/claude-one-exit/icons
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
docker inspect -f '{{.State.Running}}' "$container" | grep -qx true

register() {
    local id=$1 icon=$2 app=$3 label=$4
    local entry="/usr/share/applications/$id.desktop"
    local source="/usr/share/icons/hicolor/128x128/apps/$icon.png"
    if ! docker exec "$container" test -f "$source"; then return; fi
    if [[ -e "$entry" || -L "$entry" ]]; then
        if [[ -L "$entry" ]] || ! grep -Fxq 'X-Claude-One-Exit=true' "$entry"; then
            printf 'Keeping existing entry %s\n' "$entry"
            return
        fi
    fi
    docker exec "$container" cat "$source" > "$stage/$id.png"
    local launch_command="/usr/bin/bash \"$quoted\" $app --wslg"
    if [[ $app == claude ]]; then
        launch_command="/usr/bin/bash \"${quoted%/*}/Claude-WSLg.sh\""
    fi
    cat > "$stage/$id.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=$label (Docker, WSLg)
Exec=$launch_command
Icon=$icons/$id.png
Terminal=false
Categories=Utility;
X-Claude-One-Exit=true
EOF
    sudo install -D -m 0644 "$stage/$id.png" "$icons/$id.png"
    sudo install -m 0644 "$stage/$id.desktop" "$entry"
}

register com.anthropic.Claude claude-desktop claude Claude
register firefox-esr firefox-esr firefox Firefox
register thunar org.xfce.thunar files Files
