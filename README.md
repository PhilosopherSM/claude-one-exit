# Claude One Exit

**English** · [简体中文](README.zh-CN.md)

Run Claude Desktop, Claude Code and Firefox in Docker on Windows. Each app opens in its own WSLg window. Share a project folder in place, edit it from Windows, and run commands against those same files in Linux.

The apps share a Tailscale gateway. Choose one exit node to keep a consistent public IP as you move between networks where [Claude is supported](https://www.anthropic.com/legal/supported-regions).

## Choose your connection

| Your network | Start here |
| --- | --- |
| Tailscale can connect directly | [Direct edition](direct/README.md). Follow the steps below. |
| Tailscale needs an upstream proxy | [Proxy edition](upstream-proxy/README.md). Configure Mihomo first. This edition is experimental. |

“Direct” describes how Tailscale reaches the network. Tailscale may still use a relay to reach your exit node.

## First run

1. Install Docker Desktop with Linux containers and WSL 2 Ubuntu 24.04 named `Ubuntu`. Enable WSL integration for Ubuntu in Docker Desktop. Have an approved Tailscale exit node ready.
2. Clone or extract this repository into a permanent Windows folder. The shortcuts use that location.
3. Optional: copy [workbench.example.toml](workbench.example.toml) to `workbench.local.toml` to customize apps, folders, time zone and language. Defaults include Claude Desktop, Firefox, Thunar, New York time and `C.UTF-8`.
4. Double-click [Setup.cmd](Setup.cmd). Sign in to Tailscale when prompted. Enter the exit node’s **Tailscale IPv4** from the list. Setup prints the Windows folder mapped to `/export`.
5. Open **Terminal (Docker)** from Start. Run `curl -4 -fsS https://api.ipify.org` and compare the result with the public IPv4 observed at the exit node. This is different from its Tailscale address.
6. Open **Claude (Docker)**, select **Code** and choose your project directory. Use **Firefox (Docker)** for browser sign-in through the same gateway.

## Work on existing files

For a Windows project at `D:\Research`, add this section to your local TOML and run Setup again. An explicit share list replaces the default Windows share. Include that share too if you still need it.

```toml
[[shares]]
windows = 'D:\Research'
container = "/projects/research"
read_only = false
```

Open `/projects/research` in Code. Edits and deletions affect the Windows original immediately. Set `read_only = true` for reference data. Docker volumes keep the Linux home, Claude profile, Code transcripts and `/workspace` across container recreation. Back them up before deleting volumes.

## Everyday use

- **Open Claude.** The Start shortcut uses a hidden launcher. It focuses a visible window immediately. A fresh launch checks Docker, the configured exit, shared network namespace and connectivity. A failed check blocks launch.
- **Close Claude.** On a fresh launch the setup defaults the tray preference to off if unset. Closing the main window can end active jobs. Set `preferences.menuBarEnabled` to `true` in Claude’s desktop configuration to keep the tray. One window can host several Code sessions.
- **Recover a missing window.** If the same pre-existing desktop process still has no window after 15 seconds, the shortcut attempts one restart. Active jobs can be interrupted. [Manual restart](direct/desktop/Restart-Claude.cmd) asks for confirmation.
- **Upgrade.** Save work, quit the apps, update the checkout and rerun Setup. The launcher unlocks GNOME Keyring using the current Windows account via DPAPI. Claude may request a new sign-in.

## Scope and verification

The firewall restricts ordinary application traffic to the tunnel. The gateway itself needs network access. Windows apps and cloud-hosted tools use their own connections. A successful startup check only describes that moment.

[Display and input](docs/display.md) covers screenshot paste, optional Windows IME integration, taskbar icons, cursor scaling and experimental window activation fixes. Custom WSLg components require separate installation. [Setup guide](docs/setup.md) · [Storage and network details](docs/standards.md)
