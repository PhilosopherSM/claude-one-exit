# 显示与输入

普通安装沿用 Windows 提供的 WSLg。只使用 T3 Code 时无需安装 Dashboard 或定制 Weston。需要 Linux GUI 时可从开始菜单启动应用，也可安装 Dashboard。下面的系统镜像构建步骤供维护者和需要特定修复的用户参考。

## 桌面兼容性验收优先级

以下是发布前的验收目标，部分能力仍在开发。P0 项需要在目标配置上实际测试，不能仅凭进程启动或日志开关判定通过。

| 优先级 | 项目 | 验收方法 |
| --- | --- | --- |
| P0 | 光标、输入与窗口管理 | 关闭其他窗口后光标仍可见；在不同 DPI 屏上验证点击、拖动、双击最大化、还原、弹窗和焦点。 |
| P0 | 中文输入和听写 | 分别测试候选词、无预编辑标点、连续输入、直接提交听写、跨窗口切换。切换焦点后不得向旧窗口发送文字。 |
| P0 | Windows 剪贴板 | 双向粘贴中文及多行文字；分别测试带 PNG 的截图、仅含 DIB 的位图，以及粘贴后立即恢复旧剪贴板的场景。保留原截图快捷键。 |
| P0 | 显示质量、帧率与恢复 | 测试小数缩放的文字清晰度、各显示器独立刷新率、热插拔、共享内存显示通道、冷启动与断线恢复。 |
| P1 | 任务栏图标 | 完整应用 ID 和无歧义短名能匹配正确图标。若任务栏关联导致应用崩溃，按 P0 处理。 |

## 上游跟踪（2027-01-02）

