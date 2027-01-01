<div align="center">

# Claude One Exit

Run Claude Desktop, Claude Code, and Firefox in an isolated WSLg + Docker workbench where every packet leaves through one verified Tailscale exit node — with Direct and Upstream Proxy modes sharing one persistent profile.

[![Docker](https://img.shields.io/badge/Docker-Compose-2496ed?style=flat-square)](#)
[![Tailscale](https://img.shields.io/badge/Network-Single%20Exit%20Node-34d399?style=flat-square)](#)
[![WSLg](https://img.shields.io/badge/Display-Native%20Wayland-a78bfa?style=flat-square)](#)
[![License: MITNC-1.1](https://img.shields.io/badge/License-MITNC--1.1-red?style=flat-square)](LICENSE)

English | [简体中文](README.zh-CN.md)

<br/>

![Claude One Exit Architecture](assets/architecture.svg)

<br/>

<img src="assets/screenshot.png" alt="One Exit Status & Mode Control Panel" width="460" />

</div>

---

## Features

One Exit includes the [Better Weston](https://github.com/PhilosopherSM/better-weston) 0.1.0 runtime for WSLg startup and display diagnostics. Open **About One Exit** or run `one-exit --display-status` after package installation. Setup does not replace the WSLg system image or Windows IME plugin. **WSLg Dashboard is optional and defaults to Yes.** Press Enter to accept, or use `bash setup.sh --without-dashboard` for a CLI-only workspace. `--with-dashboard` makes a failed Dashboard install a setup error.

- **Fail-closed single-exit routing** — Default `OUTPUT DROP` firewall, cgroup-scoped gateway exception, IPv6 disabled, and RFC1918/LAN egress blocked. Supports **Direct** and **Upstream Proxy ([Mihomo](https://github.com/MetaCubeX/mihomo))** modes with `MATCH,REJECT`, `dns.enable: false`, host-resolved IPv4 endpoints, built-in subscription & node latency picker, and 3-node automatic failover (`max-failed-times: 2`).
- **[T3 Code](https://github.com/pingdotgg/t3code) hybrid multi-agent bridge** — Run **Codex** and **OpenCode** natively on Windows while routing **only Claude Code** through the fail-closed Docker Tailscale exit inside the **same T3 Code thread** for seamless mid-thread model switching, with zero Linux GUI required.
- **Shared persistent workspace & audio** — Direct and Upstream Proxy mount the same persistent volumes (Claude sessions, browser profile, workspace) guarded by a `flock` mutex, with WSLg PulseAudio speaker + microphone passthrough (`/mnt/wslg/PulseServer`) and your host folder mapped at `/export`.
- **Kernel-enforced GUI privilege boundary** — GUI apps (Claude Desktop, Firefox) run under `setpriv --no-new-privs`, blocking setuid escalation at the kernel level while keeping password-gated `sudo` available in container terminals.

---

## Setup Guide

### Prerequisites
- Windows 11 with **WSL2 Ubuntu (WSLg)** and **Docker Desktop** (enable Ubuntu under *Settings → Resources → WSL integration*).
- A **Tailscale account** and one remote device (VPS, Apple TV, or home server) acting as your Exit Node.

### Install via APT *(Recommended, in Ubuntu WSL)*
```bash
echo "deb [trusted=yes] https://philosophersm.github.io/claude-one-exit stable main" | sudo tee /etc/apt/sources.list.d/claude-one-exit.list
sudo apt update && sudo apt install -y claude-one-exit
```
After configuring your exit node, run `claude-one-exit-setup` as your regular WSL user. Packaged installations maintain a private working copy at `${XDG_DATA_HOME:-$HOME/.local/share}/claude-one-exit/workbench`. Package upgrades refresh shipped files and retain local settings. Source checkouts continue to use their own directory. The internal Mihomo HTTP listener uses port `7890`; the Windows system proxy is independent.
*(Or download `claude-one-exit.deb` from [Releases](https://github.com/PhilosopherSM/claude-one-exit/releases), or `git clone` this repository directly.)*

### Step 1: Prepare Your Tailscale Exit Node
1. On your exit machine, advertise it as an exit node:
   ```bash
   tailscale up --advertise-exit-node
   ```
2. Open the **Tailscale Admin Console** → approve *Use as exit node* for that machine → copy its Tailscale IPv4 address (e.g. `100.x.y.z`).

### Step 2: Guided Configuration & Direct Mode (Ubuntu WSL)
1. **Run the interactive setup wizard** *(in Ubuntu WSL)* to set your container timezone, locale, export folder, and optional exit node IP (match your timezone to your Tailscale exit node region; defaults to `America/New_York` + `en_US.UTF-8` if skipped):
   ```bash
   python3 scripts/configure.py
   ```
   *(Or run `python3 scripts/configure.py --defaults` to accept the safe `America/New_York` default immediately.)*
2. Run `bash setup.sh` in **Ubuntu WSL** (or double-click `Setup.cmd` on Windows).
3. Follow the prompt to sign in to Tailscale inside the gateway container and paste your Exit Node IPv4 (`100.x.y.z`).
4. `setup.sh` builds the app image, initializes the persistent volumes, and saves your local settings to `direct/exit-node.local` and `direct/export-dir.local`.

### Step 3: Set Up Upstream Proxy Mode with Mihomo *(Optional, for restricted networks)*
Use this when Tailscale cannot connect directly. Mihomo only transports Tailscale's encrypted tunnel (zero plaintext visibility).

1. **Generate Mihomo config** *(in Windows PowerShell)* from your local Clash/Mihomo YAML subscription:
   ```powershell
   pip install pyyaml
   python upstream-proxy\generate-upstream.py --profile C:\path\to\your-subscription.yaml
   ```
   *(Or manually copy `upstream-proxy/.env.example` → `.env` and `upstream-proxy/upstream.example.yaml` → `upstream.local.yaml` with a single IPv4 node.)*
2. **Share your persistent volumes** by copying [`upstream-proxy/desktop.example.yaml`](upstream-proxy/desktop.example.yaml) to `upstream-proxy/desktop.local.yaml` (edit `TZ` or `/export` path if needed).
3. **Authorize Tailscale via the proxy gateway once** *(in Ubuntu WSL)*:
   ```bash
   cd upstream-proxy
   docker compose up -d --wait tailscale
   docker compose exec tailscale tailscale up --accept-dns=false
   docker compose exec tailscale tailscale set --exit-node=<EXIT_NODE_100_IP>
   printf '%s\n' '<EXIT_NODE_100_IP>' > exit-node.local
   ```
4. **Verify your exit IP** *(in Ubuntu WSL)* before launching apps:
   ```bash
   docker compose --profile verify up -d --wait probe
   docker compose exec probe curl -4 -fsS https://api.ipify.org
   ```

### Step 4: Connect Your Coding Client — T3 Code (CLI) or WSLg Dashboard (GUI)

Choose how you want to drive your isolated container (or use both):

#### Option A: [T3 Code](https://github.com/pingdotgg/t3code) *(Recommended for multi-agent coding — no Linux GUI needed)*
Switch between **Codex**, **OpenCode** (running natively on Windows), and **Claude** (routed strictly through the Docker Tailscale single-exit) inside the **same T3 Code thread**:
1. Build the native Windows bridge `.exe` *(in Windows PowerShell — compiles locally via Windows's built-in C# compiler, zero prebuilt binaries)*:
   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\Build-T3-Claude-Bridge.ps1
   ```
   *(Or simply click **Build / Copy Path** next to **T3 Code Bridge** inside the **One Exit** panel.)*
2. Keep **WSL backend = Off** in T3 Code.
3. In **T3 Code → Settings → Providers → Claude → Binary path**, paste:
   ```text
   %LOCALAPPDATA%\ClaudeOneExit\bin\claude-one-exit-bridge.exe
   ```
4. Open any project under your shared Export Folder (e.g. `D:\DockerCopy`). The bridge (`scripts/t3-claude-bridge.py`) maps host paths to `/export/...`, syncs temporary `--settings` files, auto-locates the container's `claude` CLI, and streams stdio directly over `docker.exe` with zero firewall changes.

**Resuming after idle:** T3 Code 0.1.18 checks for a local conversation before launching Claude with `--resume`. The bridge writes only the type, session UUID and message UUID of a verified Docker SDK record under `%USERPROFILE%\.claude\projects\-one-exit-t3` (or the configured `CLAUDE_CONFIG_DIR`). The index is not a transcript backup. Resume requires the original Docker volume. Switching providers can still trigger a context handoff. To index an existing session, run the bridge with `--bridge-index-session <session-uuid>` while the workspace is running.

**Optional Desktop Code history:** Create the empty file `%LOCALAPPDATA%\ClaudeOneExit\desktop-history.enabled` before starting a workspace to enable `scripts/t3_history.py`. It copies visible user and assistant text, titles and identifiers from Desktop Code projects under `/export` to `%USERPROFILE%\.claude\projects\-one-exit-desktop` (or the configured Claude home). This creates local plaintext copies, including any secrets typed in chat. Tool output, thinking blocks and attachments are excluded. The helper checks for changes every 12 seconds until the container stops. Deleting the marker disables future starts; existing copies remain. In T3 Code, use **Settings → Projects → Open** to scan and import. T3 0.1.18 imports recent sessions and displays at most 200 messages per thread. The Docker volume remains authoritative for resume.

#### Option B: Windows Start Menu & [WSLg Dashboard](https://github.com/PhilosopherSM/wslg-dashboard) *(When you need Linux GUI apps like Claude Desktop or Firefox)*
1. **Install Windows Start Menu shortcuts** *(in Windows PowerShell)* to render `.ico` files from project SVGs and create **One Exit**, **Claude (Docker)**, **Firefox (Docker)**, and **Terminal (Docker)**:
   ```powershell
   powershell -ExecutionPolicy Bypass -File gnome-wslg\Install-Docker-StartMenu.ps1
   ```
2. **Register Windows 11 taskbar icons** *(in Ubuntu WSL)* for crisp 256×256 icons and automatic container icon sync:
   ```bash
   sudo bash scripts/register-wslg-icons.sh
   ```
3. **Install [WSLg Dashboard](https://github.com/PhilosopherSM/wslg-dashboard)** *(in Ubuntu WSL — Recommended for GUI apps)*:
   ```bash
   echo "deb [trusted=yes] https://philosophersm.github.io/wslg-dashboard stable main" | sudo tee /etc/apt/sources.list.d/wslg-dashboard.list
   sudo apt update && sudo apt install -y wslg-dashboard
   ```
   WSLg Dashboard runs on the WSL host (containers never mount `docker.sock`), auto-discovers your running `DOCKER · Workspace` container alongside `HOST · Ubuntu`, and lets you launch every GUI app with one click.

---

## Two Network Modes

| Mode | Path | When to use |
| :--- | :--- | :--- |
| **Direct** | `App Container → Tailscale → Exit Node → Internet` | Lowest latency on networks that can reach Tailscale directly. |
| **Upstream Proxy** | `App Container → Tailscale (tun) → [via Mihomo proxy] → Exit Node → Internet` | Networks where Tailscale cannot connect directly. Mihomo only transports Tailscale's encrypted tunnel (zero plaintext visibility). Configure subscriptions & nodes right inside **One Exit → Subscription → Manage** (or run `python upstream-proxy/generate-upstream.py --profile <path.yaml>`). |

---

<details>
<summary><strong>More Details: Customization, WSLg Polish & Verification</strong></summary>

### Local Customization (`workbench.local.toml`)
Copy [`workbench.example.toml`](workbench.example.toml) to `workbench.local.toml` to customize extra APT/npm packages, timezone, locale, or shared host mounts. Run `python3 profile.py --list` to inspect active settings.

### WSLg Display & Input Enhancements ([`docs/display.md`](docs/display.md))
- **Mixed-DPI displays** — WSLg can enlarge a 1× surface at 125% or 150%, softening text. On the tested Weston build, disabling fractional scaling and enabling `ROUNDUP` maps 125% to 1× and 150% or 175% to 2×. This changes window sizes across WSLg. See [display settings](docs/display.md).
- **HiDPI pointer hotspot fix** (`patches/weston-hotspot.patch`) — Eliminates 200% scaling click offset in Weston.
- **Taskbar icon matching** (`patches/weston-taskbar-app-id.patch`) — Preserves full Wayland `app_id` for native Windows taskbar icons.
- **Windows IME (`WSLDVCPlugin`)** — The deployed patch handles standalone Chinese punctuation. Better Weston's general dictation patch has been tested in isolation and still needs end-to-end validation in Claude.
- **Screenshot clipboard bridge** (`gnome-wslg/Bridge-Claude-Screenshot.ps1`) — The legacy launcher starts this BMP-to-PNG helper. Current One Exit and Dashboard launch paths do not start it automatically.

### Documentation & Automated Tests
- Setup & upgrade notes: [`docs/setup.md`](docs/setup.md)
- Display, IME & Weston patches: [`docs/display.md`](docs/display.md)
- Security & engineering standards: [`docs/standards.md`](docs/standards.md)
- Upstream Proxy mode guide: [`upstream-proxy/README.md`](upstream-proxy/README.md)

```bash
# Run automated unit, config, and script checks
python3 -m unittest discover -s tests -v
```

</details>
