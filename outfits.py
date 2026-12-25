"""What Volt wears. Hats are drawn around the middle of his head, clothes around his feet."""
import math
import random

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import (QBrush, QColor, QFont, QLinearGradient, QPainterPath, QPen, QPolygonF)

NEON, BLACK, SEAM = QColor("#50fa7b"), QColor("#1b1d27"), QColor("#5a5f7a")
RED, DARK_RED, SNOW = QColor("#e8384f"), QColor("#a81f38"), QColor("#f8f8f2")
NO_PEN = Qt.PenStyle.NoPen
SLEEVES = {"hacker": (SEAM, BLACK)}
HOODED = ("hacker",)


def for_today(day):
    """What the calendar calls for, or None."""
    date = (day.month, day.day)
    if (12, 1) <= date <= (12, 26):
        return "santa"
    if date in ((12, 31), (1, 1)):
        return "party"
    if (10, 24) <= date <= (10, 31):
        return "witch"
    return None


def greeting(day):
    return {(12, 24): "Merry Xmas Eve!", (12, 25): "Merry Christmas!", (12, 31): "Almost midnight!",
            (1, 1): "Happy new year!", (10, 31): "Happy Halloween!"}.get((day.month, day.day))


def pen(color, width):
    return QPen(QColor(color), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin)


def terminal_font(font):
    font.setFamily("DejaVu Sans Mono")
    font.setStyleHint(QFont.StyleHint.Monospace)


# --- clothes ----------------------------------------------------------------
def draw_clothes(p, outfit, v):
    if outfit != "hacker":
        return
    cloth = QLinearGradient(0, -62, 0, -4)
    cloth.setColorAt(0, QColor("#2b2e3d"))
    cloth.setColorAt(1, BLACK)
    p.setPen(pen(SEAM, 1.2))
    p.setBrush(QBrush(cloth))
    p.drawEllipse(QPointF(0, -32), 28.5, 28)
    x = v["turn"] * 4
    pocket = QPainterPath(QPointF(x - 11, -19))
    pocket.lineTo(x + 11, -19)
    pocket.lineTo(x + 16, -8)
    pocket.quadTo(QPointF(x, -4), QPointF(x - 16, -8))
    pocket.closeSubpath()
    p.setBrush(QColor("#232634"))
    p.drawPath(pocket)
    p.setPen(pen("#d5d8e6", 1.5))  # hood strings, swinging a little
    for side in (-1, 1):
        end = QPointF(x + side * 12 + v["swing"] * 0.12, -36)
        p.drawLine(QPointF(x + side * 10, -47), end)
        p.drawPoint(end + QPointF(0, 1.5))
    bolt = QPolygonF([QPointF(x + a * 0.8, -31 + b * 0.75) for a, b in
                      ((3, -12), (-7, 2), (-1, 2), (-3, 12), (7, -3), (1, -3))])
    glow = QColor(NEON)
    glow.setAlpha(60)
    p.setPen(pen(glow, 4))
    p.setBrush(NEON)
    p.drawPolygon(bolt)
    p.setPen(NO_PEN)
    p.setBrush(QColor("#f1fa8c") if v["glow"] > 0.5 else NEON)
    p.drawPolygon(bolt)


# --- on his head ------------------------------------------------------------
def draw_hood(p, outfit, v):
    """Over the head but under the face, with holes for his ears."""
    if outfit not in HOODED:
        return
    hood, face = QPainterPath(), QPainterPath()
    hood.addEllipse(QPointF(0, 0), 40, 34)
    face.addEllipse(QPointF(v["turn"] * 7, 5), 31, 24)
    cloth = QLinearGradient(0, -34, 0, 34)
    cloth.setColorAt(0, QColor("#33364a"))
    cloth.setColorAt(1, BLACK)
    p.setPen(pen(SEAM, 1.2))
    p.setBrush(QBrush(cloth))
    p.drawPath(hood.subtracted(face))


def draw_headphones(p, outfit, v):
    """For when there's music. Drawn before his hat, so that goes over the band."""
    wide, high = (41, 36) if outfit in HOODED else (37.5, 33)
    x = v["turn"] * 3
    band = QPainterPath(QPointF(-wide, 0))
    band.cubicTo(QPointF(-wide, -high * 1.32), QPointF(wide, -high * 1.32), QPointF(wide, 0))
    p.setBrush(Qt.BrushStyle.NoBrush)
    for color, width in ((BLACK, 6), ("#8be9fd", 3.2)):
        p.setPen(pen(color, width))
        p.drawPath(band)
    for side in (-1, 1):
        cup = QRectF(side * wide - 6 + x, -10, 12, 23)
        p.setPen(pen(BLACK, 1.4))
        p.setBrush(QColor("#ff79c6"))
        p.drawRoundedRect(cup, 5.5, 5.5)
        p.setPen(NO_PEN)
        p.setBrush(QColor(255, 255, 255, 110))
        p.drawRoundedRect(QRectF(cup.left() + 3, cup.top() + 4, 2.6, 9), 1.3, 1.3)


def draw_headwear(p, outfit, v, clock, hacking):
    if outfit == "hacker":
        draw_glasses(p, v, clock, hacking)
    elif outfit in ("santa", "party", "witch"):
        p.save()
        p.translate(v["turn"] * 4, -25)
        p.rotate(-5)
        if outfit != "santa":  # small enough to fit under his sign
            p.scale(0.86, 0.86)
        {"santa": draw_santa_hat, "party": draw_party_hat, "witch": draw_witch_hat}[outfit](p, v)
        p.restore()


