"""Базовые виджеты: карточки, переключатель, круговой индикатор, фоновые задачи."""
from __future__ import annotations

from typing import Callable, Optional

from PyQt6.QtCore import QEasingCurve, QPointF, QPropertyAnimation, QRectF, Qt, QThread, pyqtProperty, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import (QAbstractButton, QFrame, QHBoxLayout, QLabel, QMessageBox, QPushButton,
                             QScrollArea, QSizePolicy, QTableWidgetItem, QVBoxLayout, QWidget)

from ..core.log import log
from . import theme
from .icons import make_icon


# ─────────────── фоновые задачи ───────────────

class Worker(QThread):
    done = pyqtSignal(object, object)       # результат, исключение
    progress = pyqtSignal(object)

    def __init__(self, fn: Callable[["Worker"], object], parent=None):
        super().__init__(parent)
        self._fn = fn
        self.cancelled = False

    def cancel(self) -> None:
        self.cancelled = True

    def is_cancelled(self) -> bool:
        return self.cancelled

    def run(self) -> None:
        try:
            self.done.emit(self._fn(self), None)
        except Exception as e:  # noqa: BLE001
            log.exception("Ошибка в фоновой задаче")
            self.done.emit(None, e)


def run_async(owner: QWidget, fn, on_done=None, on_progress=None) -> Worker:
    """Запускает fn(worker) в потоке. owner хранит ссылку, чтобы поток не собрал GC."""
    w = Worker(fn)
    pool = owner.__dict__.setdefault("_workers", set())
    pool.add(w)
    if on_progress:
        w.progress.connect(on_progress)

    def finished(res, err):
        if on_done:
            on_done(res, err)

    w.done.connect(finished)
    # ссылку держим, пока поток реально не завершится
    w.finished.connect(lambda: (pool.discard(w), w.deleteLater()))
    w.start()
    return w


# ─────────────── кнопки и диалоги ───────────────

def button(text: str, variant: str = "tonal", icon: Optional[str] = None, slot=None) -> QPushButton:
    b = QPushButton(text)
    b.setProperty("variant", variant)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    if icon:
        p = theme.pal()
        color = p["on_accent"] if variant == "primary" else (p["danger"] if variant == "danger" else p["text"])
        if variant == "text":
            color = p["accent"]
        b.setIcon(make_icon(icon, color, 18))
    if slot:
        b.clicked.connect(lambda _=False: slot())
    return b


def ask(parent, title: str, text: str, yes: str = "Да", no: str = "Отмена") -> bool:
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setText(text)
    box.setIcon(QMessageBox.Icon.Question)
    y = box.addButton(yes, QMessageBox.ButtonRole.AcceptRole)
    box.addButton(no, QMessageBox.ButtonRole.RejectRole)
    box.exec()
    return box.clickedButton() is y


def inform(parent, title: str, text: str) -> None:
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setText(text)
    box.setIcon(QMessageBox.Icon.Information)
    box.addButton("Понятно", QMessageBox.ButtonRole.AcceptRole)
    box.exec()


# ─────────────── карточки и строки ───────────────

class Card(QFrame):
    def __init__(self, parent=None, margins=(18, 16, 18, 16), spacing=10):
        super().__init__(parent)
        self.setObjectName("card")
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(*margins)
        self.v.setSpacing(spacing)


def label(text: str = "", name: str = "", wrap: bool = False) -> QLabel:
    lb = QLabel(text)
    if name:
        lb.setObjectName(name)
    lb.setWordWrap(wrap)
    return lb


def tag(text: str, kind: str = "") -> QLabel:
    t = QLabel(text)
    t.setObjectName("tag")
    t.setProperty("kind", kind)
    return t


class Switch(QAbstractButton):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(46, 26)
        self._offset = 0.0
        self._anim = QPropertyAnimation(self, b"offset", self)
        self._anim.setDuration(140)
        self._anim.setEasingCurve(QEasingCurve.Type.InOutQuad)
        self.toggled.connect(self._animate)

    def _get(self) -> float:
        return self._offset

    def _set(self, v: float) -> None:
        self._offset = v
        self.update()

    offset = pyqtProperty(float, _get, _set)

    def _animate(self, on: bool) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._offset)
        self._anim.setEndValue(1.0 if on else 0.0)
        self._anim.start()

    def set_silent(self, on: bool) -> None:
        self.blockSignals(True)
        self.setChecked(on)
        self.blockSignals(False)
        self._anim.stop()
        self._offset = 1.0 if on else 0.0
        self.update()

    def paintEvent(self, _e) -> None:
        c = theme.pal()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        on, off = QColor(c["accent"]), QColor(c["border2"])
        t = self._offset
        track = QColor(int(off.red() + (on.red() - off.red()) * t),
                       int(off.green() + (on.green() - off.green()) * t),
                       int(off.blue() + (on.blue() - off.blue()) * t))
        if not self.isEnabled():
            p.setOpacity(0.45)
        w, h = self.width(), self.height()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(track)
        p.drawRoundedRect(QRectF(0, 0, w, h), h / 2, h / 2)
        r = (h / 2 - 5) + 2.5 * t
        cx = h / 2 + (w - h) * t
        p.setBrush(QColor(c["on_accent"]) if t > 0.5 else QColor(c["text2"]))
        p.drawEllipse(QPointF(cx, h / 2), r, r)


