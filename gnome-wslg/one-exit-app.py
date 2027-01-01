#!/usr/bin/env python3
"""One Exit - Compact network status & mode control panel for Claude One Exit.

Pure status/control panel (no app launcher grid). Keeps --launch and --attach-terminal
CLI entrypoints for Start Menu shortcuts.
"""

from __future__ import annotations

import fcntl
import json
import os
import pathlib
import shutil
import subprocess
import sys
import threading

SCRIPT_DIR = pathlib.Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
import better_weston

if __name__ == "__main__" and sys.argv[1:] == ["--display-status"]:
    print(json.dumps(better_weston.display_status()))
    raise SystemExit(0)

if os.path.exists("/mnt/wslg/runtime-dir/wayland-0"):
    _xdg = os.environ.get("XDG_RUNTIME_DIR", "")
    if not (_xdg and os.path.exists(os.path.join(_xdg, "wayland-0"))):
        os.environ["WAYLAND_DISPLAY"] = "/mnt/wslg/runtime-dir/wayland-0"
    os.environ.setdefault("GDK_BACKEND", "wayland")
    # PyGObject connects to the compositor at import time.
    if __name__ == "__main__" and sys.argv[1:] in ([], ["--demo"]) and os.environ['GDK_BACKEND'] == 'wayland':
        better_weston.wait_for_wslg_layout()
os.environ.setdefault("GTK_THEME", "Adwaita")

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk

WORKBENCH_ROOT = SCRIPT_DIR.parent
OUTPUTS_ROOT = WORKBENCH_ROOT.parent / "outputs"
CONFIG_DIR = pathlib.Path.home() / ".config" / "one-exit"
MODE_FILE = CONFIG_DIR / "mode"
THEME_FILE = CONFIG_DIR / "theme"
SCALE_FILE = CONFIG_DIR / "scale"


def _read_proxy_env() -> dict[str, str]:
    vals: dict[str, str] = {}
    env_file = WORKBENCH_ROOT / "upstream-proxy" / ".env"
    if env_file.is_file():
        for line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if "=" in line and not line.startswith("#"):
                k, v = line.split("=", 1)
                vals[k.strip()] = v.strip().strip('"').strip("'")
    return vals


_PROXY_ENV = _read_proxy_env()
PROXY_PROJECT = os.environ.get("ONE_EXIT_PROXY_PROJECT", "").strip() or _PROXY_ENV.get("ONE_EXIT_PROXY_PROJECT", "one-exit-proxy")
PROXY_CONTAINER = f"{PROXY_PROJECT}-desktop-1"
PROXY_MIHOMO = f"{PROXY_PROJECT}-mihomo-1"
PROXY_TAILSCALE = f"{PROXY_PROJECT}-tailscale-1"
DIRECT_CONTAINER = "hk-browser-session-browser-1"
DIRECT_TAILSCALE = "hk-tailscale-tailscale-1"


def _build_css(dark: bool, scale: float = 1.0) -> bytes:
    bg = "#0b0d12" if dark else "#f2f4f8"
    fg = "#f1f5f9" if dark else "#0f172a"
    card = "#161b26" if dark else "#ffffff"
    card_hover = "#1f2738" if dark else "#eff6ff"
    card_active = "#273147" if dark else "#dbeafe"
    border = "#283044" if dark else "#d5dce8"
    sub = "#94a3b8" if dark else "#475569"
    hdr = "#11151d" if dark else "#ffffff"
    icon_hover = "#1e2433" if dark else "#e2e8f0"
    seg_bg = "#11151d" if dark else "#e5eaf2"
    stop_hover = "#2b161b" if dark else "#fef2f2"
    start_hover = "#0d281f" if dark else "#ecfdf5"
    base_px = round(14 * scale)
    key_px = round(13 * scale)
    val_px = round(13.5 * scale)
    toast_px = round(12 * scale)
    pad_v = round(9 * scale)
    pad_h = round(13 * scale)
    return f"""
window, button, label, headerbar {{ text-shadow: none; -gtk-icon-shadow: none; outline: none; }}
decoration {{ border-radius: 12px; box-shadow: 0 6px 20px rgba(0, 0, 0, 0.22), 0 0 0 1px {border}; }}
window, window.csd, dialog, messagedialog {{ background-color: {bg}; color: {fg}; font-size: {base_px}px; border-radius: 0 0 12px 12px; }}
dialog label, messagedialog label {{ color: {fg}; }}
dialog button, messagedialog button {{ background-image: none; background-color: {card}; color: {fg}; border: 1px solid {border}; border-radius: 8px; box-shadow: none; }}
dialog button:hover, messagedialog button:hover {{ background-color: {card_hover}; border-color: #3b82f6; }}
entry {{ background-image: none; background-color: {card}; color: {fg}; border: 1px solid {border}; border-radius: 8px; padding: 6px 10px; box-shadow: none; }}
entry:focus {{ border-color: #3b82f6; }}
scrolledwindow {{ border: 1px solid {border}; border-radius: 10px; background-color: {card}; }}
list, list row {{ background-color: {card}; color: {fg}; }}
list row {{ border-bottom: 1px solid {border}; }}
list row:hover {{ background-color: {card_hover}; }}
radiobutton, checkbutton {{ color: {fg}; }}
menu {{ background-color: {card}; color: {fg}; border: 1px solid {border}; border-radius: 10px; padding: 6px; }}
menu menuitem {{ color: {fg}; border-radius: 7px; padding: 7px 12px; }}
menu menuitem:hover {{ background-color: {card_hover}; color: #2563eb; }}
menu separator {{ background-color: {border}; margin: 4px 6px; }}
.link-btn {{ background-image: none; background-color: transparent; color: #3b82f6; border: none; padding: 2px 4px; font-weight: 600; box-shadow: none; }}
.link-btn:hover {{ color: #2563eb; text-decoration: underline; }}
headerbar {{ background-image: none; background-color: {hdr}; color: {fg}; border-bottom: 1px solid {border}; border-radius: 12px 12px 0 0; box-shadow: none; padding: 6px 12px; }}
.status-card {{ background-color: {card}; border: 1px solid {border}; border-radius: 12px; padding: {round(14 * scale)}px; }}
.row-key {{ color: {sub}; font-size: {key_px}px; font-weight: 600; }}
.row-val {{ color: {fg}; font-size: {val_px}px; font-weight: 700; }}
.ok-val {{ color: #10b981; font-size: {val_px}px; font-weight: 700; }}
.warn-val {{ color: #ef4444; font-size: {val_px}px; font-weight: 700; }}
.muted-val {{ color: {sub}; font-size: {key_px}px; font-weight: 500; }}
.seg-box {{ background-color: {seg_bg}; border: 1px solid {border}; border-radius: 11px; padding: 3px; }}
.nav-seg {{ background-color: {seg_bg}; border: 1px solid {border}; border-radius: 10px; padding: 2px; }}
.nav-btn {{ background-image: none; background-color: transparent; color: {sub}; border: 1px solid transparent; border-radius: 8px; padding: 4px 16px; font-size: {key_px}px; font-weight: 600; box-shadow: none; }}
.nav-btn:hover {{ color: {fg}; background-color: {card_hover}; }}
.nav-btn-active {{ background-image: none; background-color: {card}; color: {fg}; border: 1px solid {border}; border-radius: 8px; padding: 4px 16px; font-size: {key_px}px; font-weight: 700; box-shadow: 0 1px 2px rgba(0, 0, 0, 0.08); }}
.mode-btn {{ background-image: none; background-color: transparent; color: {sub}; border: 1px solid transparent; border-radius: 8px; padding: {pad_v - 2}px {pad_h}px; font-size: {key_px}px; font-weight: 600; box-shadow: none; }}
.mode-btn:hover {{ color: {fg}; background-color: {card_hover}; }}
.mode-btn:active {{ background-color: {card_active}; }}
.mode-proxy-active {{ background-image: none; background-color: #10b981; color: #ffffff; border: 1px solid #059669; border-radius: 8px; padding: {pad_v - 2}px {pad_h}px; font-size: {key_px}px; font-weight: 700; box-shadow: none; }}
.mode-proxy-active:hover {{ background-color: #059669; }}
.mode-proxy-active:active {{ background-color: #047857; }}
.mode-direct-active {{ background-image: none; background-color: #2563eb; color: #ffffff; border: 1px solid #1d4ed8; border-radius: 8px; padding: {pad_v - 2}px {pad_h}px; font-size: {key_px}px; font-weight: 700; box-shadow: none; }}
.mode-direct-active:hover {{ background-color: #1d4ed8; }}
.mode-direct-active:active {{ background-color: #1e40af; }}
.start-btn {{ background-image: none; background-color: {card}; color: #10b981; border: 1px solid #10b981; border-radius: 10px; padding: {pad_v}px {pad_h}px; font-size: {key_px}px; font-weight: 700; box-shadow: none; }}
.start-btn:hover {{ background-color: {start_hover}; border-color: #059669; }}
.start-btn:active {{ background-color: #10b981; color: #ffffff; }}
.start-btn:disabled {{ opacity: 0.38; }}
.stop-btn {{ background-image: none; background-color: {card}; color: #ef4444; border: 1px solid #ef4444; border-radius: 10px; padding: {pad_v}px {pad_h}px; font-size: {key_px}px; font-weight: 600; box-shadow: none; }}
.stop-btn:hover {{ background-color: {stop_hover}; border-color: #dc2626; }}
.stop-btn:active {{ background-color: #ef4444; color: #ffffff; }}
.stop-btn:disabled {{ opacity: 0.38; }}
.icon-btn {{ background-image: none; background-color: transparent; color: {sub}; border: 1px solid transparent; border-radius: 8px; padding: 5px 8px; box-shadow: none; }}
.icon-btn:hover {{ background-color: {icon_hover}; color: {fg}; }}
.icon-btn:active {{ background-color: {card_active}; }}
.inline-btn {{ background-image: none; background-color: {bg}; color: {sub}; border: 1px solid {border}; border-radius: 7px; padding: 4px 8px; box-shadow: none; }}
.inline-btn:hover {{ background-color: {card_hover}; color: {fg}; border-color: #3b82f6; }}
.inline-btn:active {{ background-color: {card_active}; }}
.pill-btn {{ background-image: none; background-color: {bg}; color: {fg}; border: 1px solid {border}; border-radius: 7px; padding: 4px 10px; font-size: {toast_px}px; font-weight: 600; box-shadow: none; }}
.pill-btn:hover {{ background-color: {card_hover}; color: #2563eb; border-color: #3b82f6; }}
.pill-btn:active {{ background-color: {card_active}; }}
.toast-label {{ font-size: {toast_px}px; color: {sub}; }}
tooltip, tooltip.background {{ background-color: {card}; color: {fg}; border: 1px solid {border}; border-radius: 8px; box-shadow: 0 4px 12px rgba(0, 0, 0, 0.14); }}
tooltip decoration {{ border-radius: 8px; box-shadow: none; border: none; }}
tooltip > box {{ background-color: transparent; padding: 4px 10px; }}
tooltip label {{ color: {fg}; font-size: {toast_px}px; text-shadow: none; }}
""".encode("utf-8")


