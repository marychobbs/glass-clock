# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Hao Ge (浩哥)

"""生成应用图标 assets/app.ico（深蓝磨砂表盘 + 白色指针）。

重建：``python make_icon.py``（需要 Pillow；运行主程序本身不需要）。
产出：
- ``assets/app.png``  图标预览图
- ``assets/app.ico``  程序 / 托盘图标（多尺寸）
"""

import math
import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication

app = QApplication(sys.argv)

S = 256


def draw_dial() -> QPixmap:
    """深色磨砂表盘（程序 / 托盘图标）。"""
    pix = QPixmap(S, S)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing, True)

    # 表盘深色圆角底
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(28, 32, 44))
    p.drawRoundedRect(16, 16, S - 32, S - 32, 56, 56)

    # 刻度点
    p.setPen(QPen(QColor("#E8ECF2"), 6))
    for i in range(12):
        ang = i * 30
        r = 88
        x = S // 2 + r * math.cos(math.radians(ang - 90))
        y = S // 2 + r * math.sin(math.radians(ang - 90))
        p.drawPoint(x, y)

    # 指针：时针 10 点、分针 2 点
    p.setPen(QPen(QColor("#FFFFFF"), 13, Qt.SolidLine, Qt.RoundCap))
    p.drawLine(S // 2, S // 2, S // 2 - 30, S // 2 - 28)
    p.drawLine(S // 2, S // 2, S // 2 + 36, S // 2 - 14)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#FFFFFF"))
    p.drawEllipse(S // 2 - 9, S // 2 - 9, 18, 18)
    p.end()
    return pix


def main() -> None:
    assets_dir = Path(__file__).resolve().parent / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)

    dial = draw_dial()
    dial.save(str(assets_dir / "app.png"))
    from PIL import Image
    Image.open(assets_dir / "app.png").save(
        assets_dir / "app.ico",
        sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print("Icon saved to", assets_dir)


if __name__ == "__main__":
    main()
