#!/bin/bash
set -euo pipefail

app=${1:?Specify claude, firefox, terminal or prepare}
case "$app" in
  claude) command=(claude-desktop --ozone-platform=wayland --disable-setuid-sandbox --enable-wayland-ime --wayland-text-input-version=3) ;;
  firefox) command=(firefox-esr --new-window about:blank) ;;
  terminal|prepare) command=() ;;
  *) printf 'Unknown app: %s\n' "$app" >&2; exit 2 ;;
esac
wslg=false
for option in "${@:2}"; do
  case "$option" in
    --wslg) wslg=true ;;
    *) printf 'Unknown option: %s\n' "$option" >&2; exit 2 ;;
  esac
done

root=$(dirname "$(realpath "$0")")/..
project=$root/upstream-proxy
compose=(docker compose --env-file "$project/.env" -f "$project/compose.yaml" --profile desktop)
test -s "$project/desktop.local.yaml" || exit 1
compose+=(-f "$project/desktop.local.yaml")
exec 8>"$HOME/.one-exit-desktop.lock"
flock -w 45 8 || exit 1
busy=$(docker ps --format '{{.Names}}' --filter 'name=^/hk-browser-session-browser-1$')
if [[ -n "$busy" ]]; then
  echo "Shared profile in use. Quit the apps and stop $busy first." >&2
  exit 1
