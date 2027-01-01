#!/usr/bin/env python3
"""Host-to-Docker bridge for running Claude Code inside Claude One Exit from T3 Code (Windows).

Allows T3 Code on Windows to run Codex and OpenCode natively on the host while
routing ONLY Claude Code into the fail-closed One Exit Docker container, keeping
all three agents inside the exact same Local environment for mid-thread switching.
"""

from __future__ import annotations

import json
import os
import pathlib
import shutil
import subprocess
import sys
import threading
import uuid

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
CONTAINER_CANDIDATES = ("one-exit-proxy-desktop-1", "hk-browser-session-browser-1")
FILE_PATH_FLAGS = frozenset({
    "--settings",
    "--mcp-config",
    "--append-system-prompt-file",
    "--system-prompt-file",
})
DIR_PATH_FLAGS = frozenset({"--add-dir"})
SAFE_FORWARD_ENV = (
    "CLAUDE_CODE_AUTO_CONNECT_IDE",
    "CLAUDE_CODE_IDE_SKIP_AUTO_INSTALL",
    "ENABLE_CLAUDEAI_MCP_SERVERS",
    "ANTHROPIC_MODEL",
    "ANTHROPIC_DEFAULT_SONNET_MODEL",
    "ANTHROPIC_DEFAULT_OPUS_MODEL",
    "ANTHROPIC_DEFAULT_HAIKU_MODEL",
    "MAX_THINKING_TOKENS",
    "CLAUDE_CODE_MAX_OUTPUT_TOKENS",
    "DISABLE_TELEMETRY",
    "DISABLE_ERROR_REPORTING",
    "NO_COLOR",
)


def _docker_bin() -> str:
    return shutil.which("docker") or "docker"


def _wsl_path_to_windows(raw: str) -> str:
    raw = raw.strip()
    if len(raw) >= 7 and raw.startswith("/mnt/") and raw[6] == "/":
        drive = raw[5].upper()
        rest = raw[7:].replace("/", "\\")
        return f"{drive}:\\{rest}"
    return raw


def get_host_export_dir() -> pathlib.Path:
    """Resolve the Windows host directory mounted at /export inside the container."""
    env_override = os.environ.get("ONE_EXIT_EXPORT_DIR", "").strip()
    if env_override:
        return pathlib.Path(_wsl_path_to_windows(env_override)).resolve()
    exp_file = REPO_ROOT / "direct" / "export-dir.local"
    if exp_file.is_file():
        raw = exp_file.read_text(encoding="utf-8", errors="ignore").strip()
        if raw:
            return pathlib.Path(_wsl_path_to_windows(raw)).resolve()
    return pathlib.Path(r"D:\DockerCopy").resolve()


def map_host_path_to_container(host_path: str | pathlib.Path, export_root: pathlib.Path) -> str | None:
    """Map a Windows path under export_root to /export/... (returns None if outside or not a path)."""
    if isinstance(host_path, str):
        s = host_path.strip()
        if not s or s.startswith("{") or s.startswith("["):
            return None
        p = pathlib.Path(s)
        # Never turn non-existent relative strings (like inline JSON or flags) into /export/...
        if not p.is_absolute() and not p.exists():
            return None
    else:
        p = host_path
    try:
        target = p.resolve()
        rel = target.relative_to(export_root)
    except Exception:
        return None
    posix_rel = rel.as_posix()
    return "/export" if posix_rel in ("", ".") else f"/export/{posix_rel}"


def find_running_container(docker: str) -> str | None:
    """Return the name of the active One Exit desktop container, or None if stopped."""
    try:
        out = subprocess.check_output(
            [docker, "ps", "--format", "{{.Names}}"],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=5,
        )
    except Exception:
        return None
    running = {line.strip() for line in out.splitlines() if line.strip()}
    for name in CONTAINER_CANDIDATES:
        if name in running:
            return name
    return None


def session_id_arg(args: list[str]) -> str | None:
    """A fork's --session-id takes precedence over its --resume source."""
    for flag in ('--session-id', '--resume', '-r'):
        for i, arg in enumerate(args):
            if arg == flag and i + 1 < len(args):
                value = args[i + 1]
            elif arg.startswith(flag + '='):
                value = arg[len(flag) + 1:]
            else:
                continue
            try:
                canonical = str(uuid.UUID(value))
            except ValueError:
                return None
            return canonical if value == canonical else None
    return None


