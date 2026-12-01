#!/bin/bash
# Run inside the app container as the desktop user.
set -euo pipefail

main_pids=()
for proc in /proc/[0-9]*; do
    [[ -O "$proc" ]] || continue
    read -r name 2>/dev/null < "$proc/comm" || continue
    [[ "$name" == claude-desktop ]] || continue
    mapfile -d '' -t args 2>/dev/null < "$proc/cmdline" || continue
    [[ -n ${args[0]:-} ]] || continue
    case " ${args[*]} " in *" --type="*) continue ;; esac
    main_pids+=("${proc##*/}")
done

case ${#main_pids[@]} in
    0) exit 0 ;;
    1) pid=${main_pids[0]} ;;
    *) echo "Multiple Claude Desktop instances found. Close the intended instance manually." >&2; exit 1 ;;
esac

kill -TERM "$pid" || [[ ! -d /proc/$pid ]]
for ((attempt=0; attempt<100; attempt++)); do
    [[ -d /proc/$pid ]] || exit 0
    sleep 0.1
done
echo "Claude Desktop is still exiting. Retry once it has closed." >&2
exit 1
