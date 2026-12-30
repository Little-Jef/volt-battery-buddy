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
WARDROBE = [("auto", "Holiday auto"), ("none", "Just Volt"), ("santa", "Santa"),
            ("hacker", "Hacker"), ("party", "Party"), ("witch", "Witch"),
            ("explorer", "Explorer"), ("chef", "Little chef"), ("aviator", "Aviator"),
            ("stargazer", "Stargazer"), ("raincoat", "Rainy day"), ("scarf", "Cozy scarf"),
            ("gardener", "Garden pal"), ("artist", "Little artist"), ("dreamer", "Cloud dreamer")]
MILESTONES = {"aviator": ("pets", 5, "Give Volt 5 cuddles"),
              "stargazer": ("plays", 3, "Finish 3 play sessions"),
              "raincoat": ("treats", 3, "Share 3 treats"),
              "scarf": ("days", 2, "Visit Volt on 2 days")}
STORIES = {
    "auto": "A little seasonal surprise, picked by the calendar.",
    "none": "Just Volt, exactly as he is.",
    "santa": "A soft hat and a festive coat for delivering holiday cheer.",
    "hacker": "Cozy code, glowing glasses, and one very small hoodie.",
    "party": "A bright little hat and bunting for celebrating the everyday.",
    "witch": "A pocket-sized potion, a dash of mischief, and a pinch of magic.",
    "explorer": "A well-loved field hat and a satchel for tiny discoveries.",
    "chef": "A flour-dusted toque and an apron made for sweet experiments.",
    "aviator": "Cloud-blue goggles and a scarf for imaginary adventures.",
    "stargazer": "A constellation cape for collecting wishes after dark.",
    "raincoat": "A sunny little raincoat for puddle-filled adventures.",
    "scarf": "A knitted scarf, made for slow mornings and warm company.",
    "gardener": "A flower crown and an apron for growing little joys.",
    "artist": "A paint-speckled smock and a beret full of ideas.",
    "dreamer": "A moonlit nightcap for the softest of daydreams.",
}
GARMENT_COLORS = {"santa": ("#d94f5d", "#8d334d"),
                  "witch": ("#744579", "#4b325b"),
                  "chef": ("#fff4e8", "#dbb9a8"),
                  "gardener": ("#a9d8a4", "#538a72"),
                  "artist": ("#e6c6d9", "#a4749f"),
                  "dreamer": ("#d5e0fa", "#8197c5"),
                  "raincoat": ("#f5d166", "#b58140"),
                  "stargazer": ("#5f4b91", "#a997d5")}
COVERS_BOLT = frozenset(GARMENT_COLORS)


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


def star(p, x, y, radius, color):
    points = [QPointF(x + math.sin(i * math.pi / 5) * radius * (1 if i % 2 == 0 else 0.43),
                      y - math.cos(i * math.pi / 5) * radius * (1 if i % 2 == 0 else 0.43))
              for i in range(10)]
    p.setPen(NO_PEN)
    p.setBrush(QColor(color))
    p.drawPolygon(QPolygonF(points))


def flower(p, x, y, color, size=3):
    p.setPen(NO_PEN)
    p.setBrush(QColor(color))
    for angle in range(0, 360, 72):
        radians = math.radians(angle)
        p.drawEllipse(QPointF(x + math.cos(radians) * size,
                              y + math.sin(radians) * size), size * 0.64, size * 0.64)
    p.setBrush(QColor("#ffe6a2"))
    p.drawEllipse(QPointF(x, y), size * 0.55, size * 0.55)


