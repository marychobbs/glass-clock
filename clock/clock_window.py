# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Hao Ge (浩哥)

"""毛玻璃桌面时钟主窗口：时钟 / 正计时 / 倒计时，等比例拖拽缩放。"""

import datetime
import threading
import time
import winsound
from typing import Optional

from PySide6.QtCore import (
    Qt, QTimer, QPoint, QRectF, Signal, QEvent,
)
from PySide6.QtGui import (
    QAction, QActionGroup, QColor, QFont, QIcon, QLinearGradient, QPainter,
    QPainterPath, QPen, QPixmap,
)
from PySide6.QtWidgets import (
    QApplication, QHBoxLayout, QInputDialog, QLabel, QMenu, QSystemTrayIcon,
    QSlider, QWidget, QWidgetAction, QVBoxLayout,
)

from . import acrylic
from .autostart import is_autostart_enabled, set_autostart
from .config import Config
from .shortcut import create_desktop_shortcut

WEEKDAYS = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]

# 基准窗口尺寸与宽高比（拖拽时按此比例等比缩放）
BASE_W, BASE_H = 320, 172
RATIO = BASE_W / BASE_H
MIN_W, MAX_W = 120, 4000  # 下限保底，上限放开到很大（接近无限拖大）
EDGE = 22  # 四角命中热区宽度（像素），四角方块更容易按住

# 倒计时常用档位（分钟）
COUNTDOWN_PRESETS = [1, 5, 10, 30, 60]

# 计时状态机：未开始 / 运行中 / 已暂停 / 倒计时已结束
T_IDLE, T_RUNNING, T_PAUSED, T_DONE = "idle", "running", "paused", "done"


def _fmt_hms(seconds: float) -> str:
    """秒数 → HH:MM:SS。"""
    seconds = max(0, int(round(seconds)))
    h = seconds // 3600
    m = (seconds % 3600) // 60
    s = seconds % 60
    return f"{h:02d}:{m:02d}:{s:02d}"


def _draw_tray_icon() -> QIcon:
    """绘制一个简洁的圆形时钟托盘图标。"""
    pix = QPixmap(64, 64)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.Antialiasing)

    painter.setPen(QPen(QColor("#E8ECF2"), 4))
    painter.setBrush(QColor("#2B3040"))
    painter.drawEllipse(6, 6, 52, 52)

    painter.setPen(QPen(QColor("#FFFFFF"), 3))
    painter.drawLine(32, 32, 32, 18)
    painter.drawLine(32, 32, 44, 36)
    painter.end()

    return QIcon(pix)


