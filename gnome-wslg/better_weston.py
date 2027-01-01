#!/usr/bin/env python3
"""Better Weston: WSLg startup and display diagnostics. Python 3.10+, no GUI imports."""

import argparse
import json
import os
import re
import time

VERSION = '0.1.0'
WESTON_LOG = '/mnt/wslg/weston.log'
_LIMIT = 128 * 1024
_MODE = re.compile(rb'Head mode change:[^\n]*?width:(\d+), height:(\d+)')
_GFX = re.compile(rb'RDP backend: use_gfxredir\s*=\s*([01])\b')
_REFRESH = re.compile(rb'RDP backend: rdp_monitor_refresh_rate:\s*(\d+)')


def _ready(data):
    modes = _MODE.findall(data)
    if not modes:
        return None
    return all(int(value) > 0 for value in modes[-1])


def _tail(log):
    log.seek(max(0, os.fstat(log.fileno()).st_size - _LIMIT))
    return log.read(_LIMIT)


def display_status(log_path=WESTON_LOG):
    """Return only public display metrics. Unknown readings are never reported as failures."""
    status = {'version': VERSION, 'transport': 'unknown', 'refresh_hz': None, 'layout_ready': None}
    try:
        with open(log_path, 'rb') as log:
            start = log.read(_LIMIT)
            tail = _tail(log)
    except OSError:
        return status
    gfx = _GFX.findall(start)
    if gfx:
        status['transport'] = 'shared-memory' if gfx[-1] == b'1' else 'copy'
    rates = _REFRESH.findall(start)
    if rates:
        status['refresh_hz'] = int(rates[-1]) / 1000
    ready = _ready(tail)
    status['layout_ready'] = _ready(start) if ready is None else ready
    return status


def wslg_copy_mode(log_path=WESTON_LOG):
    return display_status(log_path)['transport'] == 'copy'


def wait_for_wslg_layout(log_path=WESTON_LOG, timeout=15.0):
    """Call before importing GTK. Wait only for a known placeholder, never for missing logs."""
    try:
        with open(log_path, 'rb') as log:
            data = _tail(log)
            if _ready(data) is not False:
                return
            deadline = time.monotonic() + timeout
            while (remaining := deadline - time.monotonic()) > 0:
                time.sleep(min(remaining, 0.1))
                chunk = log.read(_LIMIT)
                if chunk:
                    data = data[-256:] + chunk
                    if _ready(data):
                        return
    except OSError:
        return


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--json', action='store_true', help='Print machine-readable diagnostics')
    parser.add_argument('--log', default=WESTON_LOG, help='Weston log to inspect')
    parser.add_argument('--version', action='version', version=VERSION)
    args = parser.parse_args()
    info = display_status(args.log)
    if args.json:
        print(json.dumps(info))
        return
    print(f'Better Weston {VERSION}')
    print('WSLg transport:', info['transport'])
    rate = info['refresh_hz']
    print('Configured RDP refresh:', 'unknown' if rate is None else f'{rate:g} Hz')
    print('Last output mode:', {None: 'unknown', False: 'placeholder', True: 'ready'}[info['layout_ready']])
    if info['transport'] == 'copy':
        print('Copy mode can reduce frame rate. Check shared memory initialization in weston.log.')


if __name__ == '__main__':
    main()