def draw_body_accessory(p, outfit, v):
    """Costume details follow the body rather than Volt's moving head."""
    if outfit not in GARMENT_COLORS and outfit not in ("party", "explorer", "aviator", "scarf"):
        return
    p.save()
    x = v["turn"] * 3
    p.translate(x, 0)
    if outfit == "explorer":
        p.setPen(pen("#674c40", 7))
        p.drawLine(QPointF(-19, -51), QPointF(16, -12))
        p.setPen(pen("#e0b87c", 3.2))
        p.drawLine(QPointF(-19, -51), QPointF(16, -12))
        p.setPen(pen("#694936", 1.3))
        p.setBrush(QColor("#b7794f"))
        p.drawRoundedRect(QRectF(6, -24, 19, 16), 4, 4)
        p.setBrush(QColor("#d79d67"))
        p.drawRoundedRect(QRectF(6, -24, 19, 7), 3, 3)
        p.setPen(pen("#ffe19d", 1.8))
        p.drawLine(QPointF(15, -20), QPointF(15, -16))
    elif outfit in GARMENT_COLORS:
        fill, edge = GARMENT_COLORS[outfit]
        garment = QPainterPath(QPointF(-18, -50))
        garment.quadTo(QPointF(0, -42), QPointF(18, -50))
        garment.quadTo(QPointF(29, -33), QPointF(24, -10))
        garment.quadTo(QPointF(0, 0), QPointF(-24, -10))
        garment.quadTo(QPointF(-29, -33), QPointF(-18, -50))
        garment.closeSubpath()
        p.setPen(pen(edge, 1.5))
        p.setBrush(QColor(fill))
        p.drawPath(garment)
        if outfit == "santa":
            p.setPen(pen("#fff4e8", 4))
            p.drawLine(QPointF(-19, -12), QPointF(19, -12))
            p.setPen(pen("#733a4b", 5))
            p.drawLine(QPointF(-21, -25), QPointF(21, -25))
            p.setPen(pen("#ffe3a2", 1.8))
            p.setBrush(QColor("#c98a50"))
            p.drawRoundedRect(QRectF(-4, -28, 8, 7), 1, 1)
            p.setPen(NO_PEN)
            p.setBrush(QColor("#fff4e8"))
            for y in (-40, -34):
                p.drawEllipse(QPointF(0, y), 1.7, 1.7)
        elif outfit == "witch":
            p.setPen(pen("#c78fae", 2))
            p.drawLine(QPointF(-17, -34), QPointF(17, -25))
            p.setBrush(QColor("#ffcc8d"))
            p.drawEllipse(QPointF(0, -30), 3.2, 3.2)
            p.setPen(pen("#553958", 1.2))
            p.setBrush(QColor("#b9e5cc"))
            p.drawRoundedRect(QRectF(8, -20, 9, 10), 2, 2)
            p.setBrush(QColor("#e7bd8a"))
            p.drawRect(QRectF(10, -23, 5, 3))
            star(p, 12.5, -15, 2, "#f7e9ae")
        elif outfit == "chef":
            p.setPen(pen("#d89788", 2))
            p.drawLine(QPointF(-15, -43), QPointF(-19, -32))
            p.drawLine(QPointF(15, -43), QPointF(19, -32))
            p.setBrush(QColor("#f5d4cb"))
            p.drawRoundedRect(QRectF(-10, -26, 20, 12), 3, 3)
            flower(p, 0, -21, "#e98293", 2.4)
        elif outfit == "gardener":
            p.setPen(pen("#6ea88a", 1.4))
            p.setBrush(QColor("#d5ecd0"))
            p.drawRoundedRect(QRectF(-12, -27, 24, 14), 3, 3)
            p.setPen(pen("#55956d", 1.8))
            p.drawLine(QPointF(0, -16), QPointF(0, -24))
            p.drawLine(QPointF(0, -20), QPointF(-4, -23))
            p.drawLine(QPointF(0, -21), QPointF(4, -24))
            flower(p, -15, -39, "#ffd2df", 2.1)
        elif outfit == "artist":
            p.setPen(pen("#b184a5", 1.3))
            p.setBrush(QColor("#f5e1e9"))
            p.drawRoundedRect(QRectF(-12, -25, 24, 13), 3, 3)
            for dx, dy, color in ((-7, -21, "#f18e9d"), (0, -18, "#75bfc9"),
                                  (7, -22, "#f3ca74"), (14, -33, "#a988dd")):
                p.setPen(NO_PEN)
                p.setBrush(QColor(color))
                p.drawEllipse(QPointF(dx, dy), 2.3, 2.3)
        elif outfit == "dreamer":
            p.setPen(pen("#9cadd2", 1.3))
            p.drawLine(QPointF(0, -43), QPointF(0, -12))
            for y in (-37, -28, -19):
                p.setBrush(QColor("#fff5d5"))
                p.drawEllipse(QPointF(3, y), 1.5, 1.5)
            star(p, -13, -27, 3.5, "#fff0b0")
            star(p, 14, -35, 2.8, "#fff0b0")
        elif outfit == "raincoat":
            p.setPen(pen("#d6a64c", 1.3))
            p.drawLine(QPointF(0, -44), QPointF(0, -9))
            p.setBrush(QColor("#fff1b1"))
            for y in (-36, -27, -18):
                p.drawEllipse(QPointF(3, y), 1.4, 1.4)
            p.drawRoundedRect(QRectF(-19, -23, 12, 8), 2, 2)
            p.drawRoundedRect(QRectF(7, -23, 12, 8), 2, 2)
        else:
            p.setPen(pen("#bea9e9", 1))
            p.drawLine(QPointF(-10, -30), QPointF(2, -22))
            p.drawLine(QPointF(2, -22), QPointF(12, -32))
            for sx, sy, size in ((-10, -30, 2.6), (2, -22, 3.3), (12, -32, 2.5),
                                 (-14, -14, 2), (13, -13, 2)):
                star(p, sx, sy, size, "#ffe8a6")
    elif outfit == "party":
        p.setPen(pen("#dfb3df", 1.8))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(-24, -52, 48, 23), 190 * 16, 160 * 16)
        for dx, dy, color in ((-15, -39, "#ffabc8"), (-5, -34, "#ffe49a"),
                              (5, -34, "#99e1ec"), (15, -39, "#ffabc8")):
            p.setPen(NO_PEN)
            p.setBrush(QColor(color))
            p.drawPolygon(QPolygonF([QPointF(dx - 4, dy), QPointF(dx + 4, dy),
                                      QPointF(dx, dy + 8)]))
    elif outfit in ("scarf", "aviator"):
        edge, color, stripe = (("#9b4c6f", "#e883a9", "#ffcbda") if outfit == "scarf" else
                               ("#a15e3f", "#e9a365", "#ffe0a6"))
        p.setPen(pen(edge, 1.5))
        p.setBrush(QColor(color))
        p.drawRoundedRect(QRectF(8, -39, 12, 30), 4, 4)
        p.drawRoundedRect(QRectF(-24, -51, 48, 14), 7, 7)
        p.setPen(pen(stripe, 1.7))
        for y in (-33, -27, -21, -15):
            p.drawLine(QPointF(10, y), QPointF(18, y))
        p.drawLine(QPointF(-18, -44), QPointF(18, -44))
        p.setPen(pen(edge, 1.2))
        for x in (10, 14, 18):
            p.drawLine(QPointF(x, -10), QPointF(x, -6))
    p.restore()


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
    elif outfit in ("explorer", "chef", "aviator", "stargazer", "raincoat",
                    "gardener", "artist", "dreamer"):
        p.save()
        p.translate(v["turn"] * 4, -25)
        draw_companion_accessory(p, outfit)
        p.restore()


