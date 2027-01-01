#!/usr/bin/env bash
# APT owns the template. Local profiles and Compose state belong to the user.
set -euo pipefail
if [[ $EUID == 0 ]]; then
    echo 'Run One Exit as your WSL user, without sudo.' >&2
    exit 1
fi
template="$(dirname "$(realpath "$0")")/../lib/claude-one-exit"
work="${XDG_DATA_HOME:-$HOME/.local/share}/claude-one-exit/workbench"
(
    umask 077
    mkdir -p "$work"
    exec 9>"$work/.package-lock"
    flock -w 20 9
    if ! cmp -s "$template/.package-revision" "$work/.package-revision"; then
        # Refresh packaged files only. Local .env, exported paths, subscription
        # and generated Compose files are never part of the package template.
        cp -R --no-preserve=ownership --remove-destination "$template"/* "$work/"
        install -m 0600 "$template/.package-revision" "$work/.package-revision"
    fi
)
cd "$work"
if [[ ${0##*/} == claude-one-exit-setup ]]; then
    exec /bin/bash ./setup.sh "$@"
fi
exec /usr/bin/python3 "$work/gnome-wslg/one-exit-app.py" "$@"
