"""Upstream Subscription & Node Selector panel (and optional Dialog wrapper) for One Exit.

Runs strictly on the WSL host. Downloads Clash/Mihomo YAML subscriptions or reads
local YAML profiles, probes TCP latency on the host, lets the user pick Auto (fastest 3)
or Manual (1-3 nodes), and writes the fail-closed Mihomo configs via generate-upstream.py.
All proxy protocol handling is delegated directly to Mihomo.
"""

from __future__ import annotations

import importlib.util
import json
import os
import pathlib
import subprocess
import threading
from typing import Any, Callable

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk, Pango


def _load_generator(workbench_root: pathlib.Path):
    gen_path = workbench_root / "upstream-proxy" / "generate-upstream.py"
    spec = importlib.util.spec_from_file_location("one_exit_generate_upstream", gen_path)
    if not spec or not spec.loader:
        raise RuntimeError(f"Cannot load {gen_path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _pick_windows_yaml() -> str | None:
    """Open native Windows file picker for .yaml/.yml subscription files and return WSL path."""
    ps = "/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe"
    if not os.path.exists(ps):
        return None
    ps_script = (
        "Add-Type -AssemblyName System.Windows.Forms;"
        "$f = New-Object System.Windows.Forms.Form;"
        "$f.TopMost = $true; $f.StartPosition = 'CenterScreen';"
        "$d = New-Object System.Windows.Forms.OpenFileDialog;"
        "$d.Title = 'Select Clash / Mihomo Subscription YAML';"
        "$d.Filter = 'YAML files (*.yaml;*.yml)|*.yaml;*.yml|All files (*.*)|*.*';"
        "if ($d.ShowDialog($f) -eq [System.Windows.Forms.DialogResult]::OK) { Write-Output $d.FileName }"
    )
    res = subprocess.run([ps, "-NoProfile", "-STA", "-Command", ps_script], capture_output=True, text=True, check=False)
    win_chosen = (res.stdout or "").strip()
    if not win_chosen:
        return None
    try:
        return subprocess.check_output(["wslpath", "-u", win_chosen], text=True, timeout=2).strip()
    except Exception:
        return None


def _normalize_source_path(raw: str) -> str:
    raw = raw.strip().strip('"').strip("'")
    if raw.startswith("http://") or raw.startswith("https://"):
        return raw
    if len(raw) >= 3 and raw[1] == ":" and raw[2] in ("\\", "/"):
        try:
            return subprocess.check_output(["wslpath", "-u", raw], text=True, timeout=2).strip()
        except Exception:
            return raw
    return os.path.expanduser(raw)


class NodesPanel(Gtk.Box):
    """Embeddable host-side subscription downloader & node selector for One Exit."""

    def __init__(
        self,
        parent_window: Gtk.Window,
        workbench_root: pathlib.Path,
        config_dir: pathlib.Path,
        on_applied: Callable[[list[dict[str, Any]]], None],
    ) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.parent_window = parent_window
        self.workbench_root = workbench_root
        self.upstream_dir = workbench_root / "upstream-proxy"
        self.config_dir = config_dir
        self.sub_cfg_file = config_dir / "subscription.json"
        self.on_applied = on_applied
        self.gen = _load_generator(workbench_root)

        self.candidates: list[dict[str, Any]] = []
        self.latencies: dict[tuple[str, int], int | None] = {}
        self.selected_order: list[str] = []
        self.mode: str = "auto"
        self._busy = False
        self._row_checks: dict[str, Gtk.CheckButton] = {}
        self._loaded_profile: pathlib.Path | None = None
        self._initialized = False

        saved = self._load_saved_prefs()
        self.mode = saved.get("mode", "auto") if saved.get("mode") in ("auto", "manual") else "auto"
        self.selected_order = list(saved.get("selected_nodes") or [])[:3]

        # 1. Subscription source bar
        src_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.entry_source = Gtk.Entry()
        self.entry_source.set_width_chars(24)
        self.entry_source.set_placeholder_text("Subscription URL (https://...) or local YAML")
        self.entry_source.set_hexpand(True)
        self._initial_src = saved.get("source", "")
        if not self._initial_src and (self.upstream_dir / "subscription.local.yaml").is_file():
            self._initial_src = str(self.upstream_dir / "subscription.local.yaml")
        if self._initial_src:
            self.entry_source.set_text(self._initial_src)
        self.entry_source.connect("activate", lambda _: self.on_fetch_clicked(None))
        src_row.pack_start(self.entry_source, True, True, 0)

        self.btn_browse = Gtk.Button(label="Browse")
        self.btn_browse.get_style_context().add_class("pill-btn")
        self.btn_browse.set_tooltip_text("Pick a local Clash/Mihomo YAML file")
        self.btn_browse.connect("clicked", self.on_browse_clicked)
        src_row.pack_start(self.btn_browse, False, False, 0)

        self.btn_fetch = Gtk.Button(label="Fetch")
        self.btn_fetch.get_style_context().add_class("pill-btn")
        self.btn_fetch.set_tooltip_text("Download subscription URL (or load local YAML) and parse TCP nodes")
        self.btn_fetch.connect("clicked", self.on_fetch_clicked)
        src_row.pack_start(self.btn_fetch, False, False, 0)
        self.pack_start(src_row, False, False, 0)

        # 2. Mode & search toolbar
        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)

        self.radio_auto = Gtk.RadioButton.new_with_label_from_widget(None, "Auto (Fastest 3)")
        self.radio_manual = Gtk.RadioButton.new_with_label_from_widget(self.radio_auto, "Manual (1–3)")
        if self.mode == "manual":
            self.radio_manual.set_active(True)
        else:
            self.radio_auto.set_active(True)
        self.radio_auto.connect("toggled", self.on_mode_toggled)
        self.radio_manual.connect("toggled", self.on_mode_toggled)
        bar.pack_start(self.radio_auto, False, False, 0)
        bar.pack_start(self.radio_manual, False, False, 0)

        self.search_entry = Gtk.SearchEntry()
        self.search_entry.set_width_chars(12)
        self.search_entry.set_placeholder_text("Filter...")
        self.search_entry.connect("search-changed", lambda _: self._rebuild_list())
        bar.pack_start(self.search_entry, True, True, 0)

        self.btn_ping = Gtk.Button(label="Ping")
        self.btn_ping.get_style_context().add_class("pill-btn")
        self.btn_ping.set_tooltip_text("Measure TCP handshake RTT from host and sort fastest first")
        self.btn_ping.connect("clicked", self.on_test_latency)
        bar.pack_end(self.btn_ping, False, False, 0)
        self.pack_start(bar, False, False, 0)

        # 3. Node list
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_shadow_type(Gtk.ShadowType.IN)
        scroll.set_vexpand(True)
        scroll.set_min_content_height(210)
        self.listbox = Gtk.ListBox()
        self.listbox.set_selection_mode(Gtk.SelectionMode.NONE)
        scroll.add(self.listbox)
        self.pack_start(scroll, True, True, 0)

        # 4. Status & Apply footer
        footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.status_lbl = Gtk.Label(label="Enter a subscription URL or YAML file, then click Fetch.", xalign=0)
        self.status_lbl.set_ellipsize(Pango.EllipsizeMode.END)
        self.status_lbl.get_style_context().add_class("toast-label")
        footer.pack_start(self.status_lbl, True, True, 0)

        self.btn_apply = Gtk.Button(label="Apply & Reload")
        self.btn_apply.get_style_context().add_class("start-btn")
        self.btn_apply.set_sensitive(False)
        self.btn_apply.connect("clicked", self.on_apply_clicked)
        footer.pack_end(self.btn_apply, False, False, 0)
        self.pack_start(footer, False, False, 0)

    def ensure_loaded(self) -> None:
        """Lazy-load cached local subscription (or active provider fallback) on open."""
        if self._initialized:
            return
        self._initialized = True
        cached = self.upstream_dir / "subscription.local.yaml"
        if cached.is_file():
            self._load_local_async(cached)
            return
        if self._initial_src and not (self._initial_src.startswith("http://") or self._initial_src.startswith("https://")):
            p = pathlib.Path(_normalize_source_path(self._initial_src))
            if p.is_file():
                self._load_local_async(p)
                return
        # Fallback: show currently active failover nodes so the list is never blank
        active_provider = self.upstream_dir / "generated-provider.local.yaml"
        if active_provider.is_file():
            self._load_local_async(active_provider)

    def _load_saved_prefs(self) -> dict[str, Any]:
        if self.sub_cfg_file.is_file():
            try:
                return json.loads(self.sub_cfg_file.read_text(encoding="utf-8"))
            except Exception:
                return {}
        return {}

    def _save_prefs(self) -> None:
        self.config_dir.mkdir(parents=True, exist_ok=True)
        payload = {
            "source": self.entry_source.get_text().strip(),
            "mode": self.mode,
            "selected_nodes": self.selected_order[:3],
        }
        self.sub_cfg_file.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def _set_busy(self, busy: bool, msg: str | None = None) -> None:
        self._busy = busy
        for w in (self.btn_browse, self.btn_fetch, self.btn_ping, self.radio_auto, self.radio_manual):
            w.set_sensitive(not busy)
        self.btn_apply.set_sensitive((not busy) and bool(self.candidates))
        if msg is not None:
            self.status_lbl.set_text(msg)

    def on_browse_clicked(self, _btn: Gtk.Button) -> None:
        if os.path.exists("/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe"):
            self._set_busy(True, "Waiting for Windows file picker...")

            def worker() -> None:
                chosen = _pick_windows_yaml()

                def finish() -> bool:
                    self._set_busy(False)
                    if chosen:
                        self.entry_source.set_text(chosen)
                        self._load_local_async(pathlib.Path(chosen))
                    else:
                        self.status_lbl.set_text("File selection cancelled.")
                    return False

                GLib.idle_add(finish)

            threading.Thread(target=worker, daemon=True).start()
            return

        dlg = Gtk.FileChooserDialog(
            title="Select Clash / Mihomo YAML Subscription",
            transient_for=self.parent_window,
            action=Gtk.FileChooserAction.OPEN,
        )
        dlg.add_buttons(Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL, "Open", Gtk.ResponseType.OK)
        flt = Gtk.FileFilter()
        flt.set_name("YAML files (*.yaml, *.yml)")
        flt.add_pattern("*.yaml")
        flt.add_pattern("*.yml")
        dlg.add_filter(flt)
        resp = dlg.run()
        chosen = dlg.get_filename() if resp == Gtk.ResponseType.OK else None
        dlg.destroy()
        if chosen:
            self.entry_source.set_text(chosen)
            self._load_local_async(pathlib.Path(chosen))

    def on_fetch_clicked(self, _btn: Gtk.Button | None) -> None:
        if self._busy:
            return
        raw = self.entry_source.get_text().strip()
        if not raw:
            self.status_lbl.set_text("Please enter a subscription URL or select a local YAML file.")
            return
        norm = _normalize_source_path(raw)
        if norm.startswith("http://") or norm.startswith("https://"):
            self._set_busy(True, "Downloading subscription & resolving TCP nodes...")

            def worker() -> None:
                try:
                    dest = self.upstream_dir / "subscription.local.yaml"
                    self.gen.fetch_subscription(norm, dest)
                    cands, fails = self.gen.load_candidates_from_profile(dest)
                    GLib.idle_add(self._on_nodes_loaded, dest, cands, fails, None)
                except Exception as exc:
                    GLib.idle_add(self._on_nodes_loaded, None, [], [], str(exc))

            threading.Thread(target=worker, daemon=True).start()
        else:
            p = pathlib.Path(norm)
            if not p.is_file():
                self.status_lbl.set_text(f"File not found: {p}")
                return
            self._load_local_async(p)

    def _load_local_async(self, profile_path: pathlib.Path) -> None:
        self._set_busy(True, f"Parsing {profile_path.name} & resolving hostnames...")

        def worker() -> None:
            try:
                cands, fails = self.gen.load_candidates_from_profile(profile_path)
                GLib.idle_add(self._on_nodes_loaded, profile_path, cands, fails, None)
            except Exception as exc:
                GLib.idle_add(self._on_nodes_loaded, None, [], [], str(exc))

        threading.Thread(target=worker, daemon=True).start()

    def _on_nodes_loaded(
        self,
        profile_path: pathlib.Path | None,
        cands: list[dict[str, Any]],
        fails: list[str],
        err: str | None,
    ) -> bool:
        if err:
            self._set_busy(False, f"Error: {err}")
            return False
        self._loaded_profile = profile_path
        self.candidates = cands
        self.latencies = {}
        valid_names = {c.get("_orig_name", c["name"]) for c in cands}
        self.selected_order = [n for n in self.selected_order if n in valid_names][:3]
        protos = sorted({c.get("type", "?") for c in cands})
        if cands:
            msg = f"Loaded {len(cands)} TCP node(s) ({', '.join(protos)})."
            if fails:
                msg += f" Skipped {len(fails)} unresolved."
        else:
            msg = "No usable public IPv4 TCP nodes found in this subscription."
        self._rebuild_list()
        self._set_busy(False, msg)
        return False

    def on_mode_toggled(self, _btn: Gtk.RadioButton) -> None:
        self.mode = "manual" if self.radio_manual.get_active() else "auto"
        self._rebuild_list()
        if self.mode == "manual":
            self.status_lbl.set_text(f"Manual mode: select 1–3 nodes ({len(self.selected_order)}/3 selected).")
        else:
            self.status_lbl.set_text("Auto mode: automatically selects the fastest 3 distinct TCP nodes.")

    def on_test_latency(self, _btn: Gtk.Button) -> None:
        if self._busy or not self.candidates:
            return
        self._set_busy(True, f"Testing TCP latency for {len(self.candidates)} nodes...")

        def worker() -> None:
            lats = self.gen.probe_candidates(self.candidates, timeout=2.0)

            def finish() -> bool:
                self.latencies = lats
                self.candidates.sort(
                    key=lambda item: (
                        lats.get((str(item["server"]), int(item["port"]))) is None,
                        lats.get((str(item["server"]), int(item["port"]))) or 999999,
                    )
                )
                ok_cnt = sum(1 for v in lats.values() if v is not None)
                self._rebuild_list()
                self._set_busy(False, f"Latency test done: {ok_cnt}/{len(lats)} reachable.")
                return False

            GLib.idle_add(finish)

        threading.Thread(target=worker, daemon=True).start()

    def _on_check_toggled(self, chk: Gtk.CheckButton, node_name: str) -> None:
        if chk.get_active():
            if node_name not in self.selected_order:
                if len(self.selected_order) >= 3:
                    chk.set_active(False)
                    self.status_lbl.set_text("Maximum 3 failover nodes allowed. Uncheck one first.")
                    return
                self.selected_order.append(node_name)
        else:
            if node_name in self.selected_order:
                self.selected_order.remove(node_name)
        self.status_lbl.set_text(f"Manual mode: {len(self.selected_order)}/3 node(s) selected.")

    def _rebuild_list(self) -> None:
        for child in self.listbox.get_children():
            self.listbox.remove(child)
        self._row_checks.clear()

        query = self.search_entry.get_text().strip().lower()
        manual = self.mode == "manual"

        for idx, item in enumerate(self.candidates):
            name = item.get("_orig_name", item["name"])
            proto = str(item.get("type", "")).upper()
            if query and query not in name.lower() and query not in proto.lower():
                continue

            row = Gtk.ListBoxRow()
            hbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            hbox.set_border_width(6)

            chk = Gtk.CheckButton()
            chk.set_sensitive(manual)
            if manual:
                chk.set_active(name in self.selected_order)
                chk.connect("toggled", self._on_check_toggled, name)
            else:
                chk.set_active(idx < 3)
            self._row_checks[name] = chk
            hbox.pack_start(chk, False, False, 0)

            lbl_name = Gtk.Label(label=name, xalign=0)
            lbl_name.set_ellipsize(Pango.EllipsizeMode.END)
            lbl_name.set_hexpand(True)
            lbl_name.get_style_context().add_class("row-val")
            hbox.pack_start(lbl_name, True, True, 0)

            lbl_proto = Gtk.Label(label=proto)
            lbl_proto.get_style_context().add_class("muted-val")
            hbox.pack_start(lbl_proto, False, False, 4)

            ep = (str(item["server"]), int(item["port"]))
            if ep in self.latencies:
                ms = self.latencies[ep]
                if ms is None:
                    lbl_ms = Gtk.Label(label="Timeout")
                    lbl_ms.get_style_context().add_class("warn-val")
                else:
                    lbl_ms = Gtk.Label(label=f"{ms} ms")
                    lbl_ms.get_style_context().add_class("ok-val" if ms < 250 else "row-key")
            else:
                lbl_ms = Gtk.Label(label="—")
                lbl_ms.get_style_context().add_class("muted-val")
            lbl_ms.set_width_chars(8)
            lbl_ms.set_xalign(1.0)
            hbox.pack_end(lbl_ms, False, False, 0)

            row.add(hbox)
            self.listbox.add(row)

        self.listbox.show_all()

    def on_apply_clicked(self, _btn: Gtk.Button) -> None:
        if self._busy or not self.candidates or not self._loaded_profile:
            return
        if self.mode == "manual" and not self.selected_order:
            self.status_lbl.set_text("Select at least 1 node in Manual mode, or switch to Auto.")
            return

        self._save_prefs()
        auto_fastest = (self.mode == "auto") and not bool(self.latencies)
        selected = self.selected_order[:3] if self.mode == "manual" else None
        self._set_busy(True, "Applying config..." if not auto_fastest else "Probing fastest 3 nodes & applying...")

        def worker() -> None:
            try:
                pool = self.gen.generate_configs(
                    profile_path=self._loaded_profile,
                    out_dir=self.upstream_dir,
                    count=3,
                    selected_names=selected,
                    auto_fastest=auto_fastest,
                    candidates_override=self.candidates,
                )

                def finish() -> bool:
                    self._set_busy(False, f"Configured {len(pool)} failover node(s).")
                    self.on_applied(pool)
                    return False

                GLib.idle_add(finish)
            except Exception as exc:
                GLib.idle_add(self._set_busy, False, f"Failed: {exc}")

        threading.Thread(target=worker, daemon=True).start()


class UpstreamDialog(Gtk.Window):
    """Independent top-level window for managing subscription & proxy relay nodes."""

    def __init__(
        self,
        parent: Gtk.Window,
        workbench_root: pathlib.Path,
        config_dir: pathlib.Path,
        on_applied: Callable[[list[dict[str, Any]]], None],
    ) -> None:
        super().__init__(title="Upstream Subscription & Nodes")
        scale = getattr(parent, "ui_scale", 1.0)
        self.set_default_size(round(680 * scale), round(480 * scale))
        self.set_resizable(True)
        self.set_position(Gtk.WindowPosition.CENTER)

        hb = Gtk.HeaderBar()
        hb.set_show_close_button(True)
        hb.set_title("Upstream Subscription & Nodes")
        hb.set_subtitle("One Exit")
        self.set_titlebar(hb)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        box.set_border_width(16)
        self.panel = NodesPanel(
            self,
            workbench_root,
            config_dir,
            lambda pool: (on_applied(pool), self.close()),
        )
        box.pack_start(self.panel, True, True, 0)
        self.add(box)
        self.show_all()
        self.panel.ensure_loaded()
