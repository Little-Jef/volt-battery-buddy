"""The dashboard's colors and icons."""
from pathlib import Path

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

import volt_buddy

STYLE = """
QDialog#dashboard { background: #101019; color: #eef0f8; }
QWidget { color: #eef0f8; font-size: 13px; }
QWidget#sidebar { background: #181725; border-right: 1px solid #312d43; }
QLabel#brand { color: #f8f2ff; font-size: 25px; font-weight: 800; }
QLabel#eyebrow { color: #c1a8f4; font-size: 10px; font-weight: 700; }
QLabel#pageTitle { color: #faf6ff; font-size: 27px; font-weight: 700; }
QLabel#muted { color: #b1aec0; font-size: 12px; }
QLabel#sectionTitle { color: #f6f1fc; font-size: 16px; font-weight: 700; }
QLabel#status { color: #c9b8ff; padding: 3px 0; }
QLabel#dim { color: #a5aabd; font-size: 12px; }
QLabel#value { color: #f7f6fc; font-size: 24px; font-weight: 700; }
QLabel#heroTitle { color: #fffaff; font-size: 30px; font-weight: 800; }
QLabel#heroNote { color: #e3d8f6; font-size: 13px; }
QLabel#heroPill { color: #f3eaff; background: #534170; border: 1px solid #796499;
                  border-radius: 9px; padding: 5px 10px; font-size: 11px; font-weight: 700; }
QLabel#metricLabel { color: #bcb4cd; font-size: 11px; font-weight: 700; }
QLabel#metricValue { color: #fcf8ff; font-size: 23px; font-weight: 700; }
QLabel#metricHint { color: #aca8bb; font-size: 11px; }
QLabel#countdownValue { color: #fcf8ff; font-size: 40px; font-weight: 700; }
QLabel#accentText { color: #cbb5ff; font-size: 16px; font-weight: 700; }
QFrame#card { background: #1d1b2b; border: 1px solid #363147; border-radius: 14px; }
QFrame#card QLabel, QFrame#card QCheckBox { background: transparent; }
QFrame#metricCard { background: #211e30; border: 1px solid #3b344f; border-radius: 13px; }
QFrame#metricCard QLabel { background: transparent; }
QProgressBar#metricBar { background: #373044; border: 0; border-radius: 2px; max-height: 4px; }
QProgressBar#metricBar::chunk { background: #bc9af3; border-radius: 2px; }
QProgressBar#needBar { background: #302d40; border: 0; border-radius: 5px; min-height: 10px;
                       max-height: 10px; text-align: center; }
QProgressBar#needBar::chunk { background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                              stop:0 #9a79d1, stop:1 #d0b2ff); border-radius: 5px; }
QPushButton#careAction { text-align: left; padding: 11px 10px; min-height: 28px; }
QPushButton#careAction:checked { border: 1px solid #d2baff; }
QLabel#careStatus { color: #d4c1f4; background: #29233a; border: 1px solid #443752;
                    border-radius: 9px; padding: 9px 12px; }
QFrame#hero QLabel { background: transparent; }
QFrame#hero QLabel#heroPill { background: #534170; }
QWidget#controlsPage { background: #1d202d; border: 1px solid #303445; border-radius: 12px; }
QListWidget#navigation { background: transparent; border: 0; outline: 0; padding: 0; }
QListWidget#navigation::item { color: #b5b9c9; border-radius: 8px; padding: 10px 12px; }
QListWidget#navigation::item:hover { background: #292b3c; color: #ffffff; }
QListWidget#navigation::item:selected { background: #45375c; color: #f8efff; }
QScrollArea { border: 0; background: transparent; }
QScrollArea > QWidget > QWidget { background: transparent; }
QPushButton { background: #303344; border: 1px solid #3c4053; border-radius: 7px;
              padding: 8px 12px; color: #f2f1f8; }
QPushButton:hover { background: #3d4055; border-color: #77718d; }
QPushButton:focus { border-color: #c9b8ff; }
QPushButton:pressed { background: #504762; }
QPushButton:checked, QPushButton#primary { background: #bca3f4; color: #1b1528;
                                          border-color: #bca3f4; font-weight: 700; }
QPushButton#primary:hover { background: #d0bfff; }
QPushButton:disabled { background: #242632; color: #75798b; border-color: #343643; }
QToolButton { background: #262236; border: 1px solid #49405b; border-radius: 12px;
              padding: 8px; color: #f2f1f8; }
QToolButton:hover { background: #38304b; border-color: #bca3f4; }
QToolButton:checked { background: #49365f; border: 2px solid #cbb1ff; }
QToolButton:disabled { color: #8f899f; background: #1b1925; }
QLineEdit, QDateTimeEdit, QSpinBox, QListWidget#dataList {
    background: #151721; border: 1px solid #383b4c; border-radius: 7px;
    padding: 8px; selection-background-color: #615282; }
QLineEdit:focus, QDateTimeEdit:focus, QListWidget:focus { border-color: #bca3f4; }
QListWidget#dataList::item { padding: 6px; border-radius: 5px; }
QListWidget#dataList::item:selected { background: #4a3f60; }
QCheckBox { spacing: 9px; padding: 3px 0; }
QCheckBox::indicator { width: 14px; height: 14px; background: #14131d; border: 1px solid #8a849f;
                       border-radius: 4px; }
QCheckBox::indicator:hover, QCheckBox:focus::indicator { border-color: #d2baff; }
QCheckBox::indicator:checked { background: #bca3f4; border-color: #bca3f4; }
QCheckBox::indicator:disabled { border-color: #45414f; }
QScrollBar:vertical { background: transparent; width: 9px; margin: 0; }
QScrollBar::handle:vertical { background: #515366; border-radius: 4px; min-height: 28px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
"""