def draw_santa_hat(p, v):
    # The tip is loose: it lags like his ears do, and hangs down even when he's upside down.
    lag = max(min(v["ear_r"], 45), -45)
    tip = QPointF(41 + v["lean"] * 0.2 - lag * 0.12,
                  -11 + 13 * math.cos(math.radians(v["spin"])) + lag * 0.3)
    red = QLinearGradient(-20, 0, 40, 0)
    red.setColorAt(0, RED)
    red.setColorAt(1, DARK_RED)
    hat = QPainterPath(QPointF(-20, 0))
    hat.cubicTo(QPointF(-18, -15), QPointF(-8, -27), QPointF(8, -26))
    hat.cubicTo(QPointF(25, -26), QPointF(39, -19), tip + QPointF(3, -3))
    hat.lineTo(tip + QPointF(-4, -1))
    hat.cubicTo(QPointF(31, -11), QPointF(25, -13), QPointF(20, -12))
    hat.quadTo(QPointF(21, -6), QPointF(20, 0))
    hat.closeSubpath()
    p.setPen(pen("#8c1a30", 1.4))
    p.setBrush(QBrush(red))
    p.drawPath(hat)
    p.setPen(pen("#8c1a30", 1.3))  # the crease where it folds over
    fold = QPainterPath(QPointF(20, -12))
    fold.quadTo(QPointF(15, -14), QPointF(11, -19))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(fold)
    p.setPen(NO_PEN)
    for color, grow, drop in (("#cfd6ea", 0.6, 1), (SNOW, 0, 0)):  # fluffy, with a soft shadow
        p.setBrush(QColor(color))
        for i in range(7):
            x = -20 + i * 6.7
            p.drawEllipse(QPointF(x, drop + 1 - 2.2 * math.cos(x / 14)), 5.4 + grow, 5 + grow)
        p.drawEllipse(tip + QPointF(0, 3 + drop), 6.5 + grow, 6.5 + grow)


def draw_party_hat(p, _v):
    cone = QPolygonF([QPointF(-15, 1), QPointF(3, -27), QPointF(16, 1)])
    p.setPen(NO_PEN)
    p.setBrush(QColor("#8be9fd"))
    p.drawPolygon(cone)
    path = QPainterPath()
    path.addPolygon(cone)
    p.save()
    p.setClipPath(path, Qt.ClipOperation.IntersectClip)
    p.setPen(pen("#ff79c6", 4))
    for y in (-20, -9, 2):
        p.drawLine(QPointF(-20, y + 5), QPointF(20, y - 5))
    p.restore()
    p.setPen(NO_PEN)
    p.setBrush(QColor("#f1fa8c"))
    p.drawEllipse(QPointF(3, -27), 4.5, 4.5)


def draw_witch_hat(p, _v):
    p.setPen(pen(SEAM, 1.2))
    p.setBrush(QColor("#2a2140"))
    hat = QPainterPath(QPointF(-17, 0))
    hat.quadTo(QPointF(-6, -14), QPointF(-2, -26))
    hat.quadTo(QPointF(8, -27), QPointF(15, -20))
    hat.quadTo(QPointF(8, -19), QPointF(17, 0))
    hat.closeSubpath()
    p.drawPath(hat)
    p.drawEllipse(QPointF(0, 1), 29, 5)
    p.setPen(NO_PEN)
    p.setBrush(QColor("#ffb86c"))
    p.drawRoundedRect(QRectF(-15, -7, 30, 5), 1, 1)


def draw_glasses(p, v, clock, hacking):
    p.save()
    p.translate(v["turn"] * 8, -3)  # they move with his face
    lenses = [QRectF(side * 14.5 - 12, -10.5, 24, 21) for side in (-1, 1)]
    tint = QColor(8, 20, 12, 225) if hacking else QColor(80, 250, 123, 38)
    for lens in lenses:
        p.setPen(NO_PEN)
        p.setBrush(tint)
        p.drawRoundedRect(lens, 6, 6)
        if hacking:  # code raining down the lenses
            p.save()
            p.setClipRect(lens, Qt.ClipOperation.IntersectClip)
            font = QFont(p.font())
            terminal_font(font)
            font.setPixelSize(7)
            p.setFont(font)
            for column in range(4):
                for row in range(4):
                    y = (row * 7 + clock * (17 + column % 3 * 6)) % 28 - 2
                    color = QColor(NEON)
                    color.setAlpha(255 if row == 0 else 130)
                    p.setPen(color)
                    p.drawText(QPointF(lens.left() + 2 + column * 5.5, lens.top() + y),
                               "10110100"[(row * 3 + column + int(clock * 3)) % 8])
            p.restore()
        else:  # a glint
            p.setPen(pen(QColor(255, 255, 255, 120), 1.6))
            p.drawLine(lens.topLeft() + QPointF(4, 7), lens.topLeft() + QPointF(8, 3))
        p.setPen(pen(BLACK, 4))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(lens, 6, 6)
        p.setPen(pen(NEON, 1.9))
        p.drawRoundedRect(lens, 6, 6)
    p.drawLine(QPointF(-2.5, -2), QPointF(2.5, -2))
    p.restore()


# --- his sign ---------------------------------------------------------------
def decorate_sign(p, outfit):
    if outfit == "santa":  # a little snow settled on top
        p.setPen(NO_PEN)
        p.setBrush(SNOW)
        settle = random.Random(4)
        for i in range(17):
            x = -56 + i * 7
            p.drawEllipse(QPointF(x, -27.5), 5, settle.uniform(1.6, 3.4))
