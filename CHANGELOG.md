# Changelog

## v0.2.2 (2027-01-02)

- **Setup:** Press Enter to install the recommended WSLg Dashboard, or select No / pass `--without-dashboard` for a smaller install. An existing launcher is reused. An optional download failure does not invalidate an otherwise successful workspace setup.
- **Display:** Better Weston startup checks run before GTK initializes. About shows the graphics transport and configured refresh rate. `one-exit --display-status` also works without a GUI. This release leaves the system image and input plugin untouched.
- **T3 Code:** Windows can discover the ID of a persisted SDK session after the provider goes idle. Optional history discovery exports visible Desktop Code messages to a private local directory. Read the privacy and retention notes in the README before enabling it.
- **Proxy:** Recheck the configured exit, network namespace and all five shared volumes on warm launches. Reopening the node selector prefers the selected local file over a stale cached subscription.
- **Packaging:** The Debian package uses tracked source files and runs from a per-user workbench. Existing source checkouts keep their original settings. Do not switch a live Docker workspace between two installations.

### Verification limits

Native session discovery and resume options were checked offline. A live paid turn, an upgrade on a fresh Windows machine and a production TSF plugin change are outside this release's verification.

## v0.2.1 (2026-12-31)

### Highlights
- **Debian/Ubuntu `.deb` Packaging & APT Repository**: Added `scripts/build-deb.sh` and automated GitHub Actions APT publishing (`.github/workflows/release.yml`) so users can install and update `claude-one-exit` directly via `apt` (`one-exit` + `claude-one-exit-setup` commands, desktop entry, and 256×256 WSLg icon).
- **Release Assets**: Every `v*` GitHub Release now includes downloadable `claude-one-exit.deb` and `claude-one-exit_<version>_all.deb` packages alongside full release notes.

## v0.2.0 (2026-12-31)

### Highlights
- **T3 Code Hybrid Multi-Agent Bridge**: Run **Codex** and **OpenCode** natively on Windows while routing **only Claude Code** through the fail-closed Docker Tailscale single-exit inside the **same T3 Code thread** (`scripts/t3-claude-bridge.py` + native Win32 `.exe` builder `scripts/Build-T3-Claude-Bridge.ps1`). Zero firewall changes, automatic `D:\DockerCopy` ↔ `/export` path mapping, inline JSON `--settings` passthrough, and automatic container `claude` binary discovery.
- **Built-In Subscription & Node Selector (`One Exit → Subscription → Manage`)**: Download Clash/Mihomo subscription URLs or pick local YAML profiles directly on the WSL host, concurrently probe TCP latency, choose **Auto (Fastest 3)** or **Manual (1–3 nodes)**, and hot-reload Mihomo without touching the workspace container. Expanded Mihomo TCP protocol passthrough (`trojan`, `mieru`, `ss`, `ssr`, `vmess`, `vless`, `anytls`, `http`, `socks5`, `snell`) while filtering out info-only subscription entries.
- **Redesigned `One Exit` Control Panel**:
  - Cleaner 6-row card (`Workspace`, `Tailscale Exit`, `Proxy Relay`, `Subscription`, `Export Folder`, `T3 Code Bridge`) with aligned per-row privacy eye toggles (`Online ✓` / `Hidden` by default).
  - Removed headerbar subtitle; added quick-launch **WSLg Dashboard** icon button (auto-shown when `wslg-dashboard` is installed) and a `☰` dropdown menu with **About One Exit** (GitHub homepage + **Acknowledgements & Related Projects** for T3 Code, Mihomo, Tailscale, and WSLg Dashboard).
  - Converted `Upstream Subscription & Nodes` to an independent top-level `Gtk.Window` for proper taskbar grouping and window stacking; fixed vertical resize layout distribution.
- **Performance & Display Polish**:
  - Added sub-second warm fast-path in `gnome-wslg/Open-Upstream-Docker-App.sh` (launches `Firefox (Docker)` / `Claude (Docker)` in `< 0.5s` when the stack is already running and verified fail-closed).
  - Fixed cold-start `grep` exit under `pipefail` and reused existing generated configs when `CLAUDE_ONE_EXIT_PROFILE` is unset.
  - Set `XCURSOR_SIZE=32` and `rgba=none` in container fontconfig to prevent subpixel fringing on fractional-DPI monitors, and documented the `WESTON_RDP_FRACTIONAL_HI_DPI_SCALING_ROUNDUP=true` `.wslgconfig` solution for `125% / 150% / 175%` displays.
  - Updated Step 4 in bilingual READMEs to cover both **T3 Code (CLI, recommended)** and **WSLg Dashboard (GUI)**.

## v0.1.0 (2026-12-30)
- Initial public release of Claude One Exit with Direct + Mihomo Upstream Proxy modes, 3-node failover (`max-failed-times: 2`), `One Exit` GTK3 control panel, Weston directory-mount crash resilience, bidirectional PulseAudio audio/microphone passthrough, and `MITNC-1.1` license.
