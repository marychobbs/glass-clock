# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Hao Ge (浩哥)

"""配置持久化：把窗口位置、外观等偏好存到 %APPDATA%\\GlassClock\\config.json。"""

import json
import os
from pathlib import Path

APP_DIR = Path(os.environ.get("APPDATA", Path.home())) / "GlassClock"
CONFIG_FILE = APP_DIR / "config.json"

DEFAULTS = {
    "pos_x": None,            # 窗口位置（None 表示首次启动左上）
    "pos_y": None,
    "width": 320,
    "height": 172,
    "always_on_top": True,
    "opacity_slider": 92,     # 底板背景透明度 1~100：1 全透明，100 全黑
    "text_color": "white",    # white / black
    "show_seconds": True,
    "show_date": True,
    "autostart": False,
    "mode": "clock",          # clock / stopwatch / countdown
    "countdown_minutes": 10,  # 倒计时默认时长（分钟）
    "hide_tray_icon": True,   # 默认隐藏系统托盘图标
}


class Config:
    def __init__(self):
        self._data = dict(DEFAULTS)
        self.load()

    def load(self) -> None:
        try:
            if CONFIG_FILE.exists():
                saved = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
                if isinstance(saved, dict):
                    self._data.update({k: v for k, v in saved.items() if k in DEFAULTS})
        except (OSError, json.JSONDecodeError):
            pass

    def save(self) -> None:
        try:
            APP_DIR.mkdir(parents=True, exist_ok=True)
            CONFIG_FILE.write_text(
                json.dumps(self._data, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except OSError:
            pass

    def get(self, key: str):
        return self._data.get(key, DEFAULTS.get(key))

    def set(self, key: str, value) -> None:
        self._data[key] = value
        self.save()