# T3's Windows adapter checks projects/*/<session>.jsonl BEFORE starting the
# CLI with --resume. Export only metadata from one persisted SDK message. Never
# read Claude Desktop sessions, credentials or message bodies into Windows.
_READ_SESSION_INDEX = r'''
import json, pathlib, sys
sid = sys.argv[1]
root = pathlib.Path('/home/node/.claude/projects')
for path in root.glob('*/' + sid + '.jsonl'):
    if path.is_symlink() or path.parent.is_symlink() or not path.is_file():
        continue
    with path.open('rb') as stream:
        for raw in stream:
            try:
                row = json.loads(raw)
            except (ValueError, UnicodeError):
                continue
            if not isinstance(row, dict) or row.get('sessionId') != sid or row.get('entrypoint') != 'sdk-cli':
                continue
            if row.get('type') in ('user', 'assistant') and not row.get('isMeta') and row.get('message'):
                print(json.dumps({k:row.get(k) for k in ('type', 'sessionId', 'uuid')}))
                sys.exit(0)
sys.exit(1)
'''


def sync_session_index(docker: str, container: str, sid: str) -> bool:
    if session_id_arg(['--session-id', sid]) != sid:
        return False
    config = os.environ.get('CLAUDE_CONFIG_DIR', '').strip()
    root = pathlib.Path(config) if config else pathlib.Path.home() / '.claude'
    directory = root / 'projects' / '-one-exit-t3'
    dest = directory / (sid + '.jsonl')
    try:
        if (root / 'projects' / '-one-exit-desktop' / dest.name).is_file():
            return True
        if dest.is_file() and dest.stat().st_size:
            return True
        result = subprocess.run(
            [docker, 'exec', '-u', 'node', container, 'python3', '-c', _READ_SESSION_INDEX, sid],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=6, check=False,
        )
        if result.returncode or len(result.stdout) > 512:
            return False
        row = json.loads(result.stdout)
        if (not isinstance(row, dict) or row.get('type') not in ('user', 'assistant')
                or row.get('sessionId') != sid or not isinstance(row.get('uuid'), str)
                or str(uuid.UUID(row['uuid'])) != row['uuid']):
            return False
        index = {k: row[k] for k in ('type', 'sessionId', 'uuid')}
        directory.mkdir(parents=True, exist_ok=True)
        with dest.open('x', encoding='utf-8') as stream:
            stream.write(json.dumps(index) + '\n')
        return True
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


def index_when_persisted(docker: str, container: str, sid: str, done: threading.Event) -> None:
    # A query can stay open across turns. Index as soon as the first user
    # record exists, even if the SDK later kills the bridge on idle timeout.
    for delay in (1, 2, 4, 8, 15, 30, 60, 120):
        if done.wait(delay) or sync_session_index(docker, container, sid):
            return


