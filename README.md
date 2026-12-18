<div align="center">

<img src="assets/app.png" alt="浩哥桌面时钟图标" width="128" height="128">

# 浩哥桌面时钟 · GlassClock

**毛玻璃风格的 Windows 桌面悬浮时钟**

PySide6 实现的深色磨砂圆角卡片，常驻桌面最前；支持时钟、正计时、倒计时三种模式。

![version](https://img.shields.io/badge/version-1.0.8-blue)
![platform](https://img.shields.io/badge/platform-Windows-0078D6)
![arch](https://img.shields.io/badge/arch-x64-333333)
![license](https://img.shields.io/badge/license-GPLv3-orange)
![python](https://img.shields.io/badge/Python-3.10+-3776AB)
![qt](https://img.shields.io/badge/Qt-PySide6-41CD52)

[使用说明](#本地运行) · [打包](#打包) · [开源协议](#开源协议)

</div>

---

## 功能

- 三种显示模式：时钟（当前时间）、正计时（秒表）、倒计时（常用档位 1/5/10/30/60 分钟，亦可自定义 1~9999 分钟）；计时需手动开始，中途可随时暂停 / 继续，可复位；**在窗口内左键单击任意位置即可开始 / 暂停 / 继续**（拖拽移动与角缩放不受影响）
- 大号时间显示，可切换是否显示秒；下方显示公历日期与星期（日期为小字号，随窗口等比缩放）
- 无边框圆角卡片，自绘深色渐变磨砂底板 + 顶部高光描边
- 鼠标按住卡片空白处拖动到任意位置；按住卡片**四个角**之一拖拽即可等比例缩放窗口（对角锚点固定不动），文字随窗口大小同步缩放并始终居中，缩放范围接近无限大
- 倒计时到点标红、循环长音提醒并托盘通知；**提示音循环播放，点击窗口任意位置手动停止**；已移除双击隐藏窗口功能
- 默认勾选「隐藏托盘图标」，可在右键菜单取消；托盘菜单可开始/暂停、显示时钟 / 隐藏时钟 / 退出
- 右键菜单：显示模式、倒计时时长、开始/暂停/继续、复位、透明度、文字颜色、窗口置顶、显示秒、显示日期、开机自启、创建桌面快捷方式、隐藏托盘图标、退出
- 唯一滑块为底板透明度：1 近全透明，100 全黑（只控制底板，不影响文字）；文字颜色可选白色 / 黑色
- 位置、置顶、透明度、颜色、计时模式、倒计时时长、托盘隐藏等偏好自动记住（存于 `%APPDATA%\GlassClock\config.json`）

## 目录结构

```
桌面时钟工具/
├── main.py              # 程序入口
├── clock/
│   ├── __init__.py      # 版本号
│   ├── acrylic.py       # Win32 亚克力 / 圆角 / 置顶封装
│   ├── config.py        # 配置持久化
│   ├── clock_window.py  # 主窗口与交互
│   ├── autostart.py     # 开机自启注册表
│   └── shortcut.py      # 桌面快捷方式（.lnk）生成
├── assets/
│   ├── app.ico          # 程序 / 托盘图标（多尺寸）
│   └── app.png          # 图标预览图
├── make_icon.py         # 图标生成脚本
├── requirements.txt
├── build.ps1            # PyInstaller 打包脚本
└── LICENSE
```

## 环境要求

- Windows 10 / 11（亚克力模糊、置顶、注册表自启等 Win32 能力仅在 Windows 生效）
- Python 3.10+（开发环境为 3.13）

依赖划分：

- **运行主程序**：PySide6
- **打包 exe**：PyInstaller
- **重建图标**（可选）：Pillow，仅 `make_icon.py` 需要

## 本地运行

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python main.py
```

## 打包

```powershell
pwsh -File build.ps1                  # 仅输出到 dist
pwsh -File build.ps1 -PublishDir 目录  # 可选：打包后复制到指定目录
```

输出 `dist\浩哥时钟_v<版本>_x64.exe`；历史版本原样保留，不覆盖。

## 技术说明

- 毛玻璃底板由 Qt 自绘分层实现：深色渐变圆角底 + 高光描边，保证在不依赖系统模糊的机器上也有稳定观感；同时尝试叠加系统亚克力模糊作为增强。
- 置顶通过 Win32 `SetWindowPos(HWND_TOPMOST)` 强制设置，规避 Qt Tool 窗口置顶不可靠的问题。

## 开源协议

本项目基于 **GPLv3**（GNU General Public License v3.0）开源，见 [LICENSE](LICENSE)。

- 你可以自由使用、修改、分发本项目；
- 若分发基于本项目的衍生作品，须同样以 GPLv3 开源并公开对应源码；
- 协议标识：`GPL-3.0-or-later`。
