# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Hao Ge (浩哥)

"""Windows 毛玻璃（亚克力 / Acrylic）效果封装。

通过 ctypes 调用 user32.SetWindowCompositionAttribute，为无边框窗口
开启系统级背景模糊，让窗口后方的内容被真实地柔焦模糊，实现毛玻璃质感。
"""

import ctypes
from ctypes import wintypes

# AccentState 取值
ACCENT_DISABLED = 0
ACCENT_ENABLE_GRADIENT = 1
ACCENT_ENABLE_TRANSPARENTGRADIENT = 2
ACCENT_ENABLE_BLURBEHIND = 3
ACCENT_ENABLE_ACRYLICBLURBEHIND = 4
ACCENT_ENABLE_HOSTBACKDROP = 5

# WCA 属性
WCA_ACCENT_POLICY = 15


class ACCENT_POLICY(ctypes.Structure):
    _fields_ = [
        ("AccentState", ctypes.c_int),
        ("AccentFlags", ctypes.c_int),
        ("GradientColor", ctypes.c_int),
        ("AnimationId", ctypes.c_int),
    ]


class WINDOW_COMPOSITION_ATTRIBUTION(ctypes.Structure):
    _fields_ = [
        ("Attribute", ctypes.c_int),
        ("Data", ctypes.c_void_p),
        ("SizeOfData", ctypes.c_size_t),
    ]


def _color_to_abgr(rgba: int) -> int:
    """把 0xRRGGBBAA 的颜色转换成 GradientColor 需要的 0xAABBGGRR。"""
    r = (rgba >> 24) & 0xFF
    g = (rgba >> 16) & 0xFF
    b = (rgba >> 8) & 0xFF
    a = rgba & 0xFF
    return (a << 24) | (b << 16) | (g << 8) | r


def enable_acrylic(
    hwnd: int,
    gradient_color: int = 0x1E2230B0,
    accent_state: int = ACCENT_ENABLE_ACRYLICBLURBEHIND,
) -> bool:
    """为指定窗口开启亚克力模糊背景。

    :param hwnd: 窗口句柄
    :param gradient_color: 0xRRGGBBAA 半透明叠色，用于在模糊层上叠加色调
    :param accent_state: 模糊策略，默认亚克力
    :return: 系统调用是否成功
    """
    try:
        user32 = ctypes.windll.user32

        policy = ACCENT_POLICY()
        policy.AccentState = accent_state
        policy.AccentFlags = 2  # 背景填充
        policy.GradientColor = _color_to_abgr(gradient_color)
        policy.AnimationId = 0

        attr = WINDOW_COMPOSITION_ATTRIBUTION()
        attr.Attribute = WCA_ACCENT_POLICY
        attr.Data = ctypes.cast(ctypes.byref(policy), ctypes.c_void_p)
        attr.SizeOfData = ctypes.sizeof(policy)

        ok = user32.SetWindowCompositionAttribute(wintypes.HWND(hwnd), ctypes.byref(attr))
        return bool(ok)
    except (AttributeError, OSError):
        # 老版本 Windows 不支持时静默回退为普通半透明背景
        return False


def force_topmost(hwnd: int, topmost: bool) -> None:
    """直接用 Win32 把窗口设为/取消置顶，避免 Qt Tool 窗口置顶不可靠。"""
    try:
        user32 = ctypes.windll.user32
        hwnd_topmost = -1
        hwnd_notopmost = -2
        swp_nomove = 0x0002
        swp_nosize = 0x0001
        swp_noactivate = 0x0010
        pos = hwnd_topmost if topmost else hwnd_notopmost
        user32.SetWindowPos(
            wintypes.HWND(hwnd),
            ctypes.c_void_p(pos),
            0, 0, 0, 0,
            swp_nomove | swp_nosize | swp_noactivate,
        )
    except OSError:
        pass


def set_window_corner_round(hwnd: int, radius: int = 18) -> None:
    """用圆角矩形区域裁剪窗口外形，保证无边框窗口呈现圆角。"""
    _set_rgn_corner(hwnd, radius)


def _set_rgn_corner(hwnd: int, radius: int) -> None:
    try:
        user32 = ctypes.windll.user32
        gdi32 = ctypes.windll.gdi32

        rect = wintypes.RECT()
        user32.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(rect))
        w = rect.right - rect.left
        h = rect.bottom - rect.top

        rgn = gdi32.CreateRoundRectRgn(0, 0, w + 1, h + 1, radius * 2, radius * 2)
        user32.SetWindowRgn(wintypes.HWND(hwnd), rgn, True)
    except Exception:
        pass