def navigation_icon(title):
    image = QPixmap(20, 20)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor("#c5b2e5"), 1.5, cap=Qt.PenCapStyle.RoundCap,
                        join=Qt.PenJoinStyle.RoundJoin))
    if title == "Overview":
        for x, y in ((3, 3), (11, 3), (3, 11), (11, 11)):
            painter.drawRoundedRect(QRectF(x, y, 5, 5), 1, 1)
    elif title == "Productivity":
        painter.drawRoundedRect(QRectF(3, 3, 14, 14), 3, 3)
        painter.drawPolyline(QPointF(6, 10), QPointF(9, 13), QPointF(14, 7))
    elif title == "Reminders":
        painter.drawEllipse(QRectF(3, 3, 14, 14))
        painter.drawPolyline(QPointF(10, 6), QPointF(10, 10), QPointF(13, 12))
    elif title == "System":
        painter.drawPolyline(QPointF(2, 11), QPointF(6, 11), QPointF(8, 6),
                             QPointF(11, 15), QPointF(13, 10), QPointF(18, 10))
    elif title == "History & privacy":
        path = QPainterPath(QPointF(10, 2))
        path.lineTo(16, 5)
        path.lineTo(16, 10)
        path.quadTo(16, 15, 10, 18)
        path.quadTo(4, 15, 4, 10)
        path.lineTo(4, 5)
        path.closeSubpath()
        painter.drawPath(path)
    elif title == "Battery":
        painter.drawRoundedRect(QRectF(3, 5, 13, 10), 2, 2)
        painter.drawLine(QPointF(18, 8), QPointF(18, 12))
        painter.drawPolyline(QPointF(10, 7), QPointF(8, 11), QPointF(11, 11), QPointF(9, 13))
    elif title == "Computer":
        painter.drawRoundedRect(QRectF(2, 3, 16, 11), 2, 2)
        painter.drawLine(QPointF(10, 14), QPointF(10, 17))
        painter.drawLine(QPointF(6, 17), QPointF(14, 17))
    elif title == "Care & play":  # a heart
        path = QPainterPath(QPointF(10, 17))
        path.cubicTo(QPointF(-2, 9), QPointF(5, -1), QPointF(10, 6))
        path.cubicTo(QPointF(15, -1), QPointF(22, 9), QPointF(10, 17))
        painter.drawPath(path)
    elif title == "Wardrobe":  # a T-shirt
        painter.drawPolygon(*(QPointF(x, y) for x, y in (
            (7, 3), (2, 6), (4, 10), (6, 9), (6, 17), (14, 17), (14, 9), (16, 10), (18, 6), (13, 3),
            (10, 5))))
    else:
        painter.drawEllipse(QRectF(4, 4, 12, 12))
        painter.drawEllipse(QRectF(8, 8, 4, 4))
        for x1, y1, x2, y2 in ((10, 2, 10, 4), (10, 16, 10, 18),
                               (2, 10, 4, 10), (16, 10, 18, 10)):
            painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))
    painter.end()
    return QIcon(image)


def volt_face_icon(size=40):
    image = QPixmap(str(Path(volt_buddy.__file__).with_name("volt.png")))
    if image.isNull():
        return QPixmap()
    return image.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation)
