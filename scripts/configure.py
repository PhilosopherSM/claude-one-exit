#!/usr/bin/env python3
"""Interactive guided setup wizard for claude-one-exit (timezone, locale, mode, exit node).

Writes local-only configuration (workbench.local.toml) so personal settings are never committed.
Safe to re-run at any time.
"""

from __future__ import annotations

import argparse
import ipaddress
import pathlib
import sys

ROOT_DIR = pathlib.Path(__file__).resolve().parent.parent
LOCAL_TOML = ROOT_DIR / "workbench.local.toml"
ZONEINFO_DIR = pathlib.Path("/usr/share/zoneinfo")

TIMEZONE_PRESETS: list[tuple[str, str]] = [
    ("America/New_York", "US East (New York) — Default"),
    ("America/Denver", "US Mountain (Denver)"),
    ("America/Los_Angeles", "US West (Los Angeles)"),
    ("Europe/London", "UK (London)"),
    ("Europe/Berlin", "Central Europe (Berlin)"),
    ("Asia/Tokyo", "Japan (Tokyo)"),
    ("Asia/Singapore", "Singapore"),
]

DEFAULT_PACKAGES = [
    "claude-desktop",
    "firefox-esr",
    "thunar",
    "xfce4-terminal",
    "pulseaudio-utils",
    "fonts-noto-cjk",
]


def is_valid_timezone(tz: str) -> bool:
    tz = tz.strip()
    if not tz or tz.startswith("/") or ".." in tz:
        return False
    if ZONEINFO_DIR.is_dir():
        return (ZONEINFO_DIR / tz).is_file()
    return "/" in tz and all(c.isalnum() or c in "/_+-." for c in tz)


def prompt_timezone() -> str:
    print("\n1. Container Timezone (should match your Tailscale exit node region)")
    for idx, (tz, label) in enumerate(TIMEZONE_PRESETS, start=1):
        print(f"   [{idx}] {tz:<22} {label}")
    print("   [8] Custom IANA timezone (e.g. America/Denver, Europe/Amsterdam)")
    while True:
        choice = input("   Choose [1-8] or press Enter for default (America/New_York): ").strip()
        if not choice or choice == "1":
            return TIMEZONE_PRESETS[0][0]
        if choice.isdigit() and 1 <= int(choice) <= len(TIMEZONE_PRESETS):
            return TIMEZONE_PRESETS[int(choice) - 1][0]
        if choice == "8":
            custom = input("   Enter IANA timezone: ").strip()
            if is_valid_timezone(custom):
                return custom
            print(f"   Invalid timezone '{custom}'. Please use a valid IANA name (e.g. America/New_York).")
            continue
        if is_valid_timezone(choice):
            return choice
        print("   Please enter a number 1-8, a valid IANA timezone, or press Enter for default.")


def prompt_locale() -> str:
    print("\n2. Container Locale (keeps browser & app language consistent with exit region)")
    val = input("   Press Enter for default (en_US.UTF-8), or enter a locale: ").strip()
    return val or "en_US.UTF-8"


def prompt_exit_node() -> str:
    print("\n3. Tailscale Exit Node IPv4 (optional — you can also configure this later)")
    while True:
        val = input("   Enter 100.x.y.z Tailscale IP or press Enter to skip: ").strip()
        if not val:
            return ""
        try:
            ip = ipaddress.IPv4Address(val)
            return str(ip)
        except ValueError:
            print("   Invalid IPv4 address. Example: 100.64.0.10 (or press Enter to skip).")


def normalize_host_path(raw: str) -> str:
    """Convert a Windows path (e.g. D:\\DockerExport) or WSL path into a clean WSL path."""
    s = raw.strip().strip('"').strip("'")
    if not s:
        return ""
    if len(s) >= 2 and s[1] == ":" and s[0].isalpha():
        drive = s[0].lower()
        rest = s[2:].replace("\\", "/").lstrip("/")
        return f"/mnt/{drive}/{rest}" if rest else f"/mnt/{drive}"
    return s


def prompt_export_dir() -> str:
    print("\n4. Shared Export Folder (mounted inside Docker at /export for easy file exchange)")
    default_dir = str(pathlib.Path.home() / "DockerExport")
    val = input(f"   Enter Windows/WSL path (e.g. D:\\DockerExport) or press Enter for {default_dir}: ").strip()
    chosen = normalize_host_path(val) if val else default_dir
    try:
        pathlib.Path(chosen).mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    return chosen


def write_workbench_toml(target: pathlib.Path, timezone: str, locale: str) -> None:
    pkgs = ", ".join(f'"{p}"' for p in DEFAULT_PACKAGES)
    content = (
        "# Local workbench configuration (gitignored — safe for personal settings)\n"
        f"packages = [{pkgs}]\n"
        f'timezone = "{timezone}"\n'
        f'locale = "{locale}"\n'
    )
    target.write_text(content, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Guided setup wizard for claude-one-exit.")
    parser.add_argument("--defaults", action="store_true", help="Write default America/New_York + en_US.UTF-8 non-interactively.")
    parser.add_argument("--timezone", default="", help="Set timezone non-interactively.")
    parser.add_argument("--locale", default="en_US.UTF-8", help="Set locale non-interactively.")
    parser.add_argument("--output", default=str(LOCAL_TOML), help="Destination TOML path.")
    args = parser.parse_args(argv)

    target = pathlib.Path(args.output)
    if args.defaults or args.timezone:
        tz = args.timezone or "America/New_York"
        if not is_valid_timezone(tz):
            print(f"Error: invalid timezone '{tz}'", file=sys.stderr)
            return 2
        loc = args.locale or "en_US.UTF-8"
        write_workbench_toml(target, tz, loc)
        print(f"Wrote {target} (timezone={tz}, locale={loc})")
        return 0

    print("=== claude-one-exit Guided Setup ===")
    print("Tip: Match your container timezone & locale to your Tailscale exit node.")
    print("     Press Enter at any step to accept the safe default (America/New_York).")

    tz = prompt_timezone()
    loc = prompt_locale()
    exit_ip = prompt_exit_node()
    export_dir = prompt_export_dir()

    write_workbench_toml(target, tz, loc)
    if exit_ip:
        exit_file = ROOT_DIR / "direct" / "exit-node.local"
        exit_file.parent.mkdir(parents=True, exist_ok=True)
        exit_file.write_text(exit_ip + "\n", encoding="utf-8")
    if export_dir:
        exp_file = ROOT_DIR / "direct" / "export-dir.local"
        exp_file.parent.mkdir(parents=True, exist_ok=True)
        exp_file.write_text(export_dir + "\n", encoding="utf-8")

    print("\nSetup complete:")
    print(f"  - Workbench config : {target}")
    print(f"  - Timezone         : {tz}")
    print(f"  - Locale           : {loc}")
    print(f"  - Export folder    : {export_dir} -> /export (saved to direct/export-dir.local)")
    if exit_ip:
        print(f"  - Exit node IP     : {exit_ip} (saved to direct/exit-node.local)")
    else:
        print("  - Exit node IP     : skipped (configure later in direct/exit-node.local)")
    print("\nYou can re-run `python3 scripts/configure.py` anytime to change these settings.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