def draw_companion_accessory(p, outfit):
    p.setPen(pen("#514361", 1.4))
    if outfit == "explorer":
        p.setBrush(QColor("#cba769"))
        p.drawRoundedRect(QRectF(-19, -18, 38, 20), 8, 8)
        p.drawEllipse(QRectF(-27, -4, 54, 9))
        p.setPen(pen("#80563e", 4))
        p.drawLine(QPointF(-17, -6), QPointF(17, -6))
        p.setPen(pen("#ffe3a2", 1.3))
        p.setBrush(QColor("#f3ca78"))
        p.drawEllipse(QPointF(12, -7), 3.5, 3.5)
        p.setPen(pen("#846147", 1))
        p.drawLine(QPointF(12, -9), QPointF(12, -5))
    elif outfit == "chef":
        p.setBrush(QColor("#fffaf1"))
        for x, y, size in ((-13, -16, 8), (-5, -20, 9), (5, -20, 9), (13, -16, 8)):
            p.drawEllipse(QPointF(x, y), size, size)
        p.drawRoundedRect(QRectF(-19, -13, 38, 15), 4, 4)
        p.setPen(pen("#e5c7bb", 1))
        for x in (-10, 0, 10):
            p.drawLine(QPointF(x, -10), QPointF(x, -3))
        p.setPen(pen("#e28c8d", 2))
        p.drawLine(QPointF(-15, 0), QPointF(15, 0))
    elif outfit == "aviator":
        p.setBrush(QColor("#9e6d50"))
        p.drawRoundedRect(QRectF(-24, -13, 48, 17), 7, 7)
        p.setPen(pen("#ead1a0", 2))
        p.drawLine(QPointF(-22, -6), QPointF(22, -6))
        p.setPen(pen("#6b4c45", 2.5))
        p.setBrush(QColor("#8fdbe9"))
        for x in (-12, 12):
            p.drawEllipse(QPointF(x, -7), 8, 7)
            p.setPen(pen("#e8ffff", 1.6))
            p.drawLine(QPointF(x - 4, -9), QPointF(x - 1, -12))
            p.setPen(pen("#6b4c45", 2.5))
        p.drawLine(QPointF(-4, -7), QPointF(4, -7))
    elif outfit == "stargazer":
        p.setBrush(QColor("#594385"))
        path = QPainterPath(QPointF(-22, 1))
        path.quadTo(QPointF(-12, -12), QPointF(-7, -31))
        path.quadTo(QPointF(2, -39), QPointF(13, -32))
        path.quadTo(QPointF(4, -31), QPointF(4, -26))
        path.quadTo(QPointF(12, -12), QPointF(21, 1))
        path.closeSubpath()
        p.drawPath(path)
        p.setPen(pen("#c6a9ec", 3))
        p.drawLine(QPointF(-19, 0), QPointF(19, 0))
        star(p, -2, -19, 5, "#ffe8a6")
        star(p, 9, -8, 2.8, "#ffe8a6")
    elif outfit == "raincoat":
        p.setBrush(QColor("#f5d365"))
        p.drawRoundedRect(QRectF(-22, -20, 44, 22), 10, 10)
        p.setBrush(QColor("#ffe9a4"))
        p.drawEllipse(QRectF(-27, -4, 54, 9))
        p.setPen(pen("#b8e4ed", 2))
        p.drawLine(QPointF(-10, -13), QPointF(-12, -9))
        p.drawLine(QPointF(10, -15), QPointF(8, -11))
    elif outfit == "gardener":
        p.setPen(pen("#5a9671", 3))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(-26, -13, 52, 23), 0, 180 * 16)
        for x, y, color in ((-20, -3, "#ffbdcf"), (-10, -9, "#fff1bd"),
                            (0, -11, "#f8acc9"), (10, -9, "#fff1bd"),
                            (20, -3, "#ffbdcf")):
            flower(p, x, y, color, 3)
    elif outfit == "artist":
        p.setBrush(QColor("#b75c83"))
        beret = QPainterPath(QPointF(-24, -1))
        beret.cubicTo(QPointF(-29, -11), QPointF(-16, -23), QPointF(1, -21))
        beret.cubicTo(QPointF(19, -22), QPointF(28, -13), QPointF(20, -2))
        beret.quadTo(QPointF(0, 4), QPointF(-24, -1))
        p.drawPath(beret)
        p.setPen(pen("#e69cbc", 2))
        p.drawArc(QRectF(-14, -18, 23, 10), 25 * 16, 110 * 16)
        p.setPen(pen("#71445f", 2))
        p.drawLine(QPointF(1, -21), QPointF(3, -25))
        p.setPen(pen("#e9c483", 3))
        p.drawLine(QPointF(12, -19), QPointF(22, -29))
        p.setPen(pen("#e989a4", 2))
        p.drawPoint(QPointF(22, -29))
    elif outfit == "dreamer":
        p.setBrush(QColor("#6679b1"))
        cap = QPainterPath(QPointF(-21, 1))
        cap.quadTo(QPointF(-20, -23), QPointF(-8, -29))
        cap.cubicTo(QPointF(0, -38), QPointF(20, -32), QPointF(25, -17))
        cap.quadTo(QPointF(13, -22), QPointF(8, -21))
        cap.quadTo(QPointF(14, -9), QPointF(21, 1))
        cap.closeSubpath()
        p.drawPath(cap)
        p.setPen(pen("#c8d5fa", 4))
        p.drawLine(QPointF(-19, 0), QPointF(19, 0))
        p.setPen(NO_PEN)
        p.setBrush(QColor("#fff0bf"))
        p.drawEllipse(QPointF(25, -17), 4, 4)
        star(p, -5, -16, 4, "#fff0bf")
        star(p, 7, -25, 2.6, "#fff0bf")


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