class ToggleRow(QFrame):
    """Строка «заголовок + описание + метки + переключатель»."""

    def __init__(self, title: str, desc: str = "", tags: Optional[list] = None, right_text: bool = False):
        super().__init__()
        self.setObjectName("row")
        h = QHBoxLayout(self)
        h.setContentsMargins(16, 12, 16, 12)
        h.setSpacing(12)
        col = QVBoxLayout()
        col.setSpacing(2)
        top = QHBoxLayout()
        top.setSpacing(8)
        self.title = label(title)
        f = self.title.font()
        f.setWeight(QFont.Weight.DemiBold)
        self.title.setFont(f)
        top.addWidget(self.title)
        for t in tags or []:
            top.addWidget(t)
        top.addStretch(1)
        col.addLayout(top)
        if desc:
            self.desc = label(desc, "muted", wrap=True)
            col.addWidget(self.desc)
        h.addLayout(col, 1)
        self.right = label("", "muted") if right_text else None
        if self.right:
            self.right.setMinimumWidth(80)
            self.right.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            h.addWidget(self.right)
        self.switch = Switch()
        h.addWidget(self.switch, 0, Qt.AlignmentFlag.AlignVCenter)

    def mousePressEvent(self, e) -> None:
        if e.button() == Qt.MouseButton.LeftButton and self.switch.isEnabled():
            self.switch.click()
        super().mousePressEvent(e)


class Gauge(QWidget):
    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        self.title = title
        self._value = 0.0
        self.sub = ""
        self.setMinimumSize(150, 170)
        self._anim = QPropertyAnimation(self, b"value", self)
        self._anim.setDuration(350)

    def _get(self) -> float:
        return self._value

    def _set(self, v: float) -> None:
        self._value = v
        self.update()

    value = pyqtProperty(float, _get, _set)

    def set_value(self, v: float, sub: str = "") -> None:
        self.sub = sub
        self._anim.stop()
        self._anim.setStartValue(self._value)
        self._anim.setEndValue(float(max(0, min(100, v))))
        self._anim.start()

    def paintEvent(self, _e) -> None:
        c = theme.pal()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        side = min(self.width(), self.height() - 28) - 16
        rect = QRectF((self.width() - side) / 2, 8, side, side)
        pen = QPen(QColor(c["card2"]), 11)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawArc(rect, 0, 360 * 16)
        col = QColor(c["accent"] if self._value < 85 else c["danger"])
        pen.setColor(col)
        p.setPen(pen)
        p.drawArc(rect, 90 * 16, -int(360 * 16 * self._value / 100))
        p.setPen(QColor(c["text"]))
        f = p.font()
        f.setPointSize(17)
        f.setBold(True)
        p.setFont(f)
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter, f"{int(round(self._value))}%")
        f.setPointSize(9)
        f.setBold(False)
        p.setFont(f)
        p.setPen(QColor(c["text2"]))
        p.drawText(QRectF(0, rect.bottom() + 4, self.width(), 20), Qt.AlignmentFlag.AlignCenter,
                   self.title + (f" · {self.sub}" if self.sub else ""))


class Page(QWidget):
    """Страница: заголовок + область действий + прокручиваемое тело."""
    title = ""
    subtitle = ""

    def __init__(self, win):
        super().__init__()
        self.win = win
        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 22, 20, 8)
        outer.setSpacing(14)
        head = QHBoxLayout()
        col = QVBoxLayout()
        col.setSpacing(0)
        col.addWidget(label(self.title, "h1"))
        if self.subtitle:
            col.addWidget(label(self.subtitle, "muted"))
        head.addLayout(col, 1)
        self.actions = QHBoxLayout()
        self.actions.setSpacing(8)
        head.addLayout(self.actions)
        outer.addLayout(head)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        inner = QWidget()
        inner.setObjectName("root")
        inner.setStyleSheet("#root { background: transparent; }")
        self.body = QVBoxLayout(inner)
        self.body.setContentsMargins(0, 0, 8, 12)
        self.body.setSpacing(12)
        self.scroll.setWidget(inner)
        outer.addWidget(self.scroll, 1)

    def on_show(self) -> None:
        pass


def hline() -> QFrame:
    f = QFrame()
    f.setFixedHeight(1)
    f.setStyleSheet(f"background: {theme.pal()['border']};")
    return f


def clear_layout(layout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        w = item.widget()
        if w is not None:
            w.deleteLater()
        elif item.layout() is not None:
            clear_layout(item.layout())


class NumItem(QTableWidgetItem):
    """Ячейка таблицы, сортируемая по числу из Qt.UserRole."""

    def __lt__(self, other) -> bool:
        a, b = self.data(Qt.ItemDataRole.UserRole), other.data(Qt.ItemDataRole.UserRole)
        try:
            return a < b
        except TypeError:
            return super().__lt__(other)
