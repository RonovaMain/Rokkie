"""Все значки нарисованы кодом (QPainter) в стиле Material — внешних картинок нет."""
from __future__ import annotations

import math

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QBrush, QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap, QPolygonF

from . import theme


# ─────────────── фирменный значок: мусорная корзина с длинной тенью ───────────────

def _can_path() -> QPainterPath:
    body = QPainterPath()
    body.moveTo(28, 39)
    body.lineTo(72, 39)
    body.lineTo(69, 76.5)
    body.quadTo(68.7, 80, 65, 80)
    body.lineTo(35, 80)
    body.quadTo(31.3, 80, 31, 76.5)
    body.closeSubpath()
    slots = QPainterPath()
    for x in (38.5, 48.0, 57.5):
        slots.addRoundedRect(QRectF(x, 47, 4, 26), 2, 2)
    body = body.subtracted(slots)
    lid = QPainterPath()
    lid.addRoundedRect(QRectF(23, 28, 54, 8), 4, 4)
    return body.united(lid)


def paint_app_icon(p: QPainter, size: float) -> None:
    """Рисует логотип Rokkie в квадрате size×size."""
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(size / 100.0, size / 100.0)
    bg = QPainterPath()
    bg.addRoundedRect(QRectF(0, 0, 100, 100), 23, 23)
    p.fillPath(bg, QColor("#00A896"))
    p.setClipPath(bg)
    shape = _can_path()
    handle = QPainterPath()
    handle.addRoundedRect(QRectF(41, 19, 18, 12), 4, 4)
    handle_hole = QPainterPath()
    handle_hole.addRoundedRect(QRectF(45, 23, 10, 8), 2, 2)
    handle = handle.subtracted(handle_hole)
    full = shape.united(handle)
    shadow = QColor("#00796B")
    for k in range(60, 0, -1):                         # длинная диагональная тень
        p.fillPath(full.translated(k * 0.85, k * 0.85), shadow)
    p.fillPath(full, QColor("#FFFFFF"))
    p.restore()


def app_pixmap(size: int) -> QPixmap:
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    paint_app_icon(p, size)
    p.end()
    return pm


def app_icon() -> QIcon:
    ic = QIcon()
    for s in (16, 24, 32, 48, 64, 128, 256):
        ic.addPixmap(app_pixmap(s))
    return ic


# ─────────────── значки интерфейса (сетка 24×24) ───────────────

def _star(path: QPainterPath, cx: float, cy: float, r: float) -> None:
    path.moveTo(cx, cy - r)
    path.quadTo(cx, cy, cx + r, cy)
    path.quadTo(cx, cy, cx, cy + r)
    path.quadTo(cx, cy, cx - r, cy)
    path.quadTo(cx, cy, cx, cy - r)