微软的 WSLg 使用 [weston-mirror 的 `working` 分支](https://github.com/microsoft/weston-mirror/tree/working)；这次核对的提交为 [`7fbf693`](https://github.com/microsoft/weston-mirror/commit/7fbf69314f8a74450c265650232f66f59a4e0630)。社区输入法版本对应 [`2b04870`](https://github.com/baiiiii/weston-mirror/commit/2b0487044c69260603cd0338c1d3dc0113ab0675)。维护用 Fork 只用于提交独立改动。上游合并后还要在实际发布的 WSLg 上复测，才能移除本地修复。

| 问题 | 上游记录与复测要求 |
| --- | --- |
| 关闭应用后光标消失 | [微软 #1424 复现步骤](https://github.com/microsoft/wslg/issues/1424#issuecomment-8291359655) · [Weston PR #198](https://github.com/microsoft/weston-mirror/pull/198) · [社区 #2](https://github.com/baiiiii/wslg-build/issues/2)。复测关闭当前和非当前光标所属窗口两种情况。 |
| RDP 断线后长时间卡顿 | [微软 #1554](https://github.com/microsoft/wslg/issues/1554)。比较 1 个和 5 个窗口失去帧确认时的重连时间，另测正常关闭。 |
| 高 DPI 光标位置与双屏拖动 | [热点 #935](https://github.com/microsoft/wslg/issues/935) · [双屏 #1461](https://github.com/microsoft/wslg/issues/1461#issuecomment-8291406318)。分别测试热点、冷启动和跨屏命中。 |
| 小数缩放与刷新率 | [缩放 #23](https://github.com/microsoft/wslg/issues/23) · [分屏刷新率建议 #1321](https://github.com/microsoft/wslg/issues/1321#issuecomment-8291359529)。分别测应用帧回调和 Windows 实际呈现。 |
| 桌面 ID、窗口激活 | [图标 PR #194](https://github.com/microsoft/weston-mirror/pull/194) · [子窗口 PR #195](https://github.com/microsoft/weston-mirror/pull/195)。复测完整 ID、短名冲突、弹出菜单和窗口置前。 |
| Windows 任务栏启动命令长度 | [WSLg PR #1544](https://github.com/microsoft/wslg/pull/1544) 涉及命令缓冲区容量。验证长命令与任务栏重新启动；本地发生过的插件退出尚缺调用栈来确认原因。 |
| 共享内存与 COPY MODE | [OpenVMM #4274](https://github.com/microsoft/openvmm/issues/4274) 的修复 [#4311](https://github.com/microsoft/openvmm/pull/4311) 已合并。覆盖虚拟机重置后的特定故障；仍需排查其他 I/O 错误。 |
| Windows 输入法直接提交标点 | [社区 #1](https://github.com/baiiiii/wslg-build/issues/1) · [微软 IME #9](https://github.com/microsoft/wslg/issues/9)。复测独立标点、正常选词和焦点切换。 |
| 截图粘贴 | [abhishekchak52 的报告 #833](https://github.com/microsoft/wslg/issues/833) · [karaolidis 的 Weston PR #191](https://github.com/microsoft/weston-mirror/pull/191)。该 PR 透传 Windows 已提供的 PNG，不能给仅含 DIB 的来源生成 PNG。 |

| 入口或功能 | 方案与验证范围 |
| --- | --- |
| 独立 Windows 窗口 | Windows 启动器按需启动 Docker Desktop，等待 Linux 引擎就绪，再检查网关和 Wayland socket。Firefox 和 Claude 继续使用容器内的配置及网络 |
| 嵌套 GNOME | [启动脚本](../gnome-wslg/Start-Ubuntu-Wayland.sh) 准备私有显示目录并运行用户级 GNOME 会话。Docker 显示绑定为只读。遇到 root 所有的运行时目录，先核对 owner、类型、链接和挂载，再定点修复 |
| GDM 全屏 | 原始教程使用 GDM/Xwayland。仓库收录了已有的系统改动、备份及恢复脚本。此路线涉及系统服务和 dpkg diversion；请先审阅安装器的前置检查与恢复脚本。[原始 Gist](https://gist.github.com/tdcosta100/e28636c216515ca88d1f2e7a2e188912) · [嵌套 Wayland 参考](https://gist.github.com/tdcosta100/7def60bccc8ae32cf9cacb41064b1c0f) |
| 分辨率和刷新率 | [RandR 脚本](../gnome-wslg/Register-Gdm-Display-Modes.sh) 为 XWAYLAND0 注册参考面板的 3072×1920、60/120 Hz 选择，XML 只记录已选模式。参考机实测 GNOME 能列出两档。端到端实际帧率有待测量 |
| GPU | [独立 GDM 会话条目](../gnome-wslg/ubuntu-wslg-gpu.desktop) 使用 Mesa D3D12；普通 Ubuntu 入口可回退。参考机 Intel GPU 在独立显示测试中通过 GNOME 加速探测。完整 GPU 登录和帧率须本机验收 |
| 中文 | 默认应用镜像含 CJK 字体。Ubuntu 侧可用 IBus/Rime 小鹤双拼。独立 WSLg 窗口也可配合下述 Windows IME 桥使用微软拼音。 |
| 截图 | 旧版 `Launch-Claude.ps1` 会启动 [Windows 桥接脚本](../gnome-wslg/Bridge-Claude-Screenshot.ps1)，在目标窗口获得焦点时，将 Windows 剪贴板图片在内存转成 PNG 并交给 `wl-copy`。当前 One Exit 和 Dashboard 启动路径没有自动启动该脚本。Snipaste 保留自己的截图键。历史验证读取到有效 PNG，附件预览应在具体客户端验收。 |
| 指针热点 | [Weston 补丁](../patches/weston-hotspot.patch) 将热点按图像缓冲变换和当前输出的缩放换算。WSLg 1.0.71、200% 内屏上，标记中心 (12,15) 的实际热点从 (6,8) 修正为 (12,15)，放大镜 (22,19) 和箭头 (7,7) 也分别对齐。物理外屏拖动尚待验证。Windows 原生语义光标切换仍是上游功能请求。[热点问题及补丁来源](https://github.com/microsoft/wslg/issues/935) · [原生光标讨论](https://github.com/microsoft/wslg/issues/65) |
| 多屏缩放 | `/mnt/wslg/weston.log` 中的 `scale` 是输出整数倍率，`clientScale` 是客户端倍率。实测 150% 外屏为 1× 和 1.5×，放大可能使文字变软。参考版 [Weston 源码](https://github.com/baiiiii/weston-mirror/blob/2b0487044c69260603cd0338c1d3dc0113ab0675/libweston/backend-rdp/rdpdisp.c) 在 `WESTON_RDP_FRACTIONAL_HI_DPI_SCALING=false` 且 `WESTON_RDP_FRACTIONAL_HI_DPI_SCALING_ROUNDUP=true` 时按最近整数取整：125% → 1×，150% 和 175% → 2×。这些选项影响所有 WSLg 应用。修改 `%USERPROFILE%\.wslgconfig` 后，先保存工作并退出 Docker Desktop，再执行 `wsl --shutdown`。 |

## 关闭窗口后鼠标消失

WSLg 的 RAIL 客户端在多个 Linux 窗口之间共享一个指针。参考版本的 Weston 销毁任何光标表面时都会发送 `SYSPTR_NULL`，即使鼠标已经移到别的窗口。目标窗口若复用缓存的光标，就可能一直看不到鼠标。

[Better Weston 光标释放修复](https://github.com/PhilosopherSM/better-weston/blob/b26fe53ceeaeb24aadcace47dff9c81f053f0db1/patches/weston-cursor-lifetime.patch) 在发送指针图像时记录对应表面。销毁过期表面时不改当前指针；销毁正在使用的表面时恢复 `SYSPTR_DEFAULT`。应用主动请求隐藏光标的逻辑保留。在干净源码上使用 Better Weston 的 `prepare.py cursor <源码目录>` 检查兼容性，加 `--apply` 应用补丁。安装 One Exit 软件包不会替换系统镜像。

复测：先在窗口 A 悬停，移到另一个进程的窗口 B，再移回 A。保持鼠标静止，让 B 退出。检查 Windows `GetCursorInfo` 的可见标志和句柄仍有效，并验证 A 的光标形状没有被重置。另测鼠标停在 B 上时关闭 B，确认可恢复箭头。

## Taskbar icons

WSLg 1.0.71 根据窗口报告的应用 ID 查找 Ubuntu 的 `.desktop` 入口。旧版 Weston 把 `com.anthropic.Claude.desktop` 的索引截成了 `Claude`。可选补丁保留完整 ID，只有应用报告短名且后缀唯一时才回退匹配。[Weston 图标补丁](../patches/weston-taskbar-app-id.patch)

1. 启动项目的应用容器，在 Ubuntu 仓库根目录运行 `bash gnome-wslg/Register-Taskbar-Icons.sh`。脚本从容器复制已安装的 Claude、Firefox 和 Thunar 的 PNG，在 Ubuntu 的 `/usr/share/applications` 注册相应入口。其他 WSL 应用也需要与窗口 ID 对应的桌面入口和可读取的图标。
2. 使用下文的私有镜像构建环境，在对应 Weston 源码根目录执行 `git apply --ignore-space-change --check <图标补丁路径>`，通过后去掉 `--check` 应用。构建配方会导出 `rdprail-shell.so`。将它放入独立系统镜像副本的 `/usr/lib/weston/rdprail-shell.so`，保留原权限和回退镜像。
3. 在 Windows 用户的 `.wslconfig` 中选择新镜像。保留默认阴影转发；如果曾关闭它，将 `.wslgconfig` 的 `[system-distro-env]` 下的 `WESTON_RDP_WINDOW_SHADOW_REMOTING` 改为 `true`。保存工作，退出应用并停止 Docker Desktop，执行 `wsl --shutdown` 后从开始菜单重新打开 Claude。
4. 直接查看运行中 Claude 的任务栏按钮，并在目标显示器上最大化窗口。参考机实测为橙色 Claude 图标带 WSL 角标，最大化边界与副屏工作区一致。Firefox 和 Thunar 已验证图标资源与入口，F11 全屏和这两个应用的任务栏外观仍待验证。

## Windows IME、听写与剪贴板

参考主机当前加载的 Windows 插件与本地标点版本的构建产物哈希一致。[标点补丁](../patches/wslg-ime-direct-punctuation.patch) 在 `WSLDVCPlugin/TextBridge.cpp` 的 `OnEndEdit` 中读取无预编辑时的变更范围，使用 `IsDirectPunctuation` 筛选非 ASCII 标点。此路径不负责转发任意听写文本。

**通用 TSF 候选版**：[Better Weston 的源码补丁](https://github.com/PhilosopherSM/better-weston/blob/b26fe53ceeaeb24aadcace47dff9c81f053f0db1/patches/wslg-tsf-direct-commit.patch) 让独立标点与听写共用直接提交路径，检查 RAIL 输入焦点、排除预编辑，并让仅查询插入位置的调用保持只读。历史实验窗口收到两次 OpenLess 听写；重新编译的隔离测试通过了 19 项检查。当前正式 DLL 仍为标点版，通用版尚未完成 Claude 窗口端到端验收。

**剪贴板回退**：部分听写工具会临时复制文本、模拟 `Ctrl+V` 并恢复旧剪贴板。应单测目标应用读取数据与恢复旧内容的先后顺序。该问题与截图格式转换、中文输入法选词分别验收，排查时无需记录剪贴板正文。

独立 Claude 窗口配合 `--enable-wayland-ime --wayland-text-input-version=3` 启动。

1. 准备社区 Windows 插件的完整 Git checkout，包含上游版本标签，切换到提交 `f22007562f3b509b3913ad69ddf32c2205756645`。在 checkout 根目录执行 `git apply --check <补丁路径>`，通过后执行 `git apply <补丁路径>`。[上游 Windows 源码](https://github.com/baiiiii/wslg/tree/f22007562f3b509b3913ad69ddf32c2205756645)
2. 在 Visual Studio 2022 Developer PowerShell 中运行上游版本资源生成脚本 `./WSLDVCPlugin/UpdateRCVersion.ps1 -separator "."`。使用 v143、匹配的 x64 Spectre 运行库及 Windows SDK，通过 `msbuild WSLDVCPlugin/WSLDVCPlugin.vcxproj /p:Configuration=Release /p:Platform=x64` 构建。若链接器报告缺少 WinRT 激活函数，将 SDK 的 `windowsapp.lib` 加入链接依赖。
3. 与提供 `zwp_text_input_manager_v3` 的社区 Weston 配套使用。参考主机使用提交 `2b0487044c69260603cd0338c1d3dc0113ab0675` 加下节的热点补丁。备份当前 DLL、WSLg 镜像路径和 `.wslconfig`，保存工作并停止 Docker Desktop、关闭 WSL 后再替换插件。回退时恢复上一次可用的组件组合。[Linux 端源码](https://github.com/baiiiii/weston-mirror/tree/2b0487044c69260603cd0338c1d3dc0113ab0675) · [上游部署说明](https://github.com/baiiiii/wslg-build)
4. 在 Claude 空草稿框中，用中文模式直接测试 `,`、`.`、左右括号及 `Shift+6`。依次检查 `，`、`。`、`（`、`）` 和完整的 `……`，再检查连按、英文模式及拼音选词后跟标点。

参考机已确认中文选词和独立逗号、句号、括号上屏。扩展版 DLL 已加载，省略号通过 Windows 字符类别测试；当次采样尚未独立确认一次实际按键提交两个 U+2026。

## 维护私有 WSLg 镜像

历史构建以 Weston 提交 `2318fecaeac1f1a2d5a7a042c34d931c71dae04c` 为基准，在源码根目录以 `patch -p3 --fuzz=0` 应用随附补丁。使用 [Mariner 构建配方](../patches/Dockerfile.cursor)。构建上下文需要已打补丁源码 `src/`、可信 CA 包 `builder-ca.pem`，以及从对应原版系统镜像提取的 FreeRDP、WinPR、rdpapplist 头文件、库与 pkg-config 文件组成的 `layer/usr/`。生成物是 `rdp-backend.so`。

在独立 ext4 副本中替换 `/usr/lib/libweston-9/rdp-backend.so`，保留其所有者和执行权限。参考部署对替换后的文件做哈希回读、文件系统检查和固定 VHD 转换比对。使用 `.wslconfig` 的 `[wsl2] systemDistro` 指向私有镜像。切换前保存任务并正常停止 Docker 和 WSL。回退时移除该项并重新启动 WSL。更新 WSL 后需要重新核对 ABI，因为私有镜像路径仍会生效。[微软构建与私有镜像说明](https://github.com/microsoft/wslg/blob/main/CONTRIBUTING.md)
