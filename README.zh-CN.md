<div align="center">

# Claude One Exit

在隔离的 WSLg + Docker 工作台中运行 Claude Desktop、Claude Code 与 Firefox —— 所有流量强制经由单一已验证 Tailscale 出口节点，直连与上游代理双模式共用同一套持久化数据。

[![Docker](https://img.shields.io/badge/Docker-Compose-2496ed?style=flat-square)](#)
[![Tailscale](https://img.shields.io/badge/Network-Single%20Exit%20Node-34d399?style=flat-square)](#)
[![WSLg](https://img.shields.io/badge/Display-Native%20Wayland-a78bfa?style=flat-square)](#)
[![License: MITNC-1.1](https://img.shields.io/badge/License-MITNC--1.1-red?style=flat-square)](LICENSE)

[English](README.md) | 简体中文

<br/>

![Claude One Exit 架构图](assets/architecture.zh-CN.svg)

<br/>

<img src="assets/screenshot.png" alt="One Exit 网络状态与模式控制面板" width="460" />

</div>

---

## 核心特性

- **单出口零泄露路由** — 网关默认 `OUTPUT DROP`、cgroup 级白名单、禁 IPv6、阻断内网/RFC1918 出站。支持 **Direct（直连）** 与 **Upstream Proxy（[Mihomo](https://github.com/MetaCubeX/mihomo) 上游代理）** 双模式：`MATCH,REJECT`、容器内 `dns.enable: false`、宿主机预解析 IPv4、内置订阅下载与测速选节点，以及 3 节点自动故障转移（`max-failed-times: 2`）。
- **[T3 Code](https://github.com/pingdotgg/t3code) 混合多 Agent 桥接** — 让 **Codex** 和 **OpenCode** 继续跑在 Windows 本地网络，**仅将 Claude Code 隔离进 Docker 单出口容器**，却能在 **T3 Code 同一条对话内无缝切换模型**，且无需打开 Linux GUI。
- **双模式共享持久化工作区与音频直通** — Direct 与 Proxy 共用同一套持久化数据卷（会话、浏览器配置、工作区）并由 `flock` 互斥锁保护，内置 WSLg PulseAudio 扬声器与麦克风直通（`/mnt/wslg/PulseServer`），宿主机项目目录映射到 `/export`。
- **内核级 GUI 权限隔离** — GUI 应用（Claude Desktop、Firefox）均以 `setpriv --no-new-privs` 运行，在内核层阻断任何提权，同时在容器终端内保留密码保护的 `sudo`。

---

## 完整配置指南

### 准备工作
- Windows 11 + **WSL2 Ubuntu（WSLg）** + **Docker Desktop**（在 *Settings → Resources → WSL integration* 开启 Ubuntu）。
- 一个 **Tailscale 账号**，以及一台可用作出口节点的远端设备（VPS / Apple TV / 家庭服务器）。

### 通过 APT 安装 *（推荐，在 Ubuntu WSL 终端执行）*
```bash
echo "deb [trusted=yes] https://philosophersm.github.io/claude-one-exit stable main" | sudo tee /etc/apt/sources.list.d/claude-one-exit.list
sudo apt update && sudo apt install -y claude-one-exit
```
*（也可以从 [Releases](https://github.com/PhilosopherSM/claude-one-exit/releases) 下载 `claude-one-exit.deb`，或直接 `git clone` 本仓库。）*

### 第 1 步：配置 Tailscale 出口节点
1. 在你的远端出口设备上开启出口节点广播：
   ```bash
   tailscale up --advertise-exit-node
   ```
2. 登录 **Tailscale 控制台（Admin Console）** → 批准该设备的 *Use as exit node* → 记下它的 Tailscale IPv4 地址（形如 `100.x.y.z`）。

### 第 2 步：交互式引导配置与初始化（在 Ubuntu WSL 终端执行）
1. **运行交互式配置向导**（在 Ubuntu WSL 终端），设置容器时区、语言环境、导出目录与可选的出口节点 IP（建议将时区设为与你的 Tailscale 出口节点一致；直接按回车跳过则安全默认采用 `America/New_York` + `en_US.UTF-8`）：
   ```bash
   python3 scripts/configure.py
   ```
   *（也可执行 `python3 scripts/configure.py --defaults` 一键写入纽约默认配置。）*
2. 源码安装请在 Ubuntu WSL 终端执行 `bash setup.sh` 或双击 `Setup.cmd`。APT 安装后用普通用户执行 `claude-one-exit-setup`，配置保存在 `${XDG_DATA_HOME:-$HOME/.local/share}/claude-one-exit/workbench`。**WSLg Dashboard 可选，默认 Yes**，回车安装；只用命令行可加 `--without-dashboard`。`--with-dashboard` 会在 Dashboard 安装失败时报告错误。内置 [Better Weston](https://github.com/PhilosopherSM/better-weston) 0.1.0 的启动与诊断模块，在 **About One Exit** 中可查看传输模式和配置刷新率。不会替换系统镜像或输入法插件。内部 Mihomo 的 HTTP 端口为 `7890`，与 Windows 当前代理设置相互独立。
3. 按提示在网关容器内完成 Tailscale 登录，并输入第 1 步的出口节点 IPv4（`100.x.y.z`）。
4. 脚本会自动构建镜像、初始化持久化数据卷，并将本机配置写入 `direct/exit-node.local` 与 `direct/export-dir.local`。

### 第 3 步：配置 Mihomo 上游代理模式 *（可选，受限网络专用）*
当所在网络无法直连 Tailscale 时使用。Mihomo 仅承运 Tailscale 加密隧道，看不到任何明文业务流量。

1. **生成 Mihomo 本地配置**（在 **Windows PowerShell** 执行）：
   ```powershell
   pip install pyyaml
   python upstream-proxy\generate-upstream.py --profile C:\你的订阅路径\subscription.yaml
   ```
   *（也可以手动复制 `upstream-proxy/.env.example` → `.env` 与 `upstream-proxy/upstream.example.yaml` → `upstream.local.yaml` 填入单个 IPv4 节点。）*
2. **挂载共享数据卷**：将 [`upstream-proxy/desktop.example.yaml`](upstream-proxy/desktop.example.yaml) 复制为 `upstream-proxy/desktop.local.yaml`（按需修改时区 `TZ` 和 `/export` 映射路径）。
3. **首次通过代理网关登录 Tailscale**（在 **Ubuntu WSL 终端** 执行）：
   ```bash
   cd upstream-proxy
   docker compose up -d --wait tailscale
   docker compose exec tailscale tailscale up --accept-dns=false
   docker compose exec tailscale tailscale set --exit-node=<出口节点_100_IP>
   printf '%s\n' '<出口节点_100_IP>' > exit-node.local
   ```
4. **验证出口 IP**（在 **Ubuntu WSL 终端** 执行，确认与你的出口节点公网 IP 一致）：
   ```bash
   docker compose --profile verify up -d --wait probe
   docker compose exec probe curl -4 -fsS https://api.ipify.org
   ```

### 第 4 步：接入客户端 —— T3 Code（推荐）或 WSLg Dashboard（需要 GUI 时）

按你的使用习惯任选其一（也可以同时使用）：

#### 方式 A：[T3 Code](https://github.com/pingdotgg/t3code) 混合调度 *（推荐，无需开 Linux GUI）*
在 **T3 Code 同一个本地环境、同一条对话里**随时切换 **Codex / OpenCode（走本机网络）** 与 **Claude（严格走 Docker Tailscale 单出口）**：
1. 在 **Windows PowerShell** 中现场编译原生桥接程序（调用系统自带 C# 编译器，仓库零预编译二进制）：
   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\Build-T3-Claude-Bridge.ps1
   ```
   *（也可以直接在 **One Exit** 面板的 **T3 Code Bridge** 一行点 **Build / Copy Path** 一键编译并复制路径。）*
2. 在 T3 Code 中保持 **WSL backend = Off**（Codex 与 OpenCode 照常跑在 Windows 本地）。
3. 打开 **T3 Code → Settings → Providers → Claude → Binary path**，粘贴路径：
   ```text
   %LOCALAPPDATA%\ClaudeOneExit\bin\claude-one-exit-bridge.exe
   ```
4. 在 T3 Code 中打开共享导出目录（如 `D:\DockerCopy`）下的项目即可。桥接脚本 [`scripts/t3-claude-bridge.py`](scripts/t3-claude-bridge.py) 会自动完成 `D:\DockerCopy` ↔ `/export` 路径映射、同步探活 `--settings` 临时文件并自动定位容器内 `claude` CLI，全程零防火墙改动。

**空闲后续聊**：T3 Code 0.1.18 在传递 `--resume` 前会先查 Windows 本地会话。桥接器在 Docker 中核实 SDK 消息后，仅将记录类型、会话 UUID 和消息 UUID 写入 `%USERPROFILE%\.claude\projects\-one-exit-t3`（自定义 `CLAUDE_CONFIG_DIR` 时使用该目录下的对应路径）。索引不含正文，续聊仍需原 Docker 卷。跨提供商切换时仍可能发生上下文交接。要为已有会话补索引，可在工作区运行时执行桥接程序并传入 `--bridge-index-session <会话 UUID>`。

**可选：自动发现 Desktop Code 历史**。启动工作区前创建空文件 `%LOCALAPPDATA%\ClaudeOneExit\desktop-history.enabled` 即可启用 `scripts/t3_history.py`。程序把 `/export` 下 Desktop Code 项目的可见对话、标题和标识符同步到 `%USERPROFILE%\.claude\projects\-one-exit-desktop`（或自定义 Claude 目录）。这是本地明文副本，包含聊天里直接输入的敏感信息，不含工具输出、思考块和附件。程序每 12 秒检查一次变化，容器停止时退出。删除标记文件会阻止下次启动，已有副本保留。在 T3 Code 的**设置 → 项目 → 打开**中扫描并导入。T3 0.1.18 导入近期会话，每条最多展示 200 条消息；续聊仍使用 Docker 卷中的原始记录。

#### 方式 B：Windows 开始菜单与 [WSLg Dashboard](https://github.com/PhilosopherSM/wslg-dashboard) *（需要使用 Claude Desktop、Firefox 等 Linux GUI 应用时）*
1. **创建 Windows 开始菜单快捷方式**（在 **Windows PowerShell** 执行）：自动从 SVG 生成 `.ico` 图标，并生成 **One Exit**、**Claude (Docker)**、**Firefox (Docker)**、**Terminal (Docker)** 快捷入口：
   ```powershell
   powershell -ExecutionPolicy Bypass -File gnome-wslg\Install-Docker-StartMenu.ps1
   ```
2. **注册 Windows 11 任务栏图标**（在 **Ubuntu WSL 终端** 执行）：将任务栏图标替换为 256×256 高清图标，并启用容器新装应用图标自动同步：
   ```bash
   sudo bash scripts/register-wslg-icons.sh
   ```
3. **安装 [WSLg Dashboard](https://github.com/PhilosopherSM/wslg-dashboard)**（在 **Ubuntu WSL 终端** 执行，GUI 场景推荐搭配）：
   ```bash
   echo "deb [trusted=yes] https://philosophersm.github.io/wslg-dashboard stable main" | sudo tee /etc/apt/sources.list.d/wslg-dashboard.list
   sudo apt update && sudo apt install -y wslg-dashboard
   ```
   WSLg Dashboard 运行在 WSL 宿主机上（容器永不挂载 `docker.sock`），会自动发现运行中的 **`DOCKER · Workspace`** 容器与 **`HOST · Ubuntu`** 宿主机应用，一键集中启动。

---

## 两种网络模式

| 模式 | 流量路径 | 适用场景 |
| :--- | :--- | :--- |
| **Direct（直连）** | `应用容器 → Tailscale → 出口节点 → 互联网` | 可直连 Tailscale 的网络，延迟最低。 |
| **Upstream Proxy（上游代理）** | `应用容器 → Tailscale 加密隧道 → [经 Mihomo 转发] → 出口节点 → 互联网` | 无法直连 Tailscale 的受限网络；Mihomo 仅承运加密隧道，看不到任何明文业务流量。可直接在 **One Exit → Subscription → Manage** 中导入订阅链接/本地 YAML 并测速选节点。 |

---

<details>
<summary><strong>架构、WSLg 显示优化与测试</strong></summary>

### 个性化配置（`workbench.local.toml`）
复制 [`workbench.example.toml`](workbench.example.toml) 为 `workbench.local.toml`，即可自定义附加软件包、时区、语言环境或共享宿主机目录。执行 `python3 profile.py --list` 查看生效配置。

### WSLg 显示与输入体验优化（[`docs/display.md`](docs/display.md)）
- **多屏缩放** — 外屏为 125% 或 150% 时，WSLg 可能把 1× 画面放大，文字会变模糊。参考版本的 Weston 关闭小数缩放并启用 `ROUNDUP` 后，125% 对应 1×，150% 和 175% 对应 2×，会改变所有 WSLg 应用的窗口大小。详见[显示设置](docs/display.md)。
- **高分屏指针热点精准对齐**（`patches/weston-hotspot.patch`）— 修复 Weston 200% 缩放下的点击偏移。
- **任务栏图标精确匹配**（`patches/weston-taskbar-app-id.patch`）— 保留完整 Wayland `app_id`，消除任务栏图标回退。
- **Windows 输入法（`WSLDVCPlugin`）** — 已部署的补丁支持独立中文标点。Better Weston 通用听写候选补丁已通过隔离测试，仍需在 Claude 中实际验证。
- **截图剪贴板桥接**（`gnome-wslg/Bridge-Claude-Screenshot.ps1`）— 旧启动器会启动此 BMP 转 PNG 助手，当前 One Exit 和 Dashboard 不会自动启动它。

### 文档与自动化测试
- 安装与升级说明：[`docs/setup.md`](docs/setup.md)
- 显示、输入法与 Weston 补丁：[`docs/display.md`](docs/display.md)
- 安全与工程标准：[`docs/standards.md`](docs/standards.md)
- 上游代理模式说明：[`upstream-proxy/README.md`](upstream-proxy/README.md)

```bash
# 运行单元、配置与脚本自动化检查
python3 -m unittest discover -s tests -v
```

</details>