fi
proxy_project=${ONE_EXIT_PROXY_PROJECT:-}
if [[ -z "$proxy_project" && -f "$project/.env" ]]; then
  proxy_project=$(grep -E '^ONE_EXIT_PROXY_PROJECT=' "$project/.env" | tail -n1 | cut -d= -f2- | tr -d '\r"'\''' || true)
fi
proxy_project=${proxy_project:-one-exit-proxy}
docker volume inspect "${proxy_project}_node-state" >/dev/null || exit 1
# Reuse the selected pool unless an explicit profile needs to be generated.
if [[ $(docker inspect -f '{{.State.Running}}' "${proxy_project}-mihomo-1" 2>/dev/null || true) != true ]]; then
  if [[ -n "${CLAUDE_ONE_EXIT_PROFILE:-}" ]] || [[ ! -s "$project/.env" || ! -s "$project/upstream.local.yaml" || ! -s "$project/generated-provider.local.yaml" ]]; then
    (cd "$project" && python.exe ./generate-upstream.py)
  fi
  "${compose[@]}" up -d --no-build --wait mihomo
fi
test -s "$project/.env" && test -s "$project/upstream.local.yaml" && test -s "$project/generated-provider.local.yaml"
node_file=$project/exit-node.local
[[ -s "$node_file" ]] || node_file=$root/direct/exit-node.local
test -s "$node_file" || { echo 'No exit-node.local found. Configure the Tailscale exit node first.' >&2; exit 1; }
expected_node=$(cat "$node_file")

gateway="${proxy_project}-tailscale-1"
browser="${proxy_project}-desktop-1"
mihomo="${proxy_project}-mihomo-1"

check_exit() {
  docker exec "$gateway" tailscale status --json | python3 -c '
import ipaddress,json,sys
s=json.load(sys.stdin); e=s.get("ExitNodeStatus") or {}
n=str(ipaddress.IPv4Address(sys.argv[1].strip()))
sys.exit(not (s.get("BackendState")=="Running" and e.get("Online") and n+"/32" in e.get("TailscaleIPs",[])))' "$expected_node"
}

# A warm launch can skip Compose and the external probe. It must still
# validate the selected exit, the live namespace and every shared volume.
warm_ready=false
if [[ "$app" != prepare ]] \
  && [[ $(docker inspect -f '{{.State.Running}}' "$mihomo" 2>/dev/null || true) == true ]] \
  && [[ $(docker inspect -f '{{.State.Running}}' "$gateway" 2>/dev/null || true) == true ]] \
  && [[ $(docker inspect -f '{{.State.Running}}' "$browser" 2>/dev/null || true) == true ]]; then
  if docker exec "$gateway" sh -ec 'iptables -S OUTPUT | grep -Fxq -- "-P OUTPUT DROP" && test "$(cat /proc/sys/net/ipv6/conf/all/disable_ipv6)" = 1' 2>/dev/null; then
    gateway_ns=$(docker exec "$gateway" readlink /proc/self/ns/net 2>/dev/null || true)
    browser_ns=$(docker exec "$browser" readlink /proc/self/ns/net 2>/dev/null || true)
    if [[ -n "$gateway_ns" && "$gateway_ns" == "$browser_ns" ]]; then
      warm_ready=true
    fi
  fi
fi

if ! "$warm_ready"; then
  "${compose[@]}" up -d --no-build --no-recreate --wait --wait-timeout 60 tailscale

  docker exec "$gateway" sh -ec 'iptables -S OUTPUT | grep -Fxq -- "-P OUTPUT DROP" && test "$(cat /proc/sys/net/ipv6/conf/all/disable_ipv6)" = 1'
  for attempt in {1..15}; do check_exit && break; ((attempt == 15)) && { echo 'The configured Tailscale exit node is not active.' >&2; exit 1; }; sleep 2; done

  "${compose[@]}" up -d --no-deps --no-build --no-recreate desktop
fi

check_exit || { echo 'The configured Tailscale exit node is not active.' >&2; exit 1; }
actual=$(docker inspect -f '{{range .Mounts}}{{.Destination}} {{.Name}}{{println}}{{end}}' "$browser")
for pair in /home/node:browser-home /home/node/.claude:claude-code-home /home/node/.config/Claude:claude-profile /home/workadmin:workadmin-home /workspace:workspace; do
  grep -Fxq "${pair%:*} hk-browser-session_${pair#*:}" <<< "$actual" || { echo "Unexpected shared volume: $pair" >&2; exit 1; }
done
gateway_ns=$(docker exec "$gateway" readlink /proc/self/ns/net)
browser_ns=$(docker exec "$browser" readlink /proc/self/ns/net)
test -n "$gateway_ns" && test "$gateway_ns" = "$browser_ns" || exit 1
docker exec "$browser" test -S /run/desktop/session-bus
exec 8>&-

if ! "$warm_ready"; then
  docker exec "$browser" curl --retry 2 -4 --noproxy '*' -fsS --max-time 10 -o /dev/null https://api.ipify.org/
  # Unlock the persistent login keyring once when the desktop container is ready,
  # so Claude works seamlessly whether launched from Start Menu or WSLg Dashboard.
  if docker exec "$browser" test -x /usr/bin/gnome-keyring-daemon 2>/dev/null; then
    /mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe -NoProfile -File "$(wslpath -w "$root/gnome-wslg/Unlock-Claude-Keyring.ps1")" -Container "$browser" >/dev/null 2>&1 || true
  fi
fi
if ! "$warm_ready" && command -v python.exe >/dev/null && [[ -f "$root/scripts/t3_history.py" ]]; then
  python.exe "$(wslpath -w "$root/scripts/t3_history.py")" "$browser" --start >/dev/null 2>&1 || true
fi
if [[ "$app" == prepare ]]; then
  exit 0
fi

display_args=()
if "$wslg"; then
  if docker exec "$browser" test -S /display/wslg-runtime/wayland-0; then
    display_args=(-e WAYLAND_DISPLAY=/display/wslg-runtime/wayland-0 -e GTK_IM_MODULE= -e XCURSOR_SIZE=32)
  else
    docker exec "$browser" test -S /display/wayland-0
    display_args=(-e WAYLAND_DISPLAY=/display/wayland-0 -e GTK_IM_MODULE= -e XCURSOR_SIZE=32)
  fi
fi
if [[ "$app" == terminal ]]; then
  if ! docker exec -u 0:0 "$browser" sh -ec 'test "$(passwd -S node | cut -d" " -f2)" = P'; then
    printf '%s\n' "Set your private container sudo password for user 'node' (input is hidden)."
    docker exec -u 0:0 -it "$browser" passwd node
  fi
  exec docker exec -it -u node -e HOME=/home/node -e USER=node -e LOGNAME=node -e TERM=xterm-256color -e COLORTERM=truecolor -w /workspace "$browser" /bin/bash
fi
docker exec "$browser" sh -ec 'command -v "$1" >/dev/null' sh "${command[0]}"
if [[ "$app" == firefox ]]; then
  docker exec -d "${display_args[@]}" "$browser" setpriv --no-new-privs sh -c 'exec "$@" > /tmp/upstream-firefox-launch.log 2>&1' sh "${command[@]}"
else
  if "$warm_ready" && docker exec "$browser" test -x /usr/bin/gnome-keyring-daemon 2>/dev/null; then
    /mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe -NoProfile -File "$(wslpath -w "$root/gnome-wslg/Unlock-Claude-Keyring.ps1")" -Container "$browser" >/dev/null 2>&1 || true
  fi
  command+=(--password-store=gnome-libsecret)
  exec docker exec -d "${display_args[@]}" "$browser" setpriv --no-new-privs "${command[@]}"
fi
