# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Hao Ge (浩哥)

"""创建桌面快捷方式（.lnk）。

通过系统自带的 WScript.Shell COM 完成，不依赖 pywin32 / comtypes 等第三方库。
"""

import base64
import os
import subprocess
import sys
from pathlib import Path

APP_NAME = "浩哥时钟"


def _psq(path: str) -> str:
    """PowerShell 单引号字符串转义：内部单引号写成两个单引号。"""
    return str(path).replace("'", "''")


def _launch_target() -> tuple[str, str, str, str]:
    """返回 (TargetPath, Arguments, WorkingDirectory, IconLocation)。

    打包后快捷方式直接指向 exe；源码态用 pythonw 启动 main.py。
    """
    if getattr(sys, "frozen", False):
        exe = Path(sys.executable)
        return str(exe), "", str(exe.parent), str(exe)

    main = Path(sys.argv[0]).resolve()
    pyw = Path(sys.executable).with_name("pythonw.exe")
    if not pyw.exists():
        pyw = Path(sys.executable)
    icon = Path(__file__).resolve().parent.parent / "assets" / "app.ico"
    return str(pyw), f'"{main}"', str(main.parent), str(icon)


def desktop_dir() -> Path:
    """当前用户桌面目录。"""
    return Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Desktop"


def create_desktop_shortcut() -> Path:
    """在桌面创建应用快捷方式，返回生成的 .lnk 路径。"""
    target, arguments, workdir, icon = _launch_target()
    lnk = desktop_dir() / f"{APP_NAME}.lnk"

    ps = (
        "$ws = New-Object -ComObject WScript.Shell\n"
        f"$sc = $ws.CreateShortcut('{_psq(lnk)}')\n"
        f"$sc.TargetPath = '{_psq(target)}'\n"
        f"$sc.Arguments = '{_psq(arguments)}'\n"
        f"$sc.WorkingDirectory = '{_psq(workdir)}'\n"
        f"$sc.IconLocation = '{_psq(icon)},0'\n"
        "$sc.Description = '浩哥桌面时钟'\n"
        "$sc.Save()\n"
    )

    subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand", _encode(ps)],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        # 不创建控制台窗口：避免拉起 powershell 时弹出黑色 PowerShell 窗口
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    return lnk


def _encode(script: str) -> str:
    """把 PowerShell 脚本转成 UTF-16LE base64（-EncodedCommand），绕过命令行转义。"""
    return base64.b64encode(script.encode("utf-16-le")).decode("ascii")