def translate_args(
    args: list[str],
    export_root: pathlib.Path,
    docker: str,
    container: str,
) -> tuple[list[str], list[str]]:
    """Translate host paths in CLI args to container paths; copy temp config files into /tmp."""
    out: list[str] = []
    temp_files_in_container: list[str] = []
    tag = f"{os.getpid()}-{uuid.uuid4().hex[:6]}"

    def _handle_value(flag: str, val: str, idx: int) -> str:
        mapped = map_host_path_to_container(val, export_root)
        if mapped is not None:
            return mapped
        if flag in FILE_PATH_FLAGS:
            p = pathlib.Path(val)
            if p.is_file():
                ext = p.suffix or ".json"
                dest = f"/tmp/t3-bridge-{tag}-{idx}{ext}"
                res = subprocess.run(
                    [docker, "cp", str(p), f"{container}:{dest}"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                )
                if res.returncode == 0:
                    temp_files_in_container.append(dest)
                    return dest
        return val

    i = 0
    while i < len(args):
        arg = args[i]
        if (arg in FILE_PATH_FLAGS or arg in DIR_PATH_FLAGS) and i + 1 < len(args):
            out.append(arg)
            out.append(_handle_value(arg, args[i + 1], i))
            i += 2
            continue
        matched_eq = False
        for flag in FILE_PATH_FLAGS | DIR_PATH_FLAGS:
            prefix = f"{flag}="
            if arg.startswith(prefix):
                val = arg[len(prefix):]
                out.append(f"{prefix}{_handle_value(flag, val, i)}")
                matched_eq = True
                break
        if matched_eq:
            i += 1
            continue
        # Translate standalone paths inside export_root
        if len(arg) >= 3 and arg[1] == ":" and arg[2] in ("\\", "/"):
            mapped = map_host_path_to_container(arg, export_root)
            out.append(mapped if mapped is not None else arg)
        else:
            out.append(arg)
        i += 1

    return out, temp_files_in_container


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    docker = _docker_bin()
    export_root = get_host_export_dir()

    if args == ["--bridge-info"]:
        container = find_running_container(docker)
        cwd_mapped = map_host_path_to_container(os.getcwd(), export_root) or "/workspace"
        print(f"docker={docker}")
        print(f"container={container or 'STOPPED'}")
        print(f"export_root={export_root}")
        print(f"mapped_cwd={cwd_mapped}")
        return 0 if container else 1

    container = find_running_container(docker)
    if not container:
        sys.stderr.write(
            "Claude One Exit container is not running. "
            "Open One Exit and click Start before using Claude in T3 Code.\n"
        )
        return 1

    if args[:1] == ['--bridge-index-session']:
        return 0 if len(args) == 2 and sync_session_index(docker, container, args[1]) else 1

    container_cwd = map_host_path_to_container(os.getcwd(), export_root) or "/workspace"
    translated_args, temp_files = translate_args(args, export_root, docker, container)

    cmd = [
        docker,
        "exec",
        "-i",
        "-u",
        "node",
        "-e",
        "HOME=/home/node",
        "-e",
        "USER=node",
        "-e",
        "LOGNAME=node",
        "-e",
        "DBUS_SESSION_BUS_ADDRESS=unix:path=/run/desktop/session-bus",
        "-e",
        "TERM=dumb",
        "-w",
        container_cwd,
    ]
    for key in SAFE_FORWARD_ENV:
        val = os.environ.get(key)
        if val is not None:
            cmd.extend(["-e", f"{key}={val}"])

    cmd.append(container)
    # Resolve `claude` inside the container across standard PATH, ~/.local/bin,
    # npm-global, and Claude Desktop's auto-updated claude-code bundle.
    finder = (
        'c=$(command -v claude 2>/dev/null || true); '
        'if [ -z "$c" ]; then '
        '  for p in "$HOME/.local/bin/claude" "$HOME/.npm-global/bin/claude" /usr/local/share/npm-global/bin/claude; do '
        '    [ -x "$p" ] && c="$p" && break; '
        '  done; '
        'fi; '
        'if [ -z "$c" ]; then '
        '  c=$(ls -1t "$HOME"/.config/Claude/claude-code/*/*/claude 2>/dev/null | head -n1 || true); '
        'fi; '
        'if [ -z "$c" ]; then '
        '  echo "claude CLI not found inside container." >&2; exit 127; '
        'fi; '
        'exec "$c" "$@"'
    )
    cmd.extend(["/bin/sh", "-c", finder, "claude-bridge"])
    cmd.extend(translated_args)

    proc = subprocess.Popen(cmd, stdin=sys.stdin, stdout=sys.stdout, stderr=sys.stderr)
    sid = session_id_arg(args)
    done = threading.Event()
    if sid:
        threading.Thread(target=index_when_persisted, args=(docker, container, sid, done), daemon=True).start()
    try:
        return proc.wait()
    except KeyboardInterrupt:
        proc.terminate()
        try:
            return proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
            return 130
    finally:
        done.set()
        if sid:
            sync_session_index(docker, container, sid)
        if temp_files:
            subprocess.run(
                [docker, "exec", "-u", "0:0", container, "rm", "-f", *temp_files],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )


if __name__ == "__main__":
    raise SystemExit(main())
