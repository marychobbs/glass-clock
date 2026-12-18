# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Hao Ge (浩哥)

"""浩哥桌面时钟 —— 毛玻璃风格桌面小工具入口。"""

import sys

from PySide6.QtWidgets import QApplication

from clock.config import Config
from clock.clock_window import GlassClockWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("GlassClock")
    app.setQuitOnLastWindowClosed(False)  # 关闭窗口后驻留托盘

    config = Config()
    window = GlassClockWindow(config)
    window.show()

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