class GlassClockWindow(QWidget):
    closed = Signal()

    def __init__(self, config: Config):
        super().__init__()
        self.config = config
        self._drag_pos: Optional[QPoint] = None
        self._press_global: Optional[QPoint] = None
        self._moved = False
        self._resizing = False
        self._corner: Optional[str] = None
        self._anchor = None  # 缩放时固定不动的对角锚点 (ax, ay)
        self._start_w = BASE_W
        self._start_global: Optional[QPoint] = None
        self._acrylic_applied = False
        self._hwnd: Optional[int] = None
        self._radius = 18.0
        self._bg_cache: Optional[QPixmap] = None
        self._cache_key = None

        # 到点提示音：循环长音，点击窗口任意位置停止
        self._alert_stop = threading.Event()
        self._alert_thread: Optional[threading.Thread] = None

        # 计时状态
        self._mode = self.config.get("mode")
        self._timer_state = T_IDLE
        # 正计时：_sw_elapsed 为暂停时累计秒数，_sw_start 为本段运行起点
        self._sw_elapsed = 0.0
        self._sw_start: Optional[float] = None
        # 倒计时：_cd_total 总时长，_cd_remain 定格剩余秒数，_cd_start 为本段运行起点
        self._cd_total = self.config.get("countdown_minutes") * 60
        self._cd_remain = self._cd_total
        self._cd_start: Optional[float] = None
        self._cd_done = False

        self._init_window()
        self._init_ui()
        self._init_menu()
        self._init_tray()
        self._restore_timer_state()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(250)
        self.refresh()
        self._refresh_timer_menu()
        self._apply_tray_visibility()

    # ------------------------------------------------------------------ 初始化

    def _init_window(self) -> None:
        self.setWindowFlags(
            Qt.FramelessWindowHint
            | Qt.Tool
            | Qt.WindowStaysOnTopHint
            | Qt.NoDropShadowWindowHint
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)

        w = self.config.get("width")
        h = self.config.get("height")
        self.resize(w, h)

        x = self.config.get("pos_x")
        y = self.config.get("pos_y")
        if x is not None and y is not None:
            self.move(x, y)
        else:
            self.move(70, 70)

        self._apply_always_on_top()

    def _init_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(6)
        root.setAlignment(Qt.AlignCenter)

        self.time_label = QLabel(self)
        self.time_label.setAlignment(Qt.AlignCenter)
        self.time_label.setObjectName("timeLabel")
        root.addWidget(self.time_label)

        self.date_label = QLabel(self)
        self.date_label.setAlignment(Qt.AlignCenter)
        self.date_label.setObjectName("dateLabel")
        root.addWidget(self.date_label)

        self._apply_font()
        self._apply_style()

    def _init_menu(self) -> None:
        self.menu = QMenu(self)
        self.menu.setStyleSheet(
            "QMenu{background:#232734;color:#E8ECF2;border:1px solid #3A4050;"
            "border-radius:10px;padding:6px;}"
            "QMenu::item{padding:6px 22px;border-radius:6px;}"
            "QMenu::item:selected{background:#3A4050;}"
            "QMenu::separator{height:1px;background:#3A4050;margin:6px 4px;}"
        )

        # 模式切换（互斥）
        mode_menu = self.menu.addMenu("显示模式")
        self._mode_group = QActionGroup(self)
        self._mode_group.setExclusive(True)
        self._mode_actions = {}
        for key, text in [("clock", "时钟"), ("stopwatch", "正计时"), ("countdown", "倒计时")]:
            act = QAction(text, self)
            act.setCheckable(True)
            act.setChecked(self._mode == key)
            act.triggered.connect(lambda _=False, k=key: self._set_mode(k))
            self._mode_group.addAction(act)
            mode_menu.addAction(act)
            self._mode_actions[key] = act

        # 倒计时档位
        cd_menu = self.menu.addMenu("倒计时时长")
        for minutes in COUNTDOWN_PRESETS:
            act = QAction(f"{minutes} 分钟", self)
            act.triggered.connect(lambda _=False, m=minutes: self._start_countdown(m))
            cd_menu.addAction(act)
        act_custom = QAction("自定义…", self)
        act_custom.triggered.connect(self._start_countdown_custom)
        cd_menu.addAction(act_custom)

        # 计时主操作：开始 / 暂停 / 继续 / 重新开始（文字随状态刷新）
        self.act_timer = QAction("开始", self)
        self.act_timer.triggered.connect(self._timer_main_action)
        self.menu.addAction(self.act_timer)

        # 复位计时
        act_reset = QAction("复位", self)
        act_reset.triggered.connect(lambda: (self._reset_timer(), self._refresh_timer_menu()))
        self.menu.addAction(act_reset)

        self.menu.addSeparator()

        # 唯一滑块：底板透明度（1 全透明，100 全黑）
        self.menu.addAction(self._make_slider_action(
            "透明度", self.config.get("opacity_slider"), self._set_opacity_slider))

        # 文字颜色
        color_menu = self.menu.addMenu("文字颜色")
        act_white = QAction("白色", self)
        act_white.setCheckable(True)
        act_white.setChecked(self.config.get("text_color") == "white")
        act_white.triggered.connect(lambda _=False: self._set_text_color("white"))
        color_menu.addAction(act_white)
        act_black = QAction("黑色", self)
        act_black.setCheckable(True)
        act_black.setChecked(self.config.get("text_color") == "black")
        act_black.triggered.connect(lambda _=False: self._set_text_color("black"))
        color_menu.addAction(act_black)

        self.menu.addSeparator()

        act_top = QAction("窗口置顶", self)
        act_top.setCheckable(True)
        act_top.setChecked(self.config.get("always_on_top"))
        act_top.toggled.connect(self._toggle_always_on_top)
        self.menu.addAction(act_top)

        act_sec = QAction("显示秒", self)
        act_sec.setCheckable(True)
        act_sec.setChecked(self.config.get("show_seconds"))
        act_sec.toggled.connect(self._toggle_show_seconds)
        self.menu.addAction(act_sec)

        act_date = QAction("显示日期", self)
        act_date.setCheckable(True)
        act_date.setChecked(self.config.get("show_date"))
        act_date.toggled.connect(self._toggle_show_date)
        self.menu.addAction(act_date)

        self.menu.addSeparator()

        act_auto = QAction("开机自启", self)
        act_auto.setCheckable(True)
        act_auto.setChecked(is_autostart_enabled())
        act_auto.toggled.connect(self._toggle_autostart)
        self.menu.addAction(act_auto)

        act_shortcut = QAction("创建桌面快捷方式", self)
        act_shortcut.triggered.connect(self._create_shortcut)
        self.menu.addAction(act_shortcut)

        act_hide_tray = QAction("隐藏托盘图标", self)
        act_hide_tray.setCheckable(True)
        act_hide_tray.setChecked(bool(self.config.get("hide_tray_icon")))
        act_hide_tray.toggled.connect(self._toggle_hide_tray)
        self.menu.addAction(act_hide_tray)

        act_quit = QAction("退出", self)
        act_quit.triggered.connect(self._quit)
        self.menu.addAction(act_quit)

    def _init_tray(self) -> None:
        self.tray = QSystemTrayIcon(self)
        self.tray.setIcon(_draw_tray_icon())
        self.tray.setToolTip("浩哥桌面时钟")
        self.tray.activated.connect(self._on_tray_activated)

        tray_menu = QMenu()
        self.tray_act_timer = QAction("开始", tray_menu)
        self.tray_act_timer.triggered.connect(self._timer_main_action)
        tray_menu.addAction(self.tray_act_timer)
        tray_menu.addSeparator()
        act_show = QAction("显示时钟", tray_menu)
        act_show.triggered.connect(self._show_window)
        tray_menu.addAction(act_show)
        act_hide = QAction("隐藏时钟", tray_menu)
        act_hide.triggered.connect(self._hide_window)
        tray_menu.addAction(act_hide)
        tray_menu.addSeparator()
        act_quit = QAction("退出", tray_menu)
        act_quit.triggered.connect(self._quit)
        tray_menu.addAction(act_quit)
        self.tray.setContextMenu(tray_menu)

        if not self.config.get("hide_tray_icon"):
            self.tray.show()

    def _make_slider_action(self, label: str, value: int, on_changed) -> QWidgetAction:
        container = QWidget()
        lay = QHBoxLayout(container)
        lay.setContentsMargins(14, 6, 14, 6)
        lay.setSpacing(10)

        lab = QLabel(label)
        lab.setFixedWidth(44)
        lab.setStyleSheet("color:#E8ECF2;")
        slider = QSlider(Qt.Horizontal)
        slider.setRange(1, 100)
        slider.setValue(int(value))
        slider.setStyleSheet(
            "QSlider::groove:horizontal{height:6px;background:#3A4050;border-radius:3px;}"
            "QSlider::handle:horizontal{width:14px;height:14px;margin:-5px 0;"
            "background:#E8ECF2;border-radius:7px;}"
        )
        slider.valueChanged.connect(on_changed)

        lay.addWidget(lab)
        lay.addWidget(slider, 1)

        action = QWidgetAction(self.menu)
        action.setDefaultWidget(container)
        return action

    # ------------------------------------------------------------------ 外观

    def _bg_alpha(self) -> int:
        """透明度滑块 1~100 → 底板 alpha 0~255（1 近全透明，100 全黑）。"""
        v = self.config.get("opacity_slider")
        return round(v / 100.0 * 255)

    def _apply_style(self) -> None:
        if self.config.get("text_color") == "black":
            time_color, date_color = "#111111", "#333333"
        else:
            time_color, date_color = "#FFFFFF", "#C6CEDB"
        # 倒计时结束时大字标红提示
        if self._mode == "countdown" and self._cd_done:
            time_color = "#FF5A5A"
        self.time_label.setStyleSheet(f"color:{time_color};")
        self.date_label.setStyleSheet(f"color:{date_color};")

    def _apply_font(self) -> None:
        scale = self.width() / BASE_W
        time_px = max(18, round(54 * scale))
        date_px = max(11, round(15 * scale))  # 日期回到原始小字号，随窗口等比
        time_font = QFont("Microsoft YaHei UI")
        time_font.setPixelSize(time_px)
        time_font.setWeight(QFont.Normal)
        self.time_label.setFont(time_font)

        date_font = QFont("Microsoft YaHei UI")
        date_font.setPixelSize(date_px)
        self.date_label.setFont(date_font)

    def _apply_always_on_top(self) -> None:
        flags = self.windowFlags()
        if self.config.get("always_on_top"):
            flags |= Qt.WindowStaysOnTopHint
        else:
            flags &= ~Qt.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        if self._hwnd is not None:
            acrylic.force_topmost(self._hwnd, bool(self.config.get("always_on_top")))
        self.show()

    # ------------------------------------------------------------------ 计时

    def _restore_timer_state(self) -> None:
        """启动时按保存的模式复位到“未开始”，运行时时间戳不持久化。"""
        self._reset_timer()

    def _reset_timer(self) -> None:
        """复位：清零正计时累计、倒计时回到总时长，状态置为未开始。"""
        self._stop_alert()
        self._sw_elapsed = 0.0
        self._sw_start = None
        self._cd_total = self.config.get("countdown_minutes") * 60
        self._cd_remain = self._cd_total
        self._cd_start = None
        self._cd_done = False
        self._timer_state = T_IDLE
        self._apply_style()
        self.refresh()

    def _set_mode(self, mode: str) -> None:
        self._mode = mode
        self.config.set("mode", mode)
        for key, act in self._mode_actions.items():
            act.setChecked(key == mode)
        self._reset_timer()
        self._refresh_timer_menu()

    def _start_countdown(self, minutes: int) -> None:
        self.config.set("countdown_minutes", minutes)
        self._set_mode("countdown")

    def _start_countdown_custom(self) -> None:
        minutes, ok = QInputDialog.getInt(
            self, "自定义倒计时", "倒计时分钟数：",
            self.config.get("countdown_minutes"), 1, 9999, 1,
        )
        if ok:
            self._start_countdown(minutes)

    # ------------------------------------------------------------------ 开始 / 暂停 / 继续

    def _timer_main_action(self) -> None:
        """菜单主按钮：开始 / 暂停 / 继续 / 重新开始。"""
        if self._mode not in ("stopwatch", "countdown"):
            return
        if self._timer_state == T_RUNNING:
            self._pause_timer()
        elif self._timer_state in (T_IDLE, T_PAUSED):
            self._resume_timer()
        elif self._timer_state == T_DONE:
            self._reset_timer()
            self._resume_timer()
        self._refresh_timer_menu()

    def _on_window_click(self) -> None:
        """窗口内左键单击：若提示音在响则先停止；计时模式下切换开始/暂停。"""
        if self._alert_playing():
            self._stop_alert()
            return
        if self._mode in ("stopwatch", "countdown"):
            self._timer_main_action()

    def _resume_timer(self) -> None:
        now = time.time()
        if self._mode == "stopwatch":
            self._sw_start = now
        else:
            self._cd_start = now
        self._timer_state = T_RUNNING
        self.refresh()

    def _pause_timer(self) -> None:
        now = time.time()
        if self._mode == "stopwatch":
            if self._sw_start is not None:
                self._sw_elapsed += now - self._sw_start
            self._sw_start = None
        else:
            if self._cd_start is not None:
                self._cd_remain -= now - self._cd_start
            self._cd_start = None
        self._timer_state = T_PAUSED
        self.refresh()

    def _play_alert(self) -> None:
        """到点提示音：循环播放长音，直到点击窗口任意位置手动停止。"""
        self._alert_stop.clear()

        def _beep() -> None:
            try:
                while not self._alert_stop.is_set():
                    winsound.Beep(1000, 500)  # 长音，延长提醒时长
                    self._alert_stop.wait(0.15)
            except Exception:
                pass

        self._alert_thread = threading.Thread(target=_beep, daemon=True)
        self._alert_thread.start()

    def _stop_alert(self) -> None:
        """停止正在循环的到点提示音。"""
        self._alert_stop.set()

    def _alert_playing(self) -> bool:
        return (
            self._alert_thread is not None
            and self._alert_thread.is_alive()
            and not self._alert_stop.is_set()
        )

    def _refresh_timer_menu(self) -> None:
        """根据计时状态更新菜单主按钮文字。"""
        if not hasattr(self, "act_timer"):
            return
        if self._mode not in ("stopwatch", "countdown"):
            text, enabled = "开始", False
        elif self._timer_state == T_RUNNING:
            text, enabled = "暂停", True
        elif self._timer_state == T_PAUSED:
            text, enabled = "继续", True
        elif self._timer_state == T_DONE:
            text, enabled = "重新开始", True
        else:
            text, enabled = "开始", True
        self.act_timer.setEnabled(enabled)
        self.act_timer.setText(text)
        if hasattr(self, "tray_act_timer"):
            self.tray_act_timer.setEnabled(enabled)
            self.tray_act_timer.setText(text)

    def _toggle_hide_tray(self, checked: bool) -> None:
        self.config.set("hide_tray_icon", checked)
        self._apply_tray_visibility()

    def _apply_tray_visibility(self) -> None:
        if not hasattr(self, "tray"):
            return
        if self.config.get("hide_tray_icon"):
            self.tray.hide()
        else:
            self.tray.show()

    # ------------------------------------------------------------------ 交互槽

    def _toggle_always_on_top(self, checked: bool) -> None:
        self.config.set("always_on_top", checked)
        self._apply_always_on_top()

    def _toggle_show_seconds(self, checked: bool) -> None:
        self.config.set("show_seconds", checked)
        self.refresh()

    def _toggle_show_date(self, checked: bool) -> None:
        self.config.set("show_date", checked)
        self.date_label.setVisible(checked)
        self.refresh()

    def _set_opacity_slider(self, value: int) -> None:
        self.config.set("opacity_slider", value)
        self._bg_cache = None
        self.update()

    def _set_text_color(self, color: str) -> None:
        self.config.set("text_color", color)
        self._apply_style()

    def _toggle_autostart(self, checked: bool) -> None:
        set_autostart(checked)
        self.config.set("autostart", checked)

    def _create_shortcut(self) -> None:
        try:
            lnk = create_desktop_shortcut()
            self.tray.showMessage("浩哥时钟", f"已在桌面创建快捷方式：{lnk.name}")
        except Exception as exc:
            self.tray.showMessage("浩哥时钟", f"创建快捷方式失败：{exc}")

    def _show_window(self) -> None:
        self.show()
        self.activateWindow()

    def _hide_window(self) -> None:
        self.hide()

    def _toggle_visible(self) -> None:
        if self.isVisible():
            self.hide()
        else:
            self.show()

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.DoubleClick:
            self._toggle_visible()

    def _quit(self) -> None:
        self._stop_alert()
        self.tray.hide()
        self.close()
        self.closed.emit()

    # ------------------------------------------------------------------ 事件

    def _ensure_bg_cache(self) -> QPixmap:
        dpr = max(1.0, float(self.devicePixelRatioF()))
        alpha = self._bg_alpha()
        key = (self.width(), self.height(), round(dpr, 2), alpha)
        if self._bg_cache is not None and self._cache_key == key:
            return self._bg_cache

        pw, ph = int(round(self.width() * dpr)), int(round(self.height() * dpr))
        pix = QPixmap(pw, ph)
        pix.setDevicePixelRatio(dpr)
        pix.fill(Qt.transparent)

        p = QPainter(pix)
        p.setRenderHint(QPainter.Antialiasing, True)

        rect = QRectF(1.0, 1.0, self.width() - 2.0, self.height() - 2.0)
        path = QPainterPath()
        path.addRoundedRect(rect, self._radius, self._radius)

        grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
        grad.setColorAt(0.0, QColor(22, 26, 38, alpha))
        grad.setColorAt(1.0, QColor(10, 13, 20, int(alpha * 0.8)))
        p.fillPath(path, grad)

        # 顶部高光描边（底板全透明时一并隐藏）
        if alpha > 12:
            rim = QLinearGradient(rect.topLeft(), rect.bottomRight())
            rim.setColorAt(0.0, QColor(255, 255, 255, 120))
            rim.setColorAt(0.45, QColor(255, 255, 255, 30))
            rim.setColorAt(1.0, QColor(255, 255, 255, 56))
            p.setPen(QPen(rim, 1.25))
            p.drawPath(path)
        p.end()

        self._bg_cache = pix
        self._cache_key = key
        return pix

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.drawPixmap(0, 0, self._ensure_bg_cache())

    def resizeEvent(self, event) -> None:
        self._bg_cache = None
        if hasattr(self, "time_label"):
            self._apply_font()
        # 窗口尺寸变化后，按新尺寸重建圆角裁剪区域，否则角落/边缘点击会错位
        if self._hwnd is not None:
            acrylic.set_window_corner_round(self._hwnd, radius=18)
        super().resizeEvent(event)
        self.update()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._acrylic_applied:
            hwnd = int(self.winId())
            self._hwnd = hwnd
            acrylic.enable_acrylic(hwnd, gradient_color=0x1E2230A8)
            acrylic.set_window_corner_round(hwnd, radius=18)
            acrylic.force_topmost(hwnd, bool(self.config.get("always_on_top")))
            self._acrylic_applied = True

    def contextMenuEvent(self, event) -> None:
        self.menu.exec(event.globalPos())

    def _hit_corner(self, pos: QPoint) -> Optional[str]:
        """命中四角之一，返回角标识 tl/tr/bl/br；未命中返回 None。"""
        e = EDGE
        left = pos.x() <= e
        right = pos.x() >= self.width() - e
        top = pos.y() <= e
        bottom = pos.y() >= self.height() - e
        if left and top:
            return "tl"
        if right and top:
            return "tr"
        if left and bottom:
            return "bl"
        if right and bottom:
            return "br"
        return None

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self._press_global = event.globalPosition().toPoint()
            self._moved = False
            pos = event.position().toPoint()
            corner = self._hit_corner(pos)
            if corner:
                self._resizing = True
                self._corner = corner
                ox, oy, ow, oh = self.x(), self.y(), self.width(), self.height()
                # 固定不动的对角锚点
                if corner == "br":
                    self._anchor = (ox, oy)
                elif corner == "bl":
                    self._anchor = (ox + ow, oy)
                elif corner == "tr":
                    self._anchor = (ox, oy + oh)
                else:  # tl
                    self._anchor = (ox + ow, oy + oh)
                self._start_w = ow
                self._start_global = event.globalPosition().toPoint()
            else:
                self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event) -> None:
        if self._resizing and event.buttons() & Qt.LeftButton:
            g = event.globalPosition().toPoint()
            ax, ay = self._anchor
            dx = g.x() - self._start_global.x()
            if self._corner in ("bl", "tl"):  # 向左拖
                new_w = self._start_w - dx
            else:
                new_w = self._start_w + dx
            new_w = min(MAX_W, max(MIN_W, new_w))
            new_h = round(new_w / RATIO)  # 固定宽高比等比缩放
            if self._corner == "br":
                nx, ny = ax, ay
            elif self._corner == "bl":
                nx, ny = ax - new_w, ay
            elif self._corner == "tr":
                nx, ny = ax, ay - new_h
            else:  # tl
                nx, ny = ax - new_w, ay - new_h
            self.setGeometry(nx, ny, new_w, new_h)
            event.accept()
            return

        if self._drag_pos is not None and event.buttons() & Qt.LeftButton:
            # 位移超过阈值才算拖拽移动，否则视为单击
            if self._press_global is not None:
                g = event.globalPosition().toPoint()
                if (g - self._press_global).manhattanLength() > 4:
                    self._moved = True
            if self._moved:
                self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()
            return

        # 悬停四角切换对应方向的缩放光标
        corner = self._hit_corner(event.position().toPoint())
        if corner in ("tl", "br"):
            self.setCursor(Qt.SizeFDiagCursor)
        elif corner in ("tr", "bl"):
            self.setCursor(Qt.SizeBDiagCursor)
        else:
            self.setCursor(Qt.ArrowCursor)

    def mouseReleaseEvent(self, event) -> None:
        was_resizing = self._resizing
        was_moved = self._moved
        self._resizing = False
        self._corner = None
        self._anchor = None
        self._start_global = None
        self._drag_pos = None
        self._press_global = None
        self._moved = False

        # 左键、未拖角、未拖动窗口 → 视为窗口内单击，触发开始/暂停（或停止提示音）
        if (
            event.button() == Qt.LeftButton
            and not was_resizing
            and not was_moved
        ):
            self._on_window_click()

    def mouseDoubleClickEvent(self, event) -> None:
        # 已移除双击隐藏窗口功能：双击不做任何操作
        event.accept()

    def closeEvent(self, event) -> None:
        self.config.set("pos_x", self.x())
        self.config.set("pos_y", self.y())
        self.config.set("width", self.width())
        self.config.set("height", self.height())
        super().closeEvent(event)

    # ------------------------------------------------------------------ 刷新

    def refresh(self) -> None:
        now = datetime.datetime.now()
        t = time.time()

        if self._mode == "stopwatch":
            if self._timer_state == T_RUNNING and self._sw_start is not None:
                elapsed = self._sw_elapsed + (t - self._sw_start)
            else:
                elapsed = self._sw_elapsed
            text = _fmt_hms(elapsed)
        elif self._mode == "countdown":
            if self._timer_state == T_RUNNING and self._cd_start is not None:
                remain = self._cd_remain - (t - self._cd_start)
            else:
                remain = self._cd_remain
            if remain <= 0:
                remain = 0
                if not self._cd_done:
                    self._cd_done = True
                    self._timer_state = T_DONE
                    self._cd_remain = 0.0
                    self._cd_start = None
                    self._apply_style()
                    self._play_alert()
                    if hasattr(self, "tray") and self.tray.isVisible():
                        self.tray.showMessage("浩哥时钟", "倒计时结束")
                    self._refresh_timer_menu()
            text = _fmt_hms(remain)
        else:
            text = now.strftime("%H:%M:%S" if self.config.get("show_seconds") else "%H:%M")

        self.time_label.setText(text)

        if self.config.get("show_date"):
            weekday = WEEKDAYS[now.weekday()]
            self.date_label.setText(f"{now.year}年{now.month}月{now.day}日  {weekday}")
