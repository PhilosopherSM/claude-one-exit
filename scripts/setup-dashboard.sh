#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$(realpath "$0")")"

case ${1:-} in
    --without-dashboard|--check) exit 0 ;;
    --with-dashboard) exec bash connect-wslg-dashboard.sh ;;
    '') ;;
    *) exit 2 ;;
esac

if [[ -t 0 ]]; then
    while true; do
        read -rp 'Install the optional WSLg Dashboard app launcher? [Y/n] ' answer || exit 0
        case ${answer,,} in
            ''|y|yes) break ;;
            n|no) exit 0 ;;
        esac
    done
fi

if ! bash connect-wslg-dashboard.sh; then
    echo 'One Exit is configured. Optional Dashboard setup failed; retry with bash scripts/connect-wslg-dashboard.sh.' >&2
fi