def get_preferred_mode() -> str:
    if MODE_FILE.is_file():
        m = MODE_FILE.read_text(encoding="utf-8").strip().lower()
        if m in ("proxy", "direct"):
            return m
    return "proxy"


def set_preferred_mode(mode: str) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    MODE_FILE.write_text(mode + "\n", encoding="utf-8")


def get_running_mode() -> str | None:
    try:
        out = subprocess.check_output(
            ["docker", "ps", "--format", "{{.Names}}"], stderr=subprocess.DEVNULL, text=True, timeout=3
        )
        names = set(out.splitlines())
        if PROXY_CONTAINER in names and DIRECT_CONTAINER not in names:
            return "proxy"
        if DIRECT_CONTAINER in names and PROXY_CONTAINER not in names:
            return "direct"
    except Exception:
        pass
    return None


def get_any_stack_running() -> str | None:
    """Return 'proxy' or 'direct' if any gateway/desktop container of that stack is running."""
    try:
        out = subprocess.check_output(
            ["docker", "ps", "--format", "{{.Names}}"], stderr=subprocess.DEVNULL, text=True, timeout=3
        )
        names = set(out.splitlines())
        if names & {PROXY_CONTAINER, PROXY_TAILSCALE, PROXY_MIHOMO}:
            return "proxy"
        if names & {DIRECT_CONTAINER, DIRECT_TAILSCALE}:
            return "direct"
    except Exception:
        pass
    return None


def stack_containers_for(mode: str) -> list[str]:
    if mode == "proxy":
        return [PROXY_CONTAINER, PROXY_TAILSCALE, PROXY_MIHOMO]
    return [DIRECT_CONTAINER, DIRECT_TAILSCALE]


def container_for(mode: str) -> str:
    return PROXY_CONTAINER if mode == "proxy" else DIRECT_CONTAINER


def check_network_health(mode: str) -> dict[str, str | bool | None]:
    """Query Mihomo relay, Tailscale exit node, and active endpoint without blocking UI."""
    env = _read_proxy_env()
    ep_ip = env.get("UPSTREAM_IP", "").strip()
    ep_port = env.get("UPSTREAM_PORT", "").strip()
    upstream = f"{ep_ip}:{ep_port}" if (mode == "proxy" and ep_ip and ep_port) else ""

    mihomo_ok: bool | None = None
    mihomo_text = "Off (Direct)"
    if mode == "proxy":
        try:
            raw_m = subprocess.check_output(
                ["docker", "inspect", "-f", "{{.State.Running}}|{{if .State.Health}}{{.State.Health.Status}}{{end}}", PROXY_MIHOMO],
                stderr=subprocess.DEVNULL, text=True, timeout=2,
            ).strip()
            running_m, health_m = (raw_m.split("|", 1) + [""])[:2]
            if running_m != "true":
                mihomo_ok = None
                mihomo_text = "Stopped"
            elif health_m == "healthy":
                mihomo_ok = True
                mihomo_text = "Healthy ✓"
            else:
                mihomo_ok = False
                mihomo_text = f"Unhealthy ({health_m or 'starting'}) ⚠"
        except Exception:
            mihomo_ok = None
            mihomo_text = "Stopped"

    ts_container = PROXY_TAILSCALE if mode == "proxy" else DIRECT_TAILSCALE
    ts_ok: bool | None = None
    exit_text = "Stopped"
    try:
        ts_running = subprocess.check_output(
            ["docker", "inspect", "-f", "{{.State.Running}}", ts_container],
            stderr=subprocess.DEVNULL, text=True, timeout=2,
        ).strip()
        if ts_running == "true":
            raw = subprocess.check_output(
                ["docker", "exec", ts_container, "tailscale", "status", "--json"],
                stderr=subprocess.DEVNULL, text=True, timeout=4,
            )
            data = json.loads(raw)
            exit_st = data.get("ExitNodeStatus") or {}
            if data.get("BackendState") == "Running" and exit_st.get("Online"):
                ips = exit_st.get("TailscaleIPs") or []
                ip_str = ips[0].split("/")[0] if ips else "Online"
                ts_ok = True
                exit_text = f"Online ({ip_str}) ✓"
            else:
                ts_ok = False
                exit_text = f"Not Ready ({data.get('BackendState', 'Unknown')}) ⚠"
    except Exception:
        ts_ok = None
        exit_text = "Stopped"

    return {
        "mihomo_ok": mihomo_ok,
        "mihomo_text": mihomo_text,
        "ts_ok": ts_ok,
        "exit_text": exit_text,
        "upstream": upstream,
    }