def _draw(name: str, p: QPainter, color: QColor) -> None:
    fill = QBrush(color)
    nofill = QBrush(Qt.BrushStyle.NoBrush)
    p.setBrush(nofill)
    if name == "dashboard":
        for x, y, w, h in ((3, 3, 8, 10), (13, 3, 8, 6), (13, 11, 8, 10), (3, 15, 8, 6)):
            p.drawRoundedRect(QRectF(x, y, w, h), 2, 2)
    elif name == "clean":
        path = QPainterPath()
        _star(path, 10, 13, 7.5)
        _star(path, 18.5, 5.5, 3.2)
        p.setBrush(fill)
        p.drawPath(path)
    elif name == "tweaks":
        for y, kx in ((6, 8), (12, 16), (18, 10)):
            p.drawLine(QPointF(3, y), QPointF(kx - 3, y))
            p.drawLine(QPointF(kx + 3, y), QPointF(21, y))
            p.drawEllipse(QPointF(kx, y), 2.2, 2.2)
    elif name == "startup":
        p.drawArc(QRectF(5, 5, 14, 14), 120 * 16, 300 * 16)
        p.drawLine(QPointF(12, 3), QPointF(12, 12))
    elif name == "apps":
        p.drawRoundedRect(QRectF(3.5, 4.5, 17, 15), 3, 3)
        p.drawLine(QPointF(3.5, 9.5), QPointF(20.5, 9.5))
        p.drawPoint(QPointF(7, 7))
    elif name == "disk":
        p.drawEllipse(QPointF(12, 12), 9, 9)
        p.drawLine(QPointF(12, 12), QPointF(12, 3))
        p.drawLine(QPointF(12, 12), QPointF(19.8, 16.5))
    elif name == "tools":
        poly = QPolygonF([QPointF(13, 2.5), QPointF(5, 13.5), QPointF(11, 13.5), QPointF(10, 21.5),
                          QPointF(19, 10), QPointF(13, 10)])
        p.drawPolygon(poly)
    elif name == "schedule":
        p.drawEllipse(QPointF(12, 12), 9, 9)
        p.drawPolyline(QPolygonF([QPointF(12, 6.5), QPointF(12, 12), QPointF(15.8, 14.2)]))
    elif name == "settings":
        p.drawEllipse(QPointF(12, 12), 3.2, 3.2)
        for k in range(8):
            a = math.radians(k * 45)
            p.drawLine(QPointF(12 + 6.6 * math.cos(a), 12 + 6.6 * math.sin(a)),
                       QPointF(12 + 9.2 * math.cos(a), 12 + 9.2 * math.sin(a)))
        p.drawEllipse(QPointF(12, 12), 6.4, 6.4)
    elif name == "info":
        p.drawEllipse(QPointF(12, 12), 9, 9)
        p.drawLine(QPointF(12, 11), QPointF(12, 17))
        p.drawPoint(QPointF(12, 7.6))
    elif name == "shield":
        path = QPainterPath()
        path.moveTo(12, 3)
        path.lineTo(19.5, 6)
        path.lineTo(19.5, 11.5)
        path.cubicTo(19.5, 16, 16, 19.5, 12, 21)
        path.cubicTo(8, 19.5, 4.5, 16, 4.5, 11.5)
        path.lineTo(4.5, 6)
        path.closeSubpath()
        p.drawPath(path)
    elif name == "trash":
        p.drawLine(QPointF(4, 6.5), QPointF(20, 6.5))
        p.drawPolyline(QPolygonF([QPointF(9, 6.5), QPointF(9, 4), QPointF(15, 4), QPointF(15, 6.5)]))
        path = QPainterPath()
        path.moveTo(6, 6.5)
        path.lineTo(7, 20)
        path.lineTo(17, 20)
        path.lineTo(18, 6.5)
        p.drawPath(path)
        p.drawLine(QPointF(10.2, 10), QPointF(10.2, 16.5))
        p.drawLine(QPointF(13.8, 10), QPointF(13.8, 16.5))
    elif name == "search":
        p.drawEllipse(QPointF(10.5, 10.5), 6.5, 6.5)
        p.drawLine(QPointF(15.3, 15.3), QPointF(20.5, 20.5))
    elif name == "refresh":
        p.drawArc(QRectF(4.5, 4.5, 15, 15), 40 * 16, 280 * 16)
        p.setBrush(fill)
        p.drawPolygon(QPolygonF([QPointF(19.5, 3.5), QPointF(19.5, 10), QPointF(13, 8.5)]))
    elif name == "folder":
        path = QPainterPath()
        path.moveTo(3, 7)
        path.lineTo(3, 18.5)
        path.quadTo(3, 19.5, 4, 19.5)
        path.lineTo(20, 19.5)
        path.quadTo(21, 19.5, 21, 18.5)
        path.lineTo(21, 9)
        path.lineTo(11, 9)
        path.lineTo(9, 6)
        path.lineTo(4, 6)
        path.quadTo(3, 6, 3, 7)
        p.drawPath(path)
    elif name == "play":
        p.setBrush(fill)
        p.drawPolygon(QPolygonF([QPointF(7, 4.5), QPointF(19, 12), QPointF(7, 19.5)]))
    elif name == "stop":
        p.setBrush(fill)
        p.drawRoundedRect(QRectF(6, 6, 12, 12), 2, 2)
    elif name == "check":
        p.drawPolyline(QPolygonF([QPointF(5, 12.5), QPointF(10, 17.5), QPointF(19.5, 7)]))
    elif name == "export":
        p.drawLine(QPointF(12, 15), QPointF(12, 3.5))
        p.drawPolyline(QPolygonF([QPointF(7.5, 8), QPointF(12, 3.5), QPointF(16.5, 8)]))
        p.drawPolyline(QPolygonF([QPointF(4.5, 13), QPointF(4.5, 20), QPointF(19.5, 20), QPointF(19.5, 13)]))
    elif name == "restore":
        p.drawArc(QRectF(4.5, 4.5, 15, 15), 100 * 16, -280 * 16)
        p.setBrush(fill)
        p.drawPolygon(QPolygonF([QPointF(4.5, 3.5), QPointF(4.5, 10), QPointF(11, 8.5)]))
        p.setBrush(nofill)
        p.drawPolyline(QPolygonF([QPointF(12, 8.5), QPointF(12, 12.5), QPointF(15, 14)]))


def make_icon(name: str, color: str | None = None, size: int = 22) -> QIcon:
    col = QColor(color or theme.pal()["text"])
    scale = 2
    pm = QPixmap(size * scale, size * scale)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(size * scale / 24.0, size * scale / 24.0)
    pen = QPen(col, 1.9)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    _draw(name, p, col)
    p.end()
    pm.setDevicePixelRatio(scale)
    return QIcon(pm)
