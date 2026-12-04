# Claude One Exit

[English](README.md) · **简体中文**

**Claude One Exit 为 Windows 上的 Claude 提供稳定的网络环境。在 Claude 支持的任何地方使用时，即使切换接入网络，你的应用也可以继续使用同一个 Tailscale 出口节点。**

让 Claude 改代码时，它需要读写仓库、运行命令，有时还会打开浏览器完成授权。Claude One Exit 把 Claude Desktop、它的本地 Code 会话、Firefox 和终端放在同一个 Docker 容器里。你可以在 Windows 编辑项目，让 Claude 在 Linux 里跑测试，下次开机再接着上次的对话工作。

[Claude 支持范围](https://www.anthropic.com/legal/supported-regions)

## 选择网络配置

| 选哪个版本 | 适用情况 |
| --- | --- |
| [直连模式](direct/README.md) | 当前网络能直接连 Tailscale，按下文双击安装。 |
| [上游代理模式](upstream-proxy/README.md) | 当前网络需要上游代理才能连 Tailscale，自备可用节点，按上游代理指南配置 Mihomo 并验证。此版本处于实验阶段。 |

- 📁 **文件共享**　把项目放进安装器选定的 Windows 共享目录。比如 Windows 上的 `D:\DockerCopy\my-project` 在容器里就是 `/export/my-project`。Claude 的修改直接写回原文件。共享目录下的所有项目对容器可见，Windows 用户主目录和 SSH 密钥默认留在宿主机。
- 🌐 **指定网络出口**　Claude、Firefox 和终端共用一个 Tailscale 网关。浏览器授权和后续命令都经过你指定的出口节点。启动器会核对所选节点是否在线，检查失败就停止启动；网关防火墙限制普通应用的公网流量只能经 Tailscale 隧道发出。
- 💾 **保留工作现场**　Docker 卷保存用户主目录、Claude Code 本地会话、Firefox 配置和工作区。重启后可以继续使用原项目和用户环境。在 Windows 上，WSLg 把 Linux 应用显示成可独立切换的窗口；完整 Ubuntu 桌面按需启用。

## 日常使用中修过的问题

- **Windows 任务栏显示应用图标。** 在 WSLg 1.0.71 上，已确认运行中的 Claude 显示橙色原图标和 WSL 小企鹅角标。启用阴影转发后，最大化窗口的四边与显示器工作区吻合。这个可选配置包括 Ubuntu 应用注册和支持带点应用 ID 的 Weston 补丁。[设置与验证](docs/display.md#taskbar-icons)

- **中文输入法独立标点。** 可选的 WSLg 输入法桥补丁处理空输入框里单按标点键的情况，并整段转发输入法一次提交的多个标点字符。[源码补丁、构建与验收](docs/display.md#windows-ime)

- **显示缩放时的光标对齐。** 可选的 Weston 补丁让光标图像与实际点击位置一起缩放，修正了瞄准附件关闭按钮等小控件时容易点偏的问题。我们在 200% 显示缩放下分别验证了箭头和放大镜光标。[补丁与实测记录](docs/display.md)
- **切换后点击落到 Firefox 背后的窗口（实验性）。** 用 `Alt+Tab` 切换两个重叠的 WSLg 窗口时，Firefox 可能已经显示在前台，点击却落到后面的窗口。这个适用于 WSLg 1.0.71 的可选 Weston 补丁会在 Windows 激活 Wayland 子表面时，找到它所属的主窗口并将其置顶。8 项离线激活测试通过。桌面复测中，窗口退出最大化后仍有一次点击落错；两个窗口持续最大化时能否稳定切换，尚待验证。[Weston 源码补丁](patches/weston-rail-subsurface-activation.patch)
- **Windows 截图粘贴。** Windows 启动器把剪贴板图片转换成 WSLg 可读取的 PNG，可以沿用 Snipaste 等工具的截图键，再到 Claude 输入框粘贴。[剪贴板桥接脚本](gnome-wslg/Bridge-Claude-Screenshot.ps1)
- **重启后有对话标题，打开却提示找不到会话。** 容器分别持久化 Desktop 的会话索引和 Claude Code 的对话正文。重建应用容器后，已验证测试会话的原消息和回复仍可读取。[存储设计](docs/standards.md)

## 🚀 直连模式首次使用

1. **准备 Windows。** 安装 Docker Desktop 和名为 `Ubuntu` 的 Ubuntu 24.04 WSL 2 发行版，启用 WSLg。在 Docker Desktop → Settings → Resources → WSL integration 勾选 Ubuntu，并准备一台已获批准的 Tailscale 出口节点。
2. **选择时区和语言。** 把仓库解压或克隆到固定目录，将 `workbench.example.toml` 复制为 `workbench.local.toml`。以下为默认示例，写在第一个 `[[shares]]` 前。

   ```toml
   timezone = "America/New_York"
   locale = "C.UTF-8"
   ```

   省略 `timezone` 时使用纽约时间，自动切换夏令时。也可以填入自己偏好的 IANA 时区。
3. **安装。** 双击 [Setup.cmd](Setup.cmd)，按提示完成 Tailscale 登录，输入列表里目标出口的 **Tailscale IPv4 地址**。安装器会构建应用镜像、准备持久卷，并打印 Windows 共享目录。
4. **验证。** 在开始菜单打开 **Terminal (Docker)**，依次运行 `date '+%Z %z'`、`printenv LANG` 和 `locale charmap`。按上例配置，时区应显示冬季 EST -0500 或夏季 EDT -0400，后两项应显示`C.UTF-8` 和 `UTF-8`。运行 `curl -4 -fsS https://api.ipify.org`，将结果和在出口端独立查到的公网 IPv4 比对。
5. **打开项目。** 在 **Claude (Docker) → Code** 选择容器中的项目目录。使用默认共享时，Windows 共享目录下的 `demo` 对应 `/export/demo`。已有仓库可以留在原位置，用下方的配置添加映射。需要网页授权时，从开始菜单打开 **Firefox (Docker)**，它会使用同一网关。
6. **下次继续。** 保存工作并正常退出应用。下次从开始菜单打开时会按需启动 Docker Desktop、复用应用容器。选择同一个项目目录即可接续本地 Code 会话。

**Claude 在后台运行，窗口却打不开？** 保存手头的工作，双击本地仓库里的 [Restart-Claude.cmd](direct/desktop/Restart-Claude.cmd)，按 **Y**。它会在现有容器中重启 Claude Desktop，应用里正在执行的 Claude Code 任务可能会中断。

**Claude (Docker)** 快捷方式会检查窗口是否出现。如果后台运行却没有窗口，可以按提示单独重启 Claude。

**升级已有安装：** 保存工作，拉取更新，再运行 `Setup.cmd`，将 GNOME Keyring 安装到应用镜像。启动器通过当前 Windows 账户的 DPAPI 自动解锁持久化密钥环。Claude 仍可能要求重新登录。

## ⚙️ 自定义

安装前把 [workbench.example.toml](workbench.example.toml) 复制为 `workbench.local.toml`。用 `packages` 选择应用和开发工具，用 `[[shares]]` 将任意已有 Windows 项目目录绑定到容器，并用 `read_only` 控制写入权限。例如可以让 Claude 修改 `D:\Research`，同时只读访问 `D:\Datasets`。显式指定共享清单会替代默认的 `/export` 映射。修改配置后重新运行 `Setup.cmd`。

[配置方法与排错](docs/setup.md) · [数据与网络](docs/standards.md) · [可选 GNOME 桌面](docs/display.md)
