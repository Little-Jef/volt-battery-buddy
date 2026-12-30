"""The menu that unfolds next to Volt when you right-click him."""
import math
from collections import namedtuple

from PyQt6.QtCore import (QEasingCurve, QPointF, QRectF, QSize, Qt, QVariantAnimation, pyqtSignal)
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtWidgets import QWidget

# on is None for something he does, or True/False for a switch, which leaves the menu open
Item = namedtuple("Item", "name icon run on enabled children", defaults=(None, True, None))

CARD, EDGE, RAISED = QColor("#282a36"), QColor("#6272a4"), QColor("#3f4258")
INK, DIM, PURPLE = QColor("#f8f8f2"), QColor("#b6bfdb"), QColor("#bd93f9")
WIDTH, ROW, GAP, HEADER, PAD = 224, 34, 11, 50, 7
EDGE_ROOM, TAIL = 18, 9  # space for the shadow, and how far the pointer sticks out
CENTER = Qt.AlignmentFlag.AlignVCenter


def ease(kind, t):
    return QEasingCurve(kind).valueForProgress(min(max(t, 0.0), 1.0))


def draw_icon(p, name, color):
    """A line drawing around (0, 0), about 16 pixels across."""
    p.setPen(QPen(color, 1.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                  Qt.PenJoinStyle.RoundJoin))
    p.setBrush(Qt.BrushStyle.NoBrush)
    path = QPainterPath()

    def line(*points):
        path.moveTo(*points[0])
        for point in points[1:]:
            path.lineTo(*point)

    if name == "trick":  # a sparkle
        path.moveTo(0, -8)
        for x, y in ((8, 0), (0, 8), (-8, 0), (0, -8)):
            path.quadTo(QPointF(0, 0), QPointF(x, y))
    elif name == "bug":
        path.addEllipse(QPointF(0, 2), 4, 5.5)
        line((-2, -4), (-4, -7))
        line((2, -4), (4, -7))
        for y in (0, 4):
            line((-4, y), (-7.5, y - 1))
            line((4, y), (7.5, y - 1))
    elif name == "chase":  # a mouse pointer
        line((-5, -7), (-5, 6), (-1.5, 2.8), (1, 8), (3.4, 6.8), (1, 1.8), (5.5, 1.5), (-5, -7))
    elif name == "nap":  # a moon
        moon, bite = QPainterPath(), QPainterPath()
        moon.addEllipse(QPointF(-0.5, 0), 7.2, 7.2)
        bite.addEllipse(QPointF(3.6, -2.8), 6, 6)
        path = moon.subtracted(bite)
    elif name == "wake":  # a sun
        path.addEllipse(QPointF(0, 0), 3.6, 3.6)
        for i in range(8):
            x, y = math.cos(i * math.tau / 8), math.sin(i * math.tau / 8)
            line((x * 6, y * 6), (x * 8, y * 8))
    elif name == "quiet":  # a bell, crossed out
        path.moveTo(-6, 4)
        path.cubicTo(-3, 1, -5, -6, 0, -6.5)
        path.cubicTo(5, -6, 3, 1, 6, 4)
        path.closeSubpath()
        line((-1.5, 7), (1.5, 7))
        line((-7, -7), (7, 7))
    elif name == "stay":  # a map pin
        path.moveTo(0, 8)
        path.cubicTo(-9, -1, -5, -8, 0, -8)
        path.cubicTo(5, -8, 9, -1, 0, 8)
        path.addEllipse(QPointF(0, -2.5), 1.8, 1.8)
    elif name == "focus":  # a clock
        path.addEllipse(QPointF(0, 0), 7.5, 7.5)
        line((0, -4.2), (0, 0), (3, 2))
    elif name == "battery":
        path.addRoundedRect(QRectF(-8, -4.5, 14, 9), 2, 2)
        line((8, -1.5), (8, 1.5))
        line((-5, -1.5), (-5, 1.5))
        line((-2, -1.5), (-2, 1.5))
    elif name in ("minimize", "return"):
        way = 1 if name == "minimize" else -1
        line((-7, 7), (7, 7))
        line((0, -7 if way > 0 else 3), (0, 3 if way > 0 else -7))
        line((-4, -way), (0, 3 if way > 0 else -7), (4, -way)) if way > 0 else \
            line((-4, -3), (0, -7), (4, -3))
    elif name == "outfit":  # a T-shirt
        line((-3, -7), (-8, -4), (-6, 0), (-4, -1), (-4, 7), (4, 7), (4, -1), (6, 0), (8, -4), (3, -7))
        path.moveTo(-3, -7)
        path.quadTo(QPointF(0, -3), QPointF(3, -7))
    elif name == "screen":  # a monitor
        path.addRoundedRect(QRectF(-8, -7, 16, 11), 2, 2)
        line((0, 4), (0, 7))
        line((-4, 7), (4, 7))
    elif name == "quit":
        line((0, -8), (0, -1))
        path.arcMoveTo(QRectF(-7, -6, 14, 14), 50)
        path.arcTo(QRectF(-7, -6, 14, 14), 50, -280)
    p.drawPath(path)