def _ensure_matching_netns(mode: str) -> None:
    """If tailscale gateway was restarted, restart desktop so it re-joins the live netns."""
    gw = PROXY_TAILSCALE if mode == "proxy" else DIRECT_TAILSCALE
    desk = container_for(mode)
    try:
        gw_ns = subprocess.check_output(["docker", "exec", gw, "readlink", "/proc/self/ns/net"], stderr=subprocess.DEVNULL, text=True, timeout=2).strip()
        dk_ns = subprocess.check_output(["docker", "exec", desk, "readlink", "/proc/self/ns/net"], stderr=subprocess.DEVNULL, text=True, timeout=2).strip()
        if gw_ns and dk_ns and gw_ns != dk_ns:
            subprocess.run(["docker", "restart", desk], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    except Exception:
        pass


def attach_terminal_in_place() -> None:
    running = get_running_mode()
    mode = running or get_preferred_mode()
    container = container_for(mode)
    if running == mode:
        _ensure_matching_netns(mode)
        pw_check = subprocess.run(
            ["docker", "exec", "-u", "0:0", container, "sh", "-ec", 'test "$(passwd -S node | cut -d" " -f2)" = P'],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False,
        )
        if pw_check.returncode != 0:
            print("Set your private container sudo password for user 'node' (input is hidden).", flush=True)
            subprocess.run(["docker", "exec", "-u", "0:0", "-it", container, "passwd", "node"], check=True)
        os.execvp("docker", [
            "docker", "exec", "-it", "-u", "node",
            "-e", "HOME=/home/node", "-e", "USER=node", "-e", "LOGNAME=node",
            "-e", "TERM=xterm-256color", "-e", "COLORTERM=truecolor",
            "-w", "/workspace", container, "/bin/bash",
        ])
    script = SCRIPT_DIR / ("Open-Upstream-Docker-App.sh" if mode == "proxy" else "Open-Docker-App.sh")
    os.execvp("bash", ["bash", str(script), "terminal", "--wslg"])


def launch_cli_app(target: str) -> None:
    mode = get_running_mode() or get_preferred_mode()
    script = SCRIPT_DIR / ("Open-Upstream-Docker-App.sh" if mode == "proxy" else "Open-Docker-App.sh")
    subprocess.Popen(["bash", str(script), target, "--wslg"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class OneExitStatusWindow(Gtk.Window):
    """Compact status & mode control panel (no app launcher)."""

    def __init__(self, demo: bool = False) -> None:
        super().__init__(title="One Exit")
        self.demo = demo
        self.ui_scale = 1.0
        if SCALE_FILE.is_file():
            try:
                self.ui_scale = max(0.85, min(1.8, float(SCALE_FILE.read_text(encoding="utf-8").strip())))
            except ValueError:
                self.ui_scale = 1.0
        self.set_default_size(round(500 * self.ui_scale), 1)
        self.set_resizable(True)

        self.dark = THEME_FILE.is_file() and THEME_FILE.read_text(encoding="utf-8").strip() == "dark"
        self.css_provider = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(), self.css_provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )

        hb = Gtk.HeaderBar()
        hb.set_show_close_button(True)
        hb.set_title("One Exit")

        btn_zoom_out = Gtk.Button.new_from_icon_name("zoom-out-symbolic", Gtk.IconSize.BUTTON)
        btn_zoom_out.get_style_context().add_class("icon-btn")
        btn_zoom_out.set_tooltip_text("Zoom Out (Ctrl -)")
        btn_zoom_out.connect("clicked", lambda _: self.adjust_scale(-0.15))
        hb.pack_start(btn_zoom_out)

        btn_zoom_in = Gtk.Button.new_from_icon_name("zoom-in-symbolic", Gtk.IconSize.BUTTON)
        btn_zoom_in.get_style_context().add_class("icon-btn")
        btn_zoom_in.set_tooltip_text("Zoom In (Ctrl +)")
        btn_zoom_in.connect("clicked", lambda _: self.adjust_scale(0.15))
        hb.pack_start(btn_zoom_in)

        self._dashboard_bin = self._find_wslg_dashboard()
        if self._dashboard_bin:
            btn_dash = Gtk.Button.new_from_icon_name("view-grid-symbolic", Gtk.IconSize.BUTTON)
            btn_dash.get_style_context().add_class("icon-btn")
            btn_dash.set_tooltip_text("Open WSLg Dashboard")
            btn_dash.connect("clicked", lambda _: self.on_open_dashboard())
            hb.pack_start(btn_dash)

        self.reveal_exit = False
        self.reveal_upstream = False
        self._last_status: tuple[str | None, str | None, str, dict[str, str | bool | None]] | None = None

        menu_btn = Gtk.MenuButton()
        menu_btn.set_image(Gtk.Image.new_from_icon_name("open-menu-symbolic", Gtk.IconSize.BUTTON))
        menu_btn.get_style_context().add_class("icon-btn")
        menu_btn.set_tooltip_text("Menu & Information")
        app_menu = Gtk.Menu()
        if self._dashboard_bin:
            mi_dash = Gtk.MenuItem(label="Open WSLg Dashboard")
            mi_dash.connect("activate", lambda _: self.on_open_dashboard())
            app_menu.append(mi_dash)
        mi_sub = Gtk.MenuItem(label="Subscription & Nodes...")
        mi_sub.connect("activate", lambda _: self.on_configure_upstream())
        app_menu.append(mi_sub)
        app_menu.append(Gtk.SeparatorMenuItem())
        mi_about = Gtk.MenuItem(label="About One Exit")
        mi_about.connect("activate", lambda _: self.on_show_about())
        app_menu.append(mi_about)
        app_menu.show_all()
        menu_btn.set_popup(app_menu)
        hb.pack_end(menu_btn)

        btn_refresh = Gtk.Button.new_from_icon_name("view-refresh-symbolic", Gtk.IconSize.BUTTON)
        btn_refresh.get_style_context().add_class("icon-btn")
        btn_refresh.set_tooltip_text("Refresh gateway status")
        btn_refresh.connect("clicked", lambda _: self.refresh_status())
        hb.pack_end(btn_refresh)

        self.theme_btn = Gtk.Button.new_from_icon_name(
            "display-brightness-symbolic" if self.dark else "weather-clear-night-symbolic",
            Gtk.IconSize.BUTTON,
        )
        self.theme_btn.get_style_context().add_class("icon-btn")
        self.theme_btn.set_tooltip_text("Toggle Light / Dark theme")
        self.theme_btn.connect("clicked", self.on_toggle_theme)
        hb.pack_end(self.theme_btn)
        self.set_titlebar(hb)

        self._apply_theme()
        self.connect("key-press-event", self.on_key_press)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        root.set_border_width(16)
        self.add(root)

        # Status Card (4 clean, self-explanatory rows)
        card = Gtk.Grid(column_spacing=16, row_spacing=12)
        card.set_row_homogeneous(True)
        card.get_style_context().add_class("status-card")
        root.pack_start(card, True, True, 0)

        # Row 0: Workspace status
        k_ws = Gtk.Label(label="Workspace:", xalign=0)
        k_ws.get_style_context().add_class("row-key")
        self.val_container = Gtk.Label(label="Checking...", xalign=0)
        self.val_container.get_style_context().add_class("row-val")
        self.val_container.set_hexpand(True)
        card.attach(k_ws, 0, 0, 1, 1)
        card.attach(self.val_container, 1, 0, 1, 1)

        # Row 1: Tailscale Exit Node
        k_ts = Gtk.Label(label="Tailscale Exit:", xalign=0)
        k_ts.get_style_context().add_class("row-key")
        ts_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.val_tailscale = Gtk.Label(label="Checking...", xalign=0)
        self.val_tailscale.get_style_context().add_class("row-val")
        self.val_tailscale.set_hexpand(True)
        ts_box.pack_start(self.val_tailscale, True, True, 0)
        self.btn_eye_exit = Gtk.Button.new_from_icon_name("view-conceal-symbolic", Gtk.IconSize.BUTTON)
        self.btn_eye_exit.set_tooltip_text("Show Exit Node IP")
        self.btn_eye_exit.get_style_context().add_class("inline-btn")
        self.btn_eye_exit.connect("clicked", self.on_toggle_eye, "exit")
        ts_box.pack_end(self.btn_eye_exit, False, False, 0)
        card.attach(k_ts, 0, 1, 1, 1)
        card.attach(ts_box, 1, 1, 1, 1)

        # Row 2: Proxy Relay (Mihomo status + aligned eye toggle)
        k_pr = Gtk.Label(label="Proxy Relay:", xalign=0)
        k_pr.get_style_context().add_class("row-key")
        pr_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.val_relay = Gtk.Label(label="Checking...", xalign=0)
        self.val_relay.get_style_context().add_class("row-val")
        self.val_relay.set_ellipsize(3)
        self.val_relay.set_hexpand(True)
        pr_box.pack_start(self.val_relay, True, True, 0)
        self.btn_eye_upstream = Gtk.Button.new_from_icon_name("view-conceal-symbolic", Gtk.IconSize.BUTTON)
        self.btn_eye_upstream.set_tooltip_text("Show relay server IP")
        self.btn_eye_upstream.get_style_context().add_class("inline-btn")
        self.btn_eye_upstream.connect("clicked", self.on_toggle_eye, "upstream")
        pr_box.pack_end(self.btn_eye_upstream, False, False, 0)
        card.attach(k_pr, 0, 2, 1, 1)
        card.attach(pr_box, 1, 2, 1, 1)

        # Row 3: Subscription & Proxy Nodes (config group)
        k_sub = Gtk.Label(label="Subscription:", xalign=0)
        k_sub.get_style_context().add_class("row-key")
        sub_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.val_sub = Gtk.Label(label=self._display_subscription_summary(), xalign=0)
        self.val_sub.get_style_context().add_class("row-val")
        self.val_sub.set_ellipsize(3)
        self.val_sub.set_hexpand(True)
        sub_box.pack_start(self.val_sub, True, True, 0)
        btn_manage_sub = Gtk.Button(label="Manage")
        btn_manage_sub.set_tooltip_text("Import subscription URL or YAML and select relay nodes")
        btn_manage_sub.get_style_context().add_class("pill-btn")
        btn_manage_sub.connect("clicked", self.on_configure_upstream)
        sub_box.pack_end(btn_manage_sub, False, False, 0)
        card.attach(k_sub, 0, 3, 1, 1)
        card.attach(sub_box, 1, 3, 1, 1)

        # Row 4: Shared Export Folder (host folder <-> /export inside container)
        k_exp = Gtk.Label(label="Export Folder:", xalign=0)
        k_exp.get_style_context().add_class("row-key")
        exp_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.val_export = Gtk.Label(label=self._display_export_dir(), xalign=0)
        self.val_export.get_style_context().add_class("row-val")
        self.val_export.set_tooltip_text("Mounted inside Docker at /export (~/export)")
        self.val_export.set_ellipsize(3)
        self.val_export.set_hexpand(True)
        exp_box.pack_start(self.val_export, True, True, 0)

        btn_open_exp = Gtk.Button(label="Open")
        btn_open_exp.set_tooltip_text("Open shared export folder in Windows Explorer")
        btn_open_exp.get_style_context().add_class("pill-btn")
        btn_open_exp.connect("clicked", self.on_open_export)
        exp_box.pack_start(btn_open_exp, False, False, 0)

        btn_chg_exp = Gtk.Button(label="Change")
        btn_chg_exp.set_tooltip_text("Change shared export folder")
        btn_chg_exp.get_style_context().add_class("pill-btn")
        btn_chg_exp.connect("clicked", self.on_change_export)
        exp_box.pack_start(btn_chg_exp, False, False, 0)
        card.attach(k_exp, 0, 4, 1, 1)
        card.attach(exp_box, 1, 4, 1, 1)

        # Row 5: T3 Code Bridge (run local Codex/OpenCode + Docker single-exit Claude in one T3 Code env)
        k_t3 = Gtk.Label(label="T3 Code Bridge:", xalign=0)
        k_t3.get_style_context().add_class("row-key")
        t3_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.val_t3 = Gtk.Label(label="Checking...", xalign=0)
        self.val_t3.get_style_context().add_class("row-val")
        self.val_t3.set_ellipsize(3)
        self.val_t3.set_hexpand(True)
        t3_box.pack_start(self.val_t3, True, True, 0)

        self.btn_t3_action = Gtk.Button(label="Copy Path")
        self.btn_t3_action.set_tooltip_text("Build or copy the Windows .exe bridge path for T3 Code → Settings → Providers → Claude → Binary path")
        self.btn_t3_action.get_style_context().add_class("pill-btn")
        self.btn_t3_action.connect("clicked", self.on_t3_bridge_action)
        t3_box.pack_end(self.btn_t3_action, False, False, 0)
        card.attach(k_t3, 0, 5, 1, 1)
        card.attach(t3_box, 1, 5, 1, 1)

        for r_widget in (k_ws, k_ts, k_pr, k_sub, k_exp, k_t3):
            r_widget.set_vexpand(True)
            r_widget.set_valign(Gtk.Align.CENTER)
        for v_widget in (self.val_container, ts_box, pr_box, sub_box, exp_box, t3_box):
            v_widget.set_vexpand(True)
            v_widget.set_valign(Gtk.Align.CENTER)

        # Mode Segmented Selector (left) + Lifecycle Controls (right)
        controls = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)

        seg_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=3)
        seg_box.set_homogeneous(True)
        seg_box.get_style_context().add_class("seg-box")
        self.btn_proxy = Gtk.Button(label="Proxy Mode")
        self.btn_proxy.connect("clicked", lambda _: self.on_set_mode("proxy"))
        seg_box.pack_start(self.btn_proxy, True, True, 0)

        self.btn_direct = Gtk.Button(label="Direct Mode")
        self.btn_direct.connect("clicked", lambda _: self.on_set_mode("direct"))
        seg_box.pack_start(self.btn_direct, True, True, 0)
        controls.pack_start(seg_box, True, True, 0)

        power_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.btn_start = Gtk.Button(label="Start")
        self.btn_start.set_tooltip_text("Start gateway & workspace containers for the selected mode")
        self.btn_start.get_style_context().add_class("start-btn")
        self.btn_start.connect("clicked", self.on_start_container)
        power_box.pack_start(self.btn_start, False, False, 0)

        self.btn_stop = Gtk.Button(label="Stop")
        self.btn_stop.set_tooltip_text("Stop workspace and routing containers (desktop, tailscale, mihomo)")
        self.btn_stop.get_style_context().add_class("stop-btn")
        self.btn_stop.connect("clicked", self.on_stop_container)
        power_box.pack_start(self.btn_stop, False, False, 0)
        controls.pack_end(power_box, False, False, 0)
        root.pack_start(controls, False, False, 0)

        if not demo and better_weston.wslg_copy_mode():
            warning = Gtk.Label(label="WSLg copy mode: animations may stutter. Save work before restarting WSL.", xalign=0)
            warning.set_line_wrap(True)
            warning.set_max_width_chars(58)
            warning.set_tooltip_text("Quit Linux apps and Docker Desktop, then run wsl --shutdown in PowerShell. This stops all WSL distributions.")
            root.pack_start(warning, False, False, 0)

        self.toast = Gtk.Label(label="Start your workspace here, then open an app from the Start menu.", xalign=0)
        self.toast.set_ellipsize(3)
        self.toast.get_style_context().add_class("toast-label")
        root.pack_start(self.toast, False, False, 0)

        self.active_mode: str | None = None
        self._busy = False
        self._t3_bridge_win_path: str | None = None
        self._refresh_t3_bridge_state()
        self.refresh_status()
        GLib.timeout_add_seconds(6, self._periodic_refresh)

    def _get_t3_bridge_paths(self) -> tuple[str | None, str | None]:
        """Return (win_path, wsl_path) for claude-one-exit-bridge.exe if running under WSL."""
        ps = "/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe"
        if not os.path.exists(ps):
            return None, None
        try:
            win_local = subprocess.check_output(
                [ps, "-NoProfile", "-Command", "$env:LOCALAPPDATA"],
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=3,
            ).strip()
            if not win_local:
                return None, None
            win_exe = f"{win_local}\\ClaudeOneExit\\bin\\claude-one-exit-bridge.exe"
            wsl_exe = subprocess.check_output(["wslpath", "-u", win_exe], stderr=subprocess.DEVNULL, text=True, timeout=2).strip()
            return win_exe, wsl_exe
        except Exception:
            return None, None

    def _refresh_t3_bridge_state(self) -> None:
        def worker() -> None:
            win_exe, wsl_exe = self._get_t3_bridge_paths()
            exists = bool(wsl_exe and os.path.isfile(wsl_exe))

            def finish() -> bool:
                self._t3_bridge_win_path = win_exe
                if exists:
                    self._set_val(self.val_t3, "Ready ✓", True)
                    self.btn_t3_action.set_label("Copy Path")
                else:
                    self._set_val(self.val_t3, "Not built", None, muted=True)
                    self.btn_t3_action.set_label("Build")
                return False

            GLib.idle_add(finish)

        threading.Thread(target=worker, daemon=True).start()

    def on_t3_bridge_action(self, _btn: Gtk.Button) -> None:
        win_exe, wsl_exe = self._get_t3_bridge_paths()
        if win_exe and wsl_exe and os.path.isfile(wsl_exe):
            try:
                clip = "/mnt/c/Windows/System32/clip.exe"
                if os.path.exists(clip):
                    subprocess.run([clip], input=win_exe, text=True, check=False)
                cb = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
                cb.set_text(win_exe, -1)
                self.toast.set_text("Copied! Paste into T3 Code → Settings → Providers → Claude → Binary path.")
            except Exception as exc:
                self.toast.set_text(f"Copy failed: {exc}")
            return

        ps = "/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe"
        script_wsl = str(WORKBENCH_ROOT / "scripts" / "Build-T3-Claude-Bridge.ps1")
        if not os.path.exists(ps) or not os.path.isfile(script_wsl):
            self.toast.set_text("Build-T3-Claude-Bridge.ps1 not found.")
            return
        self.toast.set_text("Building claude-one-exit-bridge.exe...")
        self.btn_t3_action.set_sensitive(False)

        def worker() -> None:
            try:
                win_script = subprocess.check_output(["wslpath", "-w", script_wsl], text=True, timeout=2).strip()
                res = subprocess.run(
                    [ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", win_script],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                ok = res.returncode == 0
                err = (res.stderr or res.stdout or "").strip().splitlines()
                tail = err[-1] if err else "build failed"
            except Exception as exc:
                ok = False
                tail = str(exc)

            def finish() -> bool:
                self.btn_t3_action.set_sensitive(True)
                self._refresh_t3_bridge_state()
                if ok:
                    self.toast.set_text("Bridge .exe built! Click Copy Path and paste into T3 Code Claude Binary path.")
                else:
                    self.toast.set_text(f"Bridge build failed: {tail[:90]}")
                return False

            GLib.idle_add(finish)

        threading.Thread(target=worker, daemon=True).start()

    def _find_wslg_dashboard(self) -> str | None:
        for candidate in (
            shutil.which("wslg-dashboard"),
            str(pathlib.Path.home() / ".local" / "bin" / "wslg-dashboard"),
            "/usr/local/bin/wslg-dashboard",
            "/usr/bin/wslg-dashboard",
        ):
            if candidate and os.path.isfile(candidate) and os.access(candidate, os.X_OK):
                return candidate
        return None

    def on_open_dashboard(self) -> None:
        dash = self._dashboard_bin or self._find_wslg_dashboard()
        if not dash:
            self.toast.set_text("WSLg Dashboard is not installed.")
            return
        try:
            subprocess.Popen([dash], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            self.toast.set_text("Opened WSLg Dashboard.")
        except Exception as exc:
            self.toast.set_text(f"Failed to open WSLg Dashboard: {exc}")

    def _open_url(self, url: str) -> None:
        cmd_exe = "/mnt/c/Windows/System32/cmd.exe"
        if os.path.exists(cmd_exe):
            subprocess.Popen(
                [cmd_exe, "/c", "start", "", url],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return
        subprocess.Popen(["xdg-open", url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def on_show_about(self) -> None:
        existing = getattr(self, "_about_win", None)
        if existing is not None and existing.get_visible():
            existing.present()
            return

        win = Gtk.Window(title="About One Exit")
        win.set_default_size(round(470 * self.ui_scale), 1)
        win.set_resizable(False)
        win.set_position(Gtk.WindowPosition.CENTER)

        hb = Gtk.HeaderBar()
        hb.set_show_close_button(True)
        hb.set_title("About One Exit")
        win.set_titlebar(hb)

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        outer.set_border_width(18)

        title = Gtk.Label(label="Claude One Exit", xalign=0)
        title.get_style_context().add_class("row-val")
        outer.pack_start(title, False, False, 0)

        desc = Gtk.Label(
            label=(
                "Isolated WSLg + Docker GUI workbench on Windows with zero-leak single-exit routing "
                "(Tailscale + optional Mihomo upstream proxy). Built for Claude Desktop/Code, ready for any Linux app."
            ),
            xalign=0,
        )
        desc.set_line_wrap(True)
        desc.set_max_width_chars(52)
        desc.get_style_context().add_class("toast-label")
        outer.pack_start(desc, False, False, 0)

        # Card 1: Project metadata
        proj_grid = Gtk.Grid(column_spacing=16, row_spacing=8)
        proj_grid.get_style_context().add_class("status-card")
        display = better_weston.display_status()
        transport = {'shared-memory': 'Shared memory', 'copy': 'Copy mode', 'unknown': 'Unknown'}[display['transport']]
        if display['refresh_hz'] is not None:
            transport += f" · {display['refresh_hz']:g} Hz configured"
        proj_rows = [
            ("WSLg:", transport, None),
            ("License:", "MITNC-1.1", None),
            ("GitHub:", "PhilosopherSM/claude-one-exit", "https://github.com/PhilosopherSM/claude-one-exit"),
        ]
        for idx, (k_txt, v_txt, url) in enumerate(proj_rows):
            k = Gtk.Label(label=k_txt, xalign=0)
            k.get_style_context().add_class("row-key")
            proj_grid.attach(k, 0, idx, 1, 1)
            if url:
                btn = Gtk.Button(label=v_txt)
                btn.set_halign(Gtk.Align.START)
                btn.set_tooltip_text(url)
                btn.get_style_context().add_class("link-btn")
                btn.connect("clicked", lambda _b, u=url: self._open_url(u))
                proj_grid.attach(btn, 1, idx, 1, 1)
            else:
                v = Gtk.Label(label=v_txt, xalign=0)
                v.get_style_context().add_class("row-val")
                proj_grid.attach(v, 1, idx, 1, 1)
        outer.pack_start(proj_grid, False, False, 0)

        # Card 2: Acknowledgements & Related Projects
        ack_hdr = Gtk.Label(label="Acknowledgements & Related Projects", xalign=0)
        ack_hdr.get_style_context().add_class("row-key")
        outer.pack_start(ack_hdr, False, False, 0)

        ack_grid = Gtk.Grid(column_spacing=14, row_spacing=8)
        ack_grid.get_style_context().add_class("status-card")
        ack_rows = [
            ("Better Weston", f"Display runtime {better_weston.VERSION}", "https://github.com/PhilosopherSM/better-weston"),
            ("T3 Code", "Multi-agent coding client", "https://github.com/pingdotgg/t3code"),
            ("Mihomo", "Upstream proxy core", "https://github.com/MetaCubeX/mihomo"),
            ("Tailscale", "Single-exit mesh VPN", "https://github.com/tailscale/tailscale"),
            ("WSLg Dashboard", "Optional app launcher", "https://github.com/PhilosopherSM/wslg-dashboard"),
        ]
        for idx, (name, role, url) in enumerate(ack_rows):
            btn = Gtk.Button(label=name)
            btn.set_halign(Gtk.Align.START)
            btn.set_tooltip_text(url)
            btn.get_style_context().add_class("link-btn")
            btn.connect("clicked", lambda _b, u=url: self._open_url(u))
            lbl_role = Gtk.Label(label=role, xalign=0)
            lbl_role.get_style_context().add_class("muted-val")
            ack_grid.attach(btn, 0, idx, 1, 1)
            ack_grid.attach(lbl_role, 1, idx, 1, 1)
        outer.pack_start(ack_grid, False, False, 0)

        win.add(outer)
        win.connect("destroy", lambda _: setattr(self, "_about_win", None))
        self._about_win = win
        win.show_all()
        win.present()

    def _display_subscription_summary(self) -> str:
        env = _read_proxy_env()
        eps = [e for e in env.get("UPSTREAM_ENDPOINTS", "").split(",") if e.strip()]
        if eps:
            n = len(eps)
            return f"Configured ({n} failover {'node' if n == 1 else 'nodes'})"
        if env.get("UPSTREAM_IP"):
            return "Configured (1 node)"
        return "Not configured"

    def _apply_theme(self) -> None:
        settings = Gtk.Settings.get_default()
        if settings is not None:
            settings.set_property("gtk-application-prefer-dark-theme", self.dark)
        self.css_provider.load_from_data(_build_css(self.dark, self.ui_scale))

    def adjust_scale(self, delta: float) -> None:
        self.ui_scale = round(max(0.85, min(1.8, self.ui_scale + delta)), 2)
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        SCALE_FILE.write_text(f"{self.ui_scale}\n", encoding="utf-8")
        self._apply_theme()
        self.resize(round(500 * self.ui_scale), 1)
        self.toast.set_text(f"UI scale: {round(self.ui_scale * 100)}%")

    def reset_scale(self) -> None:
        self.ui_scale = 1.0
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        SCALE_FILE.write_text("1.0\n", encoding="utf-8")
        self._apply_theme()
        self.resize(500, 1)
        self.toast.set_text("UI scale reset to 100%")

    def on_key_press(self, _widget: Gtk.Widget, event: Gdk.EventKey) -> bool:
        if event.state & Gdk.ModifierType.CONTROL_MASK:
            if event.keyval in (Gdk.KEY_plus, Gdk.KEY_equal, Gdk.KEY_KP_Add):
                self.adjust_scale(0.15)
                return True
            if event.keyval in (Gdk.KEY_minus, Gdk.KEY_KP_Subtract):
                self.adjust_scale(-0.15)
                return True
            if event.keyval in (Gdk.KEY_0, Gdk.KEY_KP_0):
                self.reset_scale()
                return True
        return False

    def _get_export_dir(self) -> str:
        exp_file = WORKBENCH_ROOT / "direct" / "export-dir.local"
        if exp_file.is_file():
            val = exp_file.read_text(encoding="utf-8", errors="ignore").strip()
            if val:
                return val
        local_yaml = WORKBENCH_ROOT / "upstream-proxy" / "desktop.local.yaml"
        if local_yaml.is_file():
            lines = local_yaml.read_text(encoding="utf-8", errors="ignore").splitlines()
            for i, line in enumerate(lines):
                if "target: /export" in line and i > 0 and "source:" in lines[i - 1]:
                    return lines[i - 1].split("source:", 1)[1].strip().strip('"').strip("'")
        return ""

    def _display_export_dir(self) -> str:
        p = self._get_export_dir()
        if not p:
            return "Not configured"
        if p.startswith("/mnt/") and len(p) >= 6 and p[5].isalpha():
            drive = p[5].upper()
            rest = p[6:].replace("/", "\\")
            return f"{drive}:{rest}"
        return p

    def on_open_export(self, _btn: Gtk.Button) -> None:
        p = self._get_export_dir()
        if not p or not os.path.isdir(p):
            self.toast.set_text("Export folder not configured yet — click the edit icon to choose one.")
            return
        ps = "/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe"
        if os.path.exists(ps):
            def worker() -> None:
                try:
                    win_path = subprocess.check_output(["wslpath", "-w", p], text=True, timeout=2).strip()
                    folder_name = pathlib.Path(p).name.replace("'", "''")
                    safe_path = win_path.replace("'", "''")
                    cmd = (
                        f"Start-Process explorer.exe -ArgumentList '\"{safe_path}\"';"
                        "Start-Sleep -Milliseconds 350;"
                        "Add-Type -TypeDefinition 'using System;using System.Runtime.InteropServices;using System.Text;"
                        "public class ExpFocus{public delegate bool EP(IntPtr h,IntPtr l);"
                        "[DllImport(\"user32.dll\")]public static extern bool EnumWindows(EP p,IntPtr l);"
                        "[DllImport(\"user32.dll\")]public static extern bool IsWindowVisible(IntPtr h);"
                        "[DllImport(\"user32.dll\",CharSet=CharSet.Unicode)]public static extern int GetClassName(IntPtr h,StringBuilder s,int n);"
                        "[DllImport(\"user32.dll\",CharSet=CharSet.Unicode)]public static extern int GetWindowText(IntPtr h,StringBuilder s,int n);"
                        "[DllImport(\"user32.dll\")]public static extern bool SetForegroundWindow(IntPtr h);"
                        "[DllImport(\"user32.dll\")]public static extern bool ShowWindow(IntPtr h,int n);"
                        "[DllImport(\"user32.dll\")]public static extern bool IsIconic(IntPtr h);"
                        "[DllImport(\"user32.dll\")]public static extern void keybd_event(byte v,byte s,uint f,UIntPtr e);"
                        "public static IntPtr Find(string name){IntPtr r=IntPtr.Zero;EnumWindows((h,l)=>{"
                        "if(!IsWindowVisible(h))return true;var c=new StringBuilder(64);GetClassName(h,c,64);"
                        "if(c.ToString()!=\"CabinetWClass\")return true;var t=new StringBuilder(256);GetWindowText(h,t,256);"
                        "if(t.ToString().IndexOf(name,StringComparison.OrdinalIgnoreCase)>=0){r=h;return false;}return true;},IntPtr.Zero);return r;}}';"
                        f"$h=[ExpFocus]::Find('{folder_name}');"
                        "if($h -ne [IntPtr]::Zero){"
                        "[ExpFocus]::keybd_event(0x12,0,0,[UIntPtr]::Zero);[ExpFocus]::keybd_event(0x12,0,2,[UIntPtr]::Zero);"
                        "if([ExpFocus]::IsIconic($h)){[ExpFocus]::ShowWindow($h,9)|Out-Null};"
                        "[ExpFocus]::SetForegroundWindow($h)|Out-Null}"
                    )
                    subprocess.run([ps, "-NoProfile", "-WindowStyle", "Hidden", "-Command", cmd],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                except Exception:
                    pass

            threading.Thread(target=worker, daemon=True).start()
            return
        subprocess.Popen(["xdg-open", p], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def _pick_windows_folder(self, initial_wsl_path: str) -> str | None:
        """Open native Windows 11 folder picker and return the chosen WSL path (or None if cancelled)."""
        ps = "/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe"
        if not os.path.exists(ps):
            return None
        init_win = ""
        if initial_wsl_path and os.path.isdir(initial_wsl_path):
            try:
                init_win = subprocess.check_output(["wslpath", "-w", initial_wsl_path], text=True, timeout=2).strip()
            except Exception:
                init_win = ""
        safe_init = init_win.replace("'", "''")
        ps_script = (
            "Add-Type -AssemblyName System.Windows.Forms;"
            "$f = New-Object System.Windows.Forms.Form;"
            "$f.TopMost = $true; $f.StartPosition = 'CenterScreen';"
            "$d = New-Object System.Windows.Forms.FolderBrowserDialog;"
            "$d.Description = 'Select Shared Export Folder (mapped to /export inside Docker)';"
            "$d.UseDescriptionForTitle = $true;"
            "$d.ShowNewFolderButton = $true;"
            f"if ('{safe_init}' -and (Test-Path -LiteralPath '{safe_init}')) {{ $d.SelectedPath = '{safe_init}' }}"
            "if ($d.ShowDialog($f) -eq [System.Windows.Forms.DialogResult]::OK) { Write-Output $d.SelectedPath }"
        )
        res = subprocess.run([ps, "-NoProfile", "-STA", "-Command", ps_script], capture_output=True, text=True, check=False)
        win_chosen = (res.stdout or "").strip()
        if not win_chosen:
            return None
        try:
            return subprocess.check_output(["wslpath", "-u", win_chosen], text=True, timeout=2).strip()
        except Exception:
            return None

    def _save_export_dir(self, chosen: str) -> None:
        exp_file = WORKBENCH_ROOT / "direct" / "export-dir.local"
        exp_file.parent.mkdir(parents=True, exist_ok=True)
        exp_file.write_text(chosen + "\n", encoding="utf-8")

        local_yaml = WORKBENCH_ROOT / "upstream-proxy" / "desktop.local.yaml"
        if local_yaml.is_file():
            lines = local_yaml.read_text(encoding="utf-8", errors="ignore").splitlines()
            changed = False
            for i, line in enumerate(lines):
                if "target: /export" in line and i > 0 and "source:" in lines[i - 1]:
                    indent = lines[i - 1].split("source:", 1)[0]
                    lines[i - 1] = f"{indent}source: {chosen}"
                    changed = True
            if changed:
                local_yaml.write_text("\n".join(lines) + "\n", encoding="utf-8")

        self.val_export.set_text(self._display_export_dir())
        self.toast.set_text("Export folder updated. Stop & Start container to apply new mount.")

    def on_change_export(self, _btn: Gtk.Button) -> None:
        cur = self._get_export_dir()
        if os.path.exists("/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe"):
            self.toast.set_text("Waiting for Windows folder picker...")

            def worker() -> None:
                chosen = self._pick_windows_folder(cur)

                def finish() -> bool:
                    if chosen:
                        self._save_export_dir(chosen)
                    else:
                        self.toast.set_text("Export folder unchanged.")
                    return False

                GLib.idle_add(finish)

            threading.Thread(target=worker, daemon=True).start()
            return

        dlg = Gtk.FileChooserDialog(
            title="Select Shared Export Folder (mapped to /export)",
            transient_for=self,
            action=Gtk.FileChooserAction.SELECT_FOLDER,
        )
        dlg.add_buttons(Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL, "Select", Gtk.ResponseType.OK)
        if cur and os.path.isdir(cur):
            dlg.set_current_folder(cur)
        resp = dlg.run()
        chosen = dlg.get_filename() if resp == Gtk.ResponseType.OK else None
        dlg.destroy()
        if chosen:
            self._save_export_dir(chosen)

    def on_toggle_theme(self, _btn: Gtk.Button) -> None:
        self.dark = not self.dark
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        THEME_FILE.write_text("dark\n" if self.dark else "light\n", encoding="utf-8")
        icon = "display-brightness-symbolic" if self.dark else "weather-clear-night-symbolic"
        self.theme_btn.set_image(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.BUTTON))
        self._apply_theme()

    def _periodic_refresh(self) -> bool:
        self.refresh_status()
        return True

    def refresh_status(self) -> None:
        if self.demo:
            self._apply_status(
                "proxy",
                "proxy",
                "proxy",
                {
                    "mihomo_ok": True,
                    "mihomo_text": "Healthy ✓",
                    "ts_ok": True,
                    "exit_text": "Online (100.64.0.10) ✓",
                    "upstream": "203.0.113.10:8443",
                },
            )
            return

        def worker() -> None:
            running = get_running_mode()
            stack_running = get_any_stack_running()
            pref = get_preferred_mode()
            health = check_network_health(running or stack_running or pref)
            GLib.idle_add(self._apply_status, running, stack_running, pref, health)

        threading.Thread(target=worker, daemon=True).start()

    def _set_val(self, lbl: Gtk.Label, text: str, ok: bool | None = None, muted: bool = False) -> None:
        sc = lbl.get_style_context()
        for c in ("row-val", "ok-val", "warn-val", "muted-val"):
            sc.remove_class(c)
        if muted:
            sc.add_class("muted-val")
        else:
            sc.add_class("ok-val" if ok is True else ("warn-val" if ok is False else "row-val"))
        lbl.set_text(text)

    def on_configure_upstream(self, _btn: Gtk.Button | None = None) -> None:
        existing = getattr(self, "_upstream_win", None)
        if existing is not None and existing.get_visible():
            existing.present()
            return
        if str(SCRIPT_DIR) not in sys.path:
            sys.path.insert(0, str(SCRIPT_DIR))
        from upstream_dialog import UpstreamDialog

        win = UpstreamDialog(self, WORKBENCH_ROOT, CONFIG_DIR, self._on_upstream_applied)
        win.connect("destroy", lambda _: setattr(self, "_upstream_win", None))
        self._upstream_win = win
        win.present()

    def _on_upstream_applied(self, pool: list[dict]) -> None:
        self.val_sub.set_text(self._display_subscription_summary())
        names = ", ".join(item.get("_orig_name", item.get("name", "")) for item in pool[:3])
        if get_any_stack_running() != "proxy":
            self.toast.set_text(f"Upstream updated ({len(pool)} nodes: {names}). Click Start to apply.")
            self.refresh_status()
            return

        self.toast.set_text(f"Reloading Mihomo with {len(pool)} new node(s)...")

        def worker() -> None:
            proj = WORKBENCH_ROOT / "upstream-proxy"
            cmd = [
                "docker",
                "compose",
                "--env-file",
                str(proj / ".env"),
                "-f",
                str(proj / "compose.yaml"),
                "up",
                "-d",
                "--no-build",
                "--force-recreate",
                "--wait",
                "mihomo",
            ]
            res = subprocess.run(cmd, capture_output=True, text=True, check=False)

            def finish() -> bool:
                if res.returncode == 0:
                    self.toast.set_text(f"Mihomo reloaded ({len(pool)} failover nodes active).")
                else:
                    err = (res.stderr or res.stdout or "").strip().splitlines()
                    tail = err[-1] if err else "reload failed"
                    self.toast.set_text(f"Mihomo reload error: {tail[:90]}")
                self.refresh_status()
                return False

            GLib.idle_add(finish)

        threading.Thread(target=worker, daemon=True).start()

    def on_toggle_eye(self, _btn: Gtk.Button, key: str) -> None:
        if key == "exit":
            self.reveal_exit = not self.reveal_exit
            shown = self.reveal_exit
            btn = self.btn_eye_exit
        else:
            self.reveal_upstream = not self.reveal_upstream
            shown = self.reveal_upstream
            btn = self.btn_eye_upstream
        # Icon reflects current visibility state: open eye when visible, slashed eye when hidden
        icon = "view-reveal-symbolic" if shown else "view-conceal-symbolic"
        btn.set_image(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.BUTTON))
        btn.set_tooltip_text("Hide IP address" if shown else "Show IP address")
        if self._last_status is not None:
            self._apply_status(*self._last_status)

    def _mask_exit_text(self, text: str) -> str:
        if self.reveal_exit or "(" not in text or ")" not in text:
            return text
        left, rest = text.split("(", 1)
        _ip, right = rest.split(")", 1)
        return f"{left.strip()} {right.strip()}".strip()

    def _mask_upstream(self, text: str) -> tuple[str, bool]:
        if text in ("—", "None", "Not configured", ""):
            return text, True
        if self.reveal_upstream:
            return text, False
        return "Hidden", True

    def _apply_status(self, running: str | None, stack_running: str | None, pref: str, health: dict[str, str | bool | None]) -> bool:
        self._last_status = (running, stack_running, pref, health)
        self.active_mode = running
        self.stack_mode = stack_running
        eff_mode = running or stack_running or pref

        if running:
            self._set_val(self.val_container, f"Running ({running.title()})", True)
        elif stack_running:
            self._set_val(self.val_container, f"Gateway Only ({stack_running.title()})", None)
        else:
            self._set_val(self.val_container, f"Stopped ({pref.title()} selected)", None, muted=True)

        ts_ok = health.get("ts_ok")
        ts_text = self._mask_exit_text(str(health["exit_text"]))
        self._set_val(self.val_tailscale, ts_text, ts_ok if isinstance(ts_ok, bool) else None, muted=(ts_ok is None))

        m_ok = health.get("mihomo_ok")
        m_text = str(health["mihomo_text"])
        up_ep = str(health.get("upstream") or "")
        self.val_sub.set_text(self._display_subscription_summary())

        if eff_mode != "proxy":
            self._set_val(self.val_relay, "Off (Direct)", None, muted=True)
        else:
            if self.reveal_upstream and up_ep:
                relay_text = f"{m_text.replace(' ✓', '')} · {up_ep}"
                self._set_val(self.val_relay, relay_text, m_ok if isinstance(m_ok, bool) else None, muted=(m_ok is None))
            else:
                self._set_val(self.val_relay, m_text, m_ok if isinstance(m_ok, bool) else None, muted=(m_ok is None))

        for b in (self.btn_proxy, self.btn_direct):
            sc = b.get_style_context()
            for cls in ("mode-btn", "mode-proxy-active", "mode-direct-active"):
                sc.remove_class(cls)
        if pref == "proxy":
            self.btn_proxy.get_style_context().add_class("mode-proxy-active")
            self.btn_direct.get_style_context().add_class("mode-btn")
        else:
            self.btn_proxy.get_style_context().add_class("mode-btn")
            self.btn_direct.get_style_context().add_class("mode-direct-active")

        self.btn_start.set_sensitive((running is None) and (not self._busy))
        self.btn_stop.set_sensitive((stack_running is not None) and (not self._busy))
        return False

    def on_start_container(self, _btn: Gtk.Button) -> None:
        if self.active_mode or self._busy:
            return
        mode = get_preferred_mode()
        script = SCRIPT_DIR / ("Open-Upstream-Docker-App.sh" if mode == "proxy" else "Open-Docker-App.sh")
        self._busy = True
        self.btn_start.set_sensitive(False)
        self.toast.set_text(f"Starting {mode.title()} gateway & workspace...")

        def worker() -> None:
            res = subprocess.run(["bash", str(script), "prepare", "--wslg"], capture_output=True, text=True, check=False)
            def done() -> bool:
                self._busy = False
                self.refresh_status()
                if res.returncode == 0:
                    launcher = 'WSLg Dashboard' if self._dashboard_bin else 'the Start menu'
                    self.toast.set_text(f"{mode.title()} workspace is ready. Launch apps from {launcher}.")
                else:
                    err = (res.stderr or res.stdout or "startup failed").strip().splitlines()[-1]
                    self.toast.set_text(f"Start failed: {err}")
                return False
            GLib.idle_add(done)

        threading.Thread(target=worker, daemon=True).start()

    def on_set_mode(self, mode: str) -> None:
        if self.active_mode and self.active_mode != mode:
            dlg = Gtk.MessageDialog(
                transient_for=self,
                flags=0,
                message_type=Gtk.MessageType.QUESTION,
                buttons=Gtk.ButtonsType.NONE,
                text=f"Switch to {mode.title()} Mode?",
            )
            dlg.format_secondary_text(
                f"The {self.active_mode.title()} desktop container is currently running. "
                "Switching modes requires stopping it (closing open apps inside it)."
            )
            dlg.add_button("Cancel", Gtk.ResponseType.CANCEL)
            dlg.add_button("Stop & Switch", Gtk.ResponseType.OK)
            resp = dlg.run()
            dlg.destroy()
            if resp != Gtk.ResponseType.OK:
                return

            targets = stack_containers_for(self.active_mode)
            self.toast.set_text(f"Stopping {self.active_mode.title()} stack and switching to {mode.title()}...")

            def worker() -> None:
                subprocess.run(["docker", "stop"] + targets, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                set_preferred_mode(mode)
                GLib.idle_add(lambda: (self.refresh_status(), self.toast.set_text(f"Switched to {mode.title()} Mode."), False)[2])

            threading.Thread(target=worker, daemon=True).start()
            return

        set_preferred_mode(mode)
        self.refresh_status()
        self.toast.set_text(f"Mode set to {mode.title()}.")

    def on_stop_container(self, _btn: Gtk.Button) -> None:
        target_mode = self.active_mode or getattr(self, "stack_mode", None)
        if not target_mode or self._busy:
            return
        targets = stack_containers_for(target_mode)
        self._busy = True
        self.btn_stop.set_sensitive(False)
        self.toast.set_text(f"Stopping {target_mode.title()} workspace & routing containers...")

        def worker() -> None:
            subprocess.run(["docker", "stop"] + targets, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

            def done() -> bool:
                self._busy = False
                self.refresh_status()
                self.toast.set_text(f"Stopped all {target_mode.title()} containers.")
                return False

            GLib.idle_add(done)

        threading.Thread(target=worker, daemon=True).start()


def bring_window_to_front(title_prefix: str) -> None:
    """Bring an existing WSLg window matching title_prefix to foreground on Windows."""
    ps = "/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe"
    if not os.path.exists(ps):
        return
    safe = title_prefix.replace("'", "''")
    cmd = (
        "Add-Type -TypeDefinition 'using System;using System.Runtime.InteropServices;using System.Text;"
        "public class OEFocus{public delegate bool EP(IntPtr h,IntPtr l);"
        "[DllImport(\"user32.dll\")]public static extern bool EnumWindows(EP p,IntPtr l);"
        "[DllImport(\"user32.dll\")]public static extern bool IsWindowVisible(IntPtr h);"
        "[DllImport(\"user32.dll\",CharSet=CharSet.Unicode)]public static extern int GetWindowText(IntPtr h,StringBuilder s,int n);"
        "[DllImport(\"user32.dll\")]public static extern bool SetForegroundWindow(IntPtr h);"
        "[DllImport(\"user32.dll\")]public static extern bool ShowWindow(IntPtr h,int n);"
        "[DllImport(\"user32.dll\")]public static extern bool IsIconic(IntPtr h);"
        "[DllImport(\"user32.dll\")]public static extern void keybd_event(byte bVk,byte bScan,uint dwFlags,UIntPtr dwExtraInfo);"
        "public static IntPtr Find(string p){IntPtr r=IntPtr.Zero;EnumWindows((h,l)=>{"
        "if(!IsWindowVisible(h))return true;var sb=new StringBuilder(256);GetWindowText(h,sb,256);"
        "if(sb.ToString().IndexOf(p,StringComparison.OrdinalIgnoreCase)>=0){r=h;return false;}return true;},IntPtr.Zero);return r;}}';"
        f"$h=[OEFocus]::Find('{safe}');"
        "if($h -ne [IntPtr]::Zero){"
        "[OEFocus]::keybd_event(0x12,0,0,[UIntPtr]::Zero);[OEFocus]::keybd_event(0x12,0,2,[UIntPtr]::Zero);"
        "if([OEFocus]::IsIconic($h)){[OEFocus]::ShowWindow($h,9)|Out-Null};"
        "[OEFocus]::SetForegroundWindow($h)|Out-Null}"
    )
    subprocess.run([ps, "-NoProfile", "-WindowStyle", "Hidden", "-Command", cmd],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _is_container_dashboard_running(container: str) -> bool:
    res = subprocess.run(
        ["docker", "exec", container, "sh", "-c",
         'for p in /proc/[0-9]*; do [ "$(basename "$p")" = "$$" ] && continue; grep -q "/opt/wslg-dashboard/app/[m]ain.py" "$p/cmdline" 2>/dev/null && exit 0; done; exit 1'],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False,
    )
    return res.returncode == 0


def launch_container_dashboard() -> None:
    running = get_running_mode()
    mode = running or get_preferred_mode()
    container = container_for(mode)
    if running != mode:
        script = SCRIPT_DIR / ("Open-Upstream-Docker-App.sh" if mode == "proxy" else "Open-Docker-App.sh")
        subprocess.run(["bash", str(script), "prepare"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        _ensure_matching_netns(mode)
    if _is_container_dashboard_running(container):
        bring_window_to_front("WSLg Dashboard")
        return
    subprocess.run(
        [
            "docker", "exec", "-d",
            "-e", "WAYLAND_DISPLAY=/display/wayland-0",
            "-e", "GTK_IM_MODULE=",
            container, "/usr/local/bin/wslg-dashboard",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )


def main() -> int:
    if len(sys.argv) >= 2 and sys.argv[1] == "--dashboard":
        launch_container_dashboard()
        return 0
    if len(sys.argv) >= 2 and sys.argv[1] == "--attach-terminal":
        attach_terminal_in_place()
        return 0
    if len(sys.argv) >= 3 and sys.argv[1] == "--launch":
        launch_cli_app(sys.argv[2].strip().lower())
        return 0

    demo = "--demo" in sys.argv[1:]
    if not demo:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        lock_file = open(CONFIG_DIR / "one-exit.lock", "w", encoding="utf-8")
        try:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            bring_window_to_front("One Exit")
            return 0

    GLib.set_prgname("one-exit")
    GLib.set_application_name("One Exit")
    win = OneExitStatusWindow(demo=demo)
    icon_svg = WORKBENCH_ROOT / "assets" / "one-exit.svg"
    if icon_svg.is_file():
        try:
            win.set_icon_from_file(str(icon_svg))
        except Exception:
            pass
    win.connect("destroy", Gtk.main_quit)
    win.show_all()
    Gtk.main()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
