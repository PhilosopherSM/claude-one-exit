# Claude One Exit

[English](README.md) · **简体中文**

在 Windows 上用 Docker 运行 Claude Desktop、Claude Code 和 Firefox。每个应用都通过 WSLg 打开独立窗口。项目可以留在原来的 Windows 文件夹里，你用本地编辑器改代码，Claude 在 Linux 中对同一份文件运行测试。

这些应用共用一个 Tailscale 网关。在 [Claude 支持的地区](https://www.anthropic.com/legal/supported-regions) 切换网络时，可以继续通过选定的出口节点访问互联网。

## 选择连接方式

| 网络条件 | 安装方式 |
| --- | --- |
| 本地网络能直接连接 Tailscale | 使用[直连版](direct/README.md)，按下方步骤安装。 |
| Tailscale 需要经过上游代理 | 使用[代理版](upstream-proxy/README.md)，先配置 Mihomo。此版本仍在实验阶段。 |

“直连版”指连接 Tailscale 时无需配置上游代理。Tailscale 到出口节点的链路仍可能使用中继。

## 第一次使用

1. 安装 Docker Desktop 和 WSL 2，发行版使用名为 `Ubuntu` 的 Ubuntu 24.04。开启 Linux 容器和 Ubuntu 的 WSL 集成，准备好已获批准的 Tailscale 出口节点。
2. 将仓库克隆或解压到固定的 Windows 文件夹。开始菜单快捷方式会引用这个位置。
3. 如需自选应用、共享目录、时区或语言，复制 [workbench.example.toml](workbench.example.toml) 为 `workbench.local.toml` 后编辑。默认包含 Claude Desktop、Firefox 和 Thunar，使用纽约时间和 `C.UTF-8`。
4. 双击 [Setup.cmd](Setup.cmd)。按提示登录 Tailscale，从列表中填入出口节点的 **Tailscale IPv4 地址**。安装器会显示映射到 `/export` 的 Windows 路径。
5. 从开始菜单打开 **Terminal (Docker)**，执行 `curl -4 -fsS https://api.ipify.org`，与出口节点所在地实际查到的公网 IPv4 比较。这里比较的是公网地址。
6. 打开 **Claude (Docker)**，进入 **Code**，选择容器里的项目目录。需要浏览器登录时，用 **Firefox (Docker)** 走同一网关。

## 使用已有项目

例如项目在 `D:\Research`，把下面这段加到本地 TOML，重新运行安装器。自定义共享清单会替换默认共享，仍需使用 `/export` 时请把它也列进去。

```toml
[[shares]]
windows = 'D:\Research'
container = "/projects/research"
read_only = false
```

在 Code 里打开 `/projects/research`。修改和删除会直接作用于 Windows 原文件。只供查阅的数据可设为 `read_only = true`。Linux 主目录、Claude 配置、Code 会话和 `/workspace` 用 Docker 卷保存，重建容器后仍可使用。删除卷前请先备份。

## 日常使用

- **启动。** 开始菜单里的 Claude 入口在后台运行。已有窗口时直接切回；新启动时检查 Docker、指定出口、共享网络命名空间和实际连通性，检查失败会停止启动。
- **关窗。** 完整启动时，如果你尚未设置托盘偏好，启动器会默认关闭托盘驻留。关闭主窗口可能中断任务。需要后台运行时，在 Claude 桌面配置中将 `preferences.menuBarEnabled` 设为 `true`。同一个窗口可以管理多个 Code 会话。
- **找回窗口。** 启动前已存在的桌面进程持续 15 秒没有窗口时，快捷方式会尝试重启一次，可能中断任务。[手动重启](direct/desktop/Restart-Claude.cmd)会要求确认。
- **升级。** 保存工作并退出应用，更新仓库后重新运行安装器。启动器通过当前 Windows 账户的 DPAPI 解锁 GNOME Keyring，Claude 仍可能要求重新登录。

## 适用范围

防火墙限制普通应用通过隧道访问公网。网关自身需要联网，Windows 应用和云端工具各自使用独立连接。启动检查只能确认当时的网络状态。

[显示与输入](docs/display.md)介绍截图粘贴、Windows 输入法、任务栏图标、光标缩放和实验性窗口激活修复。自定义 WSLg 组件需要单独安装。[部署手册](docs/setup.md) · [存储与网络](docs/standards.md)