class Flyout(QWidget):
    def __init__(self, title, items, parent_menu):
        super().__init__(parent_menu)
        self.title = title
        self.items = items
        self.parent_menu = parent_menu
        self.pointed = None
        self.width_value = 176
        self.setFixedSize(self.width_value, HEADER + ROW * len(items) + PAD)
        self.setMouseTracking(True)

    def point_at(self, row):
        self.pointed = row
        self.setCursor(Qt.CursorShape.ArrowCursor if row is None
                       else Qt.CursorShape.PointingHandCursor)
        self.update()

    def row_at(self, spot):
        x = spot.x()
        y = spot.y() - HEADER
        if 0 <= x <= self.width_value and 0 <= y < ROW * len(self.items):
            row = int(y // ROW)
            return row if self.items[row].enabled else None
        return None

    def mouseMoveEvent(self, event):
        self.point_at(self.row_at(event.position()))

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return
        row = self.row_at(event.position())
        self.parent_menu.choose_flyout(row)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        body = QRectF(0, 0, self.width_value,
                      HEADER + ROW * len(self.items) + PAD)
        p.setPen(QPen(EDGE, 1.2))
        p.setBrush(CARD)
        p.drawRoundedRect(body, 14, 14)
        font = p.font()
        font.setPixelSize(12)
        font.setBold(True)
        p.setFont(font)
        p.setPen(PURPLE)
        p.drawText(QRectF(14, 8, self.width_value - 28, 28), CENTER, self.title.upper())
        p.setPen(QPen(RAISED, 1))
        p.drawLine(QPointF(14, HEADER), QPointF(self.width_value - 14, HEADER))
        font.setBold(False)
        font.setPixelSize(13)
        p.setFont(font)
        for index, item in enumerate(self.items):
            top = HEADER + index * ROW
            if index == self.pointed:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(RAISED)
                p.drawRoundedRect(QRectF(7, top + 1, self.width_value - 14, ROW - 2), 8, 8)
                p.setBrush(PURPLE)
                p.drawRoundedRect(QRectF(7, top + 9, 3, ROW - 18), 1.5, 1.5)
            p.setPen(INK if item.enabled else DIM)
            p.drawText(QRectF(18, top, self.width_value - 36, ROW), CENTER, item.name)


class Menu(QWidget):
    closed = pyqtSignal()  # as soon as it starts to fold away

    def __init__(self, title, note, groups):
        super().__init__(None, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_NoMouseReplay)  # a click outside only closes it
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle("Volt menu")
        self.setMouseTracking(True)
        self.title, self.note = title, note
        self.items, self.tops, self.lines = [], [], []
        y = HEADER + PAD
        for group in groups:
            if self.items:
                self.lines.append(y + GAP / 2)
                y += GAP
            for item in group:
                self.items.append(item)
                self.tops.append(y)
                y += ROW
        self.tall = y + PAD
        self.menu_height = math.ceil(self.tall) + 2 * EDGE_ROOM
        self.setFixedSize(WIDTH + 2 * EDGE_ROOM, self.menu_height)
        self.on = [item.on for item in self.items]
        self.knobs = [float(bool(item.on)) for item in self.items]
        self.pointed = None        # which row the mouse is on
        self.glow, self.lit = 0.0, 0.0  # where the highlight is, and how visible
        self.leaving = False
        self.right_side, self.tail = True, self.tall / 2
        self.card = None
        self.flyout = None
        self.flyout_row = None
        self.flyout_keyboard = False
        self.card_offset = 0
        self.open_area = None
        self.unfold = self.motion(300, self.update)
        self.glide = self.motion(130, self.slide)
        self.flick = self.motion(150, self.slide_knobs)

    def motion(self, milliseconds, changed):
        a = QVariantAnimation(self)
        a.setDuration(milliseconds)
        a.setStartValue(0.0)
        a.setEndValue(1.0)
        a.valueChanged.connect(lambda _value: changed())
        return a

    # --- opening and closing --------------------------------------------
    def open_beside(self, spot, reach, area):
        """Unfold next to a spot, on whichever side has room."""
        self.open_area = area
        self.right_side = spot.x() + reach + self.width() - EDGE_ROOM <= area.right()
        x = spot.x() + (reach if self.right_side else -reach - WIDTH)
        x = min(max(x, area.left() + 4), area.right() - WIDTH - 4)
        y = min(max(spot.y() - self.tall / 2, area.top() + 6), area.bottom() - self.tall - 6)
        self.tail = min(max(spot.y() - y, 26), self.tall - 26)
        self.move(round(x) - EDGE_ROOM, round(y) - EDGE_ROOM)
        self.show()
        self.unfold.start()

    def fold(self):
        if self.leaving:
            return
        self.leaving = True
        self.close_flyout()
        self.unfold.stop()
        self.unfold.setDuration(130)
        self.unfold.finished.connect(self.close)
        self.unfold.start()
        self.closed.emit()

    def hideEvent(self, _event):
        self.close_flyout()
        self.unfold.stop()
        if not self.leaving:  # something else closed it
            self.leaving = True
            self.closed.emit()
        self.deleteLater()

    # --- choosing -------------------------------------------------------
    def row_at(self, spot):
        x, y = spot.x() - EDGE_ROOM - self.card_offset, spot.y() - EDGE_ROOM
        if 0 <= x <= WIDTH:
            for i, top in enumerate(self.tops):
                if top <= y < top + ROW and self.items[i].enabled:
                    return i
        return None

    def point_at(self, row):
        if row == self.pointed:
            if row is not None and self.items[row].children and self.flyout is None:
                self.open_flyout(row)
            return
        self.from_glow, self.from_lit = self.glow, self.lit
        if row is not None and self.pointed is None:
            self.from_glow = self.tops[row]  # appears in place instead of flying in
        self.pointed = row
        self.setCursor(Qt.CursorShape.ArrowCursor if row is None
                       else Qt.CursorShape.PointingHandCursor)
        self.glide.stop()
        self.glide.start()
        if row is not None and self.items[row].children:
            self.open_flyout(row)
        elif self.flyout is not None:
            self.close_flyout()

    def close_flyout(self):
        if self.flyout is not None:
            self.flyout.hide()
            self.flyout.deleteLater()
            self.flyout = None
            self.flyout_row = None
            self.flyout_keyboard = False
            x = self.x() + self.card_offset
            self.card_offset = 0
            self.setFixedSize(WIDTH + 2 * EDGE_ROOM, self.menu_height)
            self.move(x, self.y())
            self.update()

    def open_flyout(self, row):
        if self.flyout_row == row and self.flyout is not None:
            return
        self.close_flyout()
        item = self.items[row]
        flyout = Flyout(item.name, item.children, self)
        self.flyout = flyout
        self.flyout_row = row
        card_left = self.x() + EDGE_ROOM
        right_room = self.open_area.right() - (card_left + WIDTH) if self.open_area else flyout.width()
        left_room = card_left - self.open_area.left() if self.open_area else 0
        on_right = right_room >= flyout.width() or right_room >= left_room
        self.card_offset = 0 if on_right else flyout.width()
        x = self.x() - self.card_offset
        new_width = WIDTH + 2 * EDGE_ROOM + flyout.width()
        new_height = max(self.menu_height, flyout.height() + 2 * EDGE_ROOM)
        y = self.y()
        if self.open_area is not None:
            x = min(max(x, self.open_area.left()), self.open_area.right() - new_width + 1)
            y = min(max(y, self.open_area.top()), self.open_area.bottom() - new_height + 1)
        self.setFixedSize(new_width, new_height)
        self.move(round(x), round(y))
        y = min(max(EDGE_ROOM + self.tops[row] - HEADER, EDGE_ROOM),
                self.height() - EDGE_ROOM - flyout.height())
        flyout.move(EDGE_ROOM + (WIDTH if on_right else 0), round(y))
        flyout.show()
        self.update()

    def choose_flyout(self, row):
        if self.flyout is None or row is None or not self.flyout.items[row].enabled:
            return
        item = self.flyout.items[row]
        self.fold()
        item.run()

    def slide(self):
        t = ease(QEasingCurve.Type.OutCubic, self.glide.currentValue())
        goal = self.from_glow if self.pointed is None else self.tops[self.pointed]
        self.glow = self.from_glow + (goal - self.from_glow) * t
        self.lit = self.from_lit + ((self.pointed is not None) - self.from_lit) * t
        self.update()

    def slide_knobs(self):
        t = ease(QEasingCurve.Type.OutCubic, self.flick.currentValue())
        self.knobs = [a + (float(bool(on)) - a) * t for a, on in zip(self.from_knobs, self.on)]
        self.update()

    def choose(self, row):
        if self.leaving or row is None:
            return
        item = self.items[row]
        if item.children:
            self.open_flyout(row)
            return
        if item.on is None:
            self.fold()
            item.run()
            return
        self.on[row] = not self.on[row]
        self.from_knobs = list(self.knobs)
        self.flick.stop()
        self.flick.start()
        item.run(self.on[row])

    def mouseMoveEvent(self, event):
        self.point_at(self.row_at(event.position()))

    def leaveEvent(self, _event):
        self.point_at(None)

    def mousePressEvent(self, event):
        card = QRectF(EDGE_ROOM + self.card_offset, EDGE_ROOM, WIDTH, self.tall)
        if not card.contains(event.position()):
            self.fold()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.choose(self.row_at(event.position()))

    def contextMenuEvent(self, event):
        event.accept()

    def keyPressEvent(self, event):
        key = event.key()
        if key == Qt.Key.Key_Escape:
            if self.flyout_keyboard:
                self.close_flyout()
            else:
                self.fold()
        elif self.flyout_keyboard and self.flyout is not None:
            if key == Qt.Key.Key_Left:
                self.close_flyout()
            elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
                self.choose_flyout(self.flyout.pointed)
            elif key in (Qt.Key.Key_Down, Qt.Key.Key_Up):
                rows = [i for i, item in enumerate(self.flyout.items) if item.enabled]
                if rows:
                    step = 1 if key == Qt.Key.Key_Down else -1
                    at = (rows.index(self.flyout.pointed) + step
                          if self.flyout.pointed in rows else min(step, 0))
                    self.flyout.point_at(rows[at % len(rows)])
        elif key == Qt.Key.Key_Right and self.pointed is not None and self.items[self.pointed].children:
            self.open_flyout(self.pointed)
            self.flyout_keyboard = True
            self.flyout.point_at(next((i for i, item in enumerate(self.flyout.items)
                                       if item.enabled), None))
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            if self.pointed is not None and self.items[self.pointed].children:
                self.open_flyout(self.pointed)
                self.flyout_keyboard = True
                self.flyout.point_at(next((i for i, item in enumerate(self.flyout.items)
                                           if item.enabled), None))
            else:
                self.choose(self.pointed)
        elif key in (Qt.Key.Key_Down, Qt.Key.Key_Up):
            rows = [i for i, item in enumerate(self.items) if item.enabled]
            step = 1 if key == Qt.Key.Key_Down else -1
            at = rows.index(self.pointed) + step if self.pointed in rows else min(step, 0)
            self.point_at(rows[at % len(rows)])

    # --- drawing --------------------------------------------------------
    def outline(self):
        path, tail = QPainterPath(), QPainterPath()
        path.addRoundedRect(QRectF(0, 0, WIDTH, self.tall), 14, 14)
        x, way = (0, -1) if self.right_side else (WIDTH, 1)
        tail.moveTo(x - way * 2, self.tail - 9)
        tail.quadTo(QPointF(x + way * 2, self.tail - 3), QPointF(x + way * TAIL, self.tail))
        tail.quadTo(QPointF(x + way * 2, self.tail + 3), QPointF(x - way * 2, self.tail + 9))
        tail.closeSubpath()
        return path.united(tail)

    def draw_card(self):
        """The parts that never change, saved as one picture."""
        ratio = self.devicePixelRatioF()
        self.card = QPixmap(QSize(WIDTH + 2 * EDGE_ROOM, self.menu_height) * ratio)
        self.card.setDevicePixelRatio(ratio)
        self.card.fill(Qt.GlobalColor.transparent)
        p = QPainter(self.card)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(EDGE_ROOM, EDGE_ROOM)
        shape = self.outline()
        p.save()
        p.translate(0, 4)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for width in range(22, 0, -3):  # a soft shadow, darker towards the middle
            p.setPen(QPen(QColor(0, 0, 0, 14), width, Qt.PenStyle.SolidLine,
                          Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            p.drawPath(shape)
        p.restore()
        p.setPen(QPen(EDGE, 1.2))
        p.setBrush(CARD)
        p.drawPath(shape)
        font = p.font()
        font.setPixelSize(15)
        font.setBold(True)
        p.setFont(font)
        p.setPen(INK)
        p.drawText(QRectF(18, 9, 180, 22), CENTER, self.title)
        font.setPixelSize(12)
        font.setBold(False)
        p.setFont(font)
        p.setPen(DIM)
        p.drawText(QRectF(18, 28, WIDTH - 30, 18), CENTER, self.note)
        p.setPen(QPen(RAISED, 1))
        for y in (HEADER + 1, *self.lines):
            p.drawLine(QPointF(14, y), QPointF(WIDTH - 14, y))
        p.end()

    def paintEvent(self, _event):
        if self.card is None:
            self.draw_card()
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        t = self.unfold.currentValue()
        t = 1.0 if t is None else t
        if self.leaving:
            size = 1 - 0.12 * ease(QEasingCurve.Type.InCubic, t)
            p.setOpacity(1 - t)
        else:
            size = 0.55 + 0.45 * ease(QEasingCurve.Type.OutBack, t)
            p.setOpacity(ease(QEasingCurve.Type.OutCubic, t * 1.8))
        tip = QPointF(self.card_offset + EDGE_ROOM + (0 if self.right_side else WIDTH),
                      EDGE_ROOM + self.tail)
        p.translate(tip)  # it grows out of the pointer, towards Volt
        p.scale(min(size, 1.04), min(size, 1.04))
        p.translate(-tip)
        p.drawPixmap(self.card_offset, 0, self.card)
        p.translate(self.card_offset + EDGE_ROOM, EDGE_ROOM)
        seen = p.opacity()
        if self.lit > 0.01:
            p.setOpacity(seen * self.lit)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(RAISED)
            p.drawRoundedRect(QRectF(7, self.glow + 1, WIDTH - 14, ROW - 2), 8, 8)
            p.setBrush(PURPLE)
            p.drawRoundedRect(QRectF(7, self.glow + 9, 3, ROW - 18), 1.5, 1.5)
        font = p.font()
        font.setPixelSize(13)
        p.setFont(font)
        for i, (item, top) in enumerate(zip(self.items, self.tops)):
            arrive = 1.0 if self.leaving else ease(QEasingCurve.Type.OutCubic,
                                                   (t - 0.045 * i) / 0.55)
            p.setOpacity(seen * arrive * (1 if item.enabled else 0.4))
            p.save()
            p.translate((1 - arrive) * (-14 if self.right_side else 14), top + ROW / 2)
            p.save()
            p.translate(28, 0)
            draw_icon(p, item.icon, PURPLE if i == self.pointed else DIM)
            p.restore()
            p.setPen(INK)
            p.drawText(QRectF(48, -ROW / 2, WIDTH - 60, ROW), CENTER, item.name)
            if item.children:
                p.setPen(QPen(PURPLE if i == self.pointed else DIM, 1.6,
                              Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                              Qt.PenJoinStyle.RoundJoin))
                p.drawPolyline(QPointF(WIDTH - 24, -4), QPointF(WIDTH - 18, 0),
                               QPointF(WIDTH - 24, 4))
            if item.on is not None:
                self.draw_switch(p, self.knobs[i])
            p.restore()

    @staticmethod
    def draw_switch(p, amount):
        box = QRectF(WIDTH - 50, -9, 32, 18)
        p.setPen(QPen(PURPLE if amount > 0.5 else DIM, 1.4))
        p.setBrush(PURPLE if amount > 0.5 else CARD)
        p.drawRoundedRect(box, 9, 9)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(CARD if amount > 0.5 else DIM)
        p.drawEllipse(QPointF(box.left() + 9 + 14 * amount, 0), 5.5, 5.5)
