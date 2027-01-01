"""Local, one-way Claude Desktop Code history discovery for Windows T3 Code."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path, PurePosixPath
import subprocess
import sys
import tempfile
import uuid


# Run this part as node, inside the selected desktop. Never expose raw JSONL,
# tool results, thinking blocks, environment variables or the keyring to T3.
READER = r'''
import json, sys, time, uuid
from pathlib import Path

def read_chat(path):
    sid = path.stem
    title, cwd, messages = '', None, []
    with path.open('rb') as f:
        for line in f:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if not isinstance(row, dict):
                continue
            if row.get('type') == 'custom-title' and isinstance(row.get('customTitle'), str):
                title = row['customTitle']
            role = row.get('type')
            if role not in ('user', 'assistant') or any(row.get(k) for k in ('isMeta','isSidechain','isCompactSummary')):
                continue
            if cwd is None:
                if row.get('entrypoint') != 'claude-desktop':
                    return
                cwd = row.get('cwd', '')
                if not isinstance(cwd, str) or not (cwd == '/export' or cwd.startswith('/export/')):
                    return
            msg = row.get('message') or {}
            if not isinstance(msg, dict) or msg.get('model') == '<synthetic>':
                continue
            content = msg.get('content')
            if isinstance(content, list):
                content = '\n'.join(x['text'] for x in content if isinstance(x, dict) and x.get('type') == 'text' and isinstance(x.get('text'), str))
            if not isinstance(content, str) or not content.strip():
                continue
            messages.append([role, row.get('uuid'), row.get('timestamp'), msg.get('model'), content])
    # A Desktop fork can contain ancestor messages with other session IDs.
    # The filename identifies the resumable branch.
    if messages:
        return [sid, cwd, title, messages]

def run(root, watch):
    seen = {}
    while True:
        for path in root.glob('*/*.jsonl'):
            try:
                if path.is_symlink() or path.parent.is_symlink() or not path.is_file() or str(uuid.UUID(path.stem)) != path.stem:
                    continue
                st = path.stat()
                stamp = (st.st_size, st.st_mtime_ns)
                if seen.get(path) == stamp:
                    continue
                data = read_chat(path)
                if data:
                    print(json.dumps([st.st_mtime, *data], ensure_ascii=True), flush=True)
                seen[path] = stamp
            except (ValueError, FileNotFoundError, PermissionError):
                continue
        if not watch:
            break
        time.sleep(12)

if __name__ == '__main__':
    run(Path('/home/node/.claude/projects'), sys.argv[1] == 'watch')
'''


def publish(data, export: Path, directory: Path) -> bool:
    modified, sid, cwd, title, messages = data
    if str(uuid.UUID(sid)) != sid or '\\' in cwd or ':' in cwd:
        raise ValueError('Invalid session metadata')
    relative = PurePosixPath(cwd).relative_to('/export')
    if '..' in relative.parts:
        raise ValueError('Outside export')
    target = export.joinpath(*relative.parts).resolve()
    if not target.is_relative_to(export) or not target.is_dir():
        return False
    dest = directory / (sid + '.jsonl')
    if directory.is_symlink() or dest.is_symlink():
        return False
    if dest.exists():
        with dest.open(encoding='utf8') as f:
            if json.loads(f.readline()).get('oneExitDesktop') != 1:
                return False
    common = {'sessionId': sid, 'cwd': str(target), 'oneExitDesktop': 1}
    lines = []
    for role, mid, timestamp, model, text in messages:
        if role not in ('user', 'assistant') or not isinstance(text, str):
            continue
        msg = {'role': role, 'content': text}
        if role == 'assistant' and isinstance(model, str):
            msg['model'] = model
        row = dict(common, type=role, message=msg)
        if isinstance(mid, str):
            row['uuid'] = mid
        if isinstance(timestamp, str):
            row['timestamp'] = timestamp
        lines.append(row)
    if not lines:
        return False
    if isinstance(title, str) and title.strip():
        lines.append(dict(common, type='custom-title', customTitle=title))
    content = ''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in lines).encode('utf8')
    if dest.exists() and dest.read_bytes() == content:
        return False
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=directory, delete=False) as tmp:
        pending = Path(tmp.name)
        tmp.write(content)
    try:
        os.utime(pending, (modified, modified))
        os.replace(pending, dest)
    finally:
        pending.unlink(missing_ok=True)
    return True


def sync(container: str, watch: bool) -> int:
    mounts = json.loads(subprocess.check_output(['docker', 'inspect', '-f', '{{json .Mounts}}', container], timeout=8))
    if not any(m['Destination'] == '/home/node/.claude' and m.get('Name') == 'hk-browser-session_claude-code-home' for m in mounts):
        return 1
    source = next(m['Source'] for m in mounts if m['Destination'] == '/export' and m['Type'] == 'bind')
    for prefix in ('/run/desktop/mnt/host/', '/host_mnt/', '/mnt/'):
        if source.startswith(prefix):
            drive, _, tail = source[len(prefix):].partition('/')
            if len(drive) == 1 and drive.isalpha():
                source = drive.upper() + ':/' + tail
            break
    export = Path(source)
    if not export.drive or not export.is_absolute() or not export.is_dir():
        return 1
    config = Path(os.environ.get('CLAUDE_CONFIG_DIR') or Path.home() / '.claude')
    directory = config / 'projects' / '-one-exit-desktop'
    cmd = ['docker', 'exec', '-u', 'node', container, 'python3', '-I', '-c', READER, 'watch' if watch else 'once']
    count = 0
    with subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE) as proc:
        for line in proc.stdout:
            try:
                count += publish(json.loads(line), export.resolve(), directory)
            except (ValueError, TypeError, OSError):
                continue
    if not watch:
        print(f'Updated {count} local Desktop Code transcripts.')
    return proc.returncode


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('container', choices=['one-exit-proxy-desktop-1', 'hk-browser-session-browser-1'])
    parser.add_argument('--watch', action='store_true')
    parser.add_argument('--start', action='store_true')
    args = parser.parse_args()
    if args.start:
        if not (Path(os.environ['LOCALAPPDATA']) / 'ClaudeOneExit' / 'desktop-history.enabled').is_file():
            return 0
        subprocess.Popen([sys.executable, __file__, args.container, '--watch'],
                         creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return 0
    if args.watch:
        import msvcrt
        state = Path(os.environ['LOCALAPPDATA']) / 'ClaudeOneExit'
        state.mkdir(parents=True, exist_ok=True)
        with (state / (args.container + '.history.lock')).open('a+b') as lock:
            try:
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                return 0
            return sync(args.container, True)
    return sync(args.container, False)


if __name__ == '__main__':
    raise SystemExit(main())
