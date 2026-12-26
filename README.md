# 系统脉动 SysPulse

> Windows 原生桌面系统性能监控与瓶颈诊断工具 · 纯 Python 标准库 · 只读 · 零第三方依赖

SysPulse 把 CPU、内存、GPU、磁盘、网络、进程、启动项与服务放进一张**系统数据流图**里，实时标出负载与瓶颈位置，面向游戏 / 图形场景做自动归因。不是浏览器套壳，是 Win32 原生窗口 + 系统托盘桌面程序。

![SysPulse 主界面](docs/screenshot.png)

---

## 功能特性

| 功能 | 说明 |
| --- | --- |
| 系统数据流图 | 网络 → CPU ↔ 内存 ↔ GPU → 显示器，CPU ↔ SSD；按负载着色，超过阈值自动标红「瓶颈」 |
| 处理器 | 总利用率、逐逻辑核柱条、最高单核、历史趋势；可识别「单核跑满、多核空闲」 |
| 内存 | 物理占用、提交率、页面换入/出速率；提示核显共享内存带来的压力 |
| GPU | 按引擎类型（3D / Video / Copy / Compute 等）与 PID 聚合利用率，显示占用进程 |
| 磁盘与网络 | 活动时间、读/写 MB/s、队列长度、平均延迟；上下行吞吐与带宽占比 |
| 瓶颈诊断 | 自动判定 GPU 瓶颈、CPU 单核瓶颈、全核瓶颈、内存压力、I/O 等待、网络饱和，并给针对性建议 |
| 进程 Top 10 | 按 CPU / 内存 / GPU 切换排序，含 PID、I/O、线程数 |
| 启动项与服务 | 只读展示启动项、服务运行/停止统计与第三方运行中服务 |
| 系统托盘 | 左键双击唤出；右键菜单：显示主窗口 / 立即刷新 / 打开详细视图 / 开机自启 / 退出 |
| 详细视图 | 可打开配套的 HTML 仪表盘（Top 40 进程、启动项命令、完整趋势线） |
| 原生体验 | 单实例互斥、Per-Monitor V2 高 DPI、等比缩放自适应、关闭窗口最小化到托盘、可选开机自启 |

---

## 快速开始

### 方式一：安装器（推荐）

从 [Releases](https://github.com/netbit888/SysPulse/releases) 下载 `SysPulse-Setup-1.0.0.exe` 双击安装。无需管理员权限，默认安装到 `%LOCALAPPDATA%\Programs\SysPulse`，自动创建开始菜单与桌面快捷方式，可在「设置 → 应用」中卸载。

### 方式二：独立 exe / 便携包

下载 `SysPulse.exe`（或 `SysPulse-Portable-1.0.0.zip`），双击即可运行，无需安装、无需 Python。

### 方式三：直接运行源码

```powershell
pythonw syspulse.py
```

用 `pythonw.exe` 启动无控制台黑框。若用 `python syspulse.py` 可看到调试输出。

### 方式四：创建桌面快捷方式

```powershell
python install_shortcut.py
```

若存在 `dist/SysPulse.exe` 则直接指向 exe，否则指向 `pythonw.exe + syspulse.py`，并在桌面创建「系统脉动 SysPulse.lnk」。

### 系统要求

- Windows 10 / 11 64 位
- exe 版本无需 Python；源码运行需要 Python 3.9+（仅标准库，无需 pip 安装任何包）
- 数据采集调用系统自带 PowerShell + WMI/CIM 性能计数器

---

## 界面说明

- **顶部操作**：立即刷新 / 详细视图（打开本地 HTML 面板）/ 开机自启开关
- **数据流图**：CPU 负责游戏逻辑调度与 draw call，内存是数据中转站（核显从这里划走显存），GPU 负责并行渲染，SSD 负责资源加载；任一环节持续超过 85% 即高亮为瓶颈
- **诊断逻辑**：单核 ≥90% 且总占用 <65% 判为 CPU 单核瓶颈；3D 引擎 ≥85% 判为 GPU 瓶颈；内存 ≥85% 或提交率 ≥90% 判为内存压力
- **托盘常驻**：关闭窗口只隐藏到托盘，避免误退出；彻底退出请右键托盘图标 →「退出」

---

## 数据与隐私

| 项目 | 说明 |
| --- | --- |
| 采集 | 只读调用 PowerShell + WMI/CIM 性能计数器，不修改进程、服务、驱动或注册表 |
| 网络 | 不上传任何数据；详细视图 HTTP 服务仅绑定 `127.0.0.1` 随机端口 |
| 配置 | 仅「开机自启」开关写入当前用户 `HKCU\Software\Microsoft\Windows\CurrentVersion\Run\SysPulse`，可随时关闭 |
| 凭据 | 不读取、不保存任何账号密码 |

---

## 项目结构

```text
system-monitor/
├─ syspulse.py            Win32 原生窗口、GDI 仪表盘、托盘、单实例
├─ collector.py           采集调度、瓶颈诊断、详细视图 HTTP 服务
├─ collect.ps1            PowerShell/WMI 只读快照采集器
├─ index.html             详细视图仪表盘（HTML + SVG）
├─ server.py              独立网页版本地服务（可选）
├─ syspulse.ico           多尺寸应用图标
├─ make_icon.py           纯标准库生成 PNG-in-ICO
├─ install_shortcut.py    ctypes IShellLinkW 创建桌面快捷方式
├─ installer/             Inno Setup 6 安装脚本与简体中文语言包
├─ build/                 PyInstaller 构建中间产物
├─ dist/                  安装器、SysPulse.exe 与便携 zip
└─ win_shot.py            PrintWindow 窗口截图验收工具
```

---

## 已知限制

- GPU 利用率来自 Windows GPU Engine 性能计数器，核显没有独立显存，不代表独立显卡占用
- 采集依赖 PowerShell，每次快照约 0.5–2 秒，默认 2 秒刷新一次
- 单文件 exe 由 PyInstaller 6.22.3 构建（`--onefile --windowed`），首次启动需解压约 1–2 秒；重新构建命令：
  ```powershell
  pyinstaller --noconfirm --clean --windowed --onefile --name SysPulse --icon syspulse.ico ^
    --add-data "collect.ps1;." --add-data "index.html;." --add-data "syspulse.ico;." syspulse.py
  ```
- 仅支持 Windows 桌面环境

---

## 许可

MIT License，详见 [LICENSE](LICENSE)。
