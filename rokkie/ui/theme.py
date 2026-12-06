"""Тема в духе Material 3: тёмная / светлая + выбор акцентного цвета."""
from __future__ import annotations

import re

ACCENTS = {   # название: (для тёмной темы, для светлой)
    "teal": ("#4DD0C1", "#00796B"),
    "blue": ("#8AB4FF", "#1A5FD0"),
    "purple": ("#C6A8FF", "#6C4AB6"),
    "pink": ("#FF9FC0", "#C2185B"),
    "orange": ("#FFB866", "#C25E00"),
    "green": ("#8FD98F", "#2E7D32"),
}
ACCENT_NAMES = {"teal": "Бирюзовый", "blue": "Синий", "purple": "Фиолетовый",
                "pink": "Розовый", "orange": "Оранжевый", "green": "Зелёный"}

DARK = dict(bg="#121316", surface="#18191D", card="#212328", card2="#2A2C32", border="#34363D",
            border2="#4A4D56", text="#E7E8EC", text2="#9DA2AE", danger="#FF6B6B", warn="#FFB74D", ok="#6FD08C")
LIGHT = dict(bg="#F3F5F8", surface="#FFFFFF", card="#FFFFFF", card2="#EEF1F5", border="#DADFE6",
             border2="#AEB5C0", text="#1B1D21", text2="#5D6573", danger="#C62828", warn="#B26A00", ok="#2E7D32")

_current: dict = {}


def _lum(hex_color: str) -> float:
    r, g, b = (int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _mix(a: str, b: str, t: float) -> str:
    ca = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    cb = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{int(x + (y - x) * t):02X}" for x, y in zip(ca, cb))


def resolve_mode(mode: str) -> str:
    if mode != "system":
        return mode
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return "light" if winreg.QueryValueEx(k, "AppsUseLightTheme")[0] else "dark"
    except Exception:
        return "dark"


def build(mode: str, accent: str) -> dict:
    mode = resolve_mode(mode)
    base = dict(DARK if mode == "dark" else LIGHT)
    d, l = ACCENTS.get(accent, ACCENTS["teal"])
    main = d if mode == "dark" else l
    base["mode"] = mode
    base["accent"] = main
    base["on_accent"] = "#0B0F10" if _lum(main) > 0.45 else "#FFFFFF"
    base["accent_hover"] = _mix(main, "#FFFFFF" if mode == "dark" else "#000000", 0.15)
    base["accent_soft"] = _mix(base["card"], main, 0.20)
    base["hover"] = _mix(base["card"], base["text"], 0.07)
    _current.clear()
    _current.update(base)
    return base


def pal() -> dict:
    if not _current:
        build("dark", "teal")
    return _current


QSS = """
* { font-family: "Segoe UI", "Segoe UI Variable", sans-serif; font-size: 10pt; }
QMainWindow, QDialog, #root { background: @bg; }
QWidget { color: @text; }
QLabel { background: transparent; }
QToolTip { background: @card2; color: @text; border: 1px solid @border; padding: 5px 8px; }

#nav { background: @surface; border-right: 1px solid @border; }
#navbtn { background: transparent; border: none; border-radius: 14px; padding: 10px 6px 8px 6px;
          color: @text2; font-size: 8.5pt; }
#navbtn:hover { background: @hover; color: @text; }
#navbtn:checked { background: @accent_soft; color: @text; font-weight: 600; }
#brand { font-size: 13pt; font-weight: 700; color: @text; }

#h1 { font-size: 20pt; font-weight: 700; }
#h2 { font-size: 12pt; font-weight: 600; }
#groupTitle { font-size: 9pt; font-weight: 700; color: @accent; letter-spacing: 1px; }
#muted { color: @text2; }
#big { font-size: 22pt; font-weight: 700; }

QFrame#card { background: @card; border: 1px solid @border; border-radius: 16px; }
QFrame#row { background: @card; border: 1px solid @border; border-radius: 12px; }
QFrame#row:hover { background: @hover; }
QFrame#banner { background: @accent_soft; border: 1px solid @accent; border-radius: 12px; }

QLabel#tag { border-radius: 8px; padding: 1px 7px; font-size: 8pt; font-weight: 600;
             background: @card2; color: @text2; }
QLabel#tag[kind="admin"] { background: @accent_soft; color: @accent; }
QLabel#tag[kind="warn"] { background: transparent; border: 1px solid @warn; color: @warn; }
QLabel#tag[kind="danger"] { background: transparent; border: 1px solid @danger; color: @danger; }

QPushButton { background: @card2; color: @text; border: 1px solid @border; border-radius: 18px;
              padding: 8px 18px; font-weight: 600; }
QPushButton:hover { background: @hover; border-color: @border2; }
QPushButton:pressed { background: @border; }
QPushButton:disabled { color: @text2; background: transparent; border-color: @border; }
QPushButton[variant="primary"] { background: @accent; color: @on_accent; border: none; }
QPushButton[variant="primary"]:hover { background: @accent_hover; }
QPushButton[variant="primary"]:disabled { background: @card2; color: @text2; }
QPushButton[variant="text"] { background: transparent; border: none; color: @accent; padding: 8px 12px; }
QPushButton[variant="text"]:hover { background: @accent_soft; }
QPushButton[variant="danger"] { background: transparent; color: @danger; border: 1px solid @danger; }
QPushButton[variant="danger"]:hover { background: @card2; }
QPushButton[chip="true"]:checked { background: @accent_soft; border-color: @accent; color: @accent; }

QLineEdit, QSpinBox, QDoubleSpinBox, QTimeEdit, QComboBox {
    background: @surface; border: 1px solid @border; border-radius: 10px; padding: 6px 10px;
    selection-background-color: @accent; selection-color: @on_accent; min-height: 20px; }
QLineEdit:focus, QSpinBox:focus, QTimeEdit:focus, QComboBox:focus { border-color: @accent; }
QComboBox::drop-down { border: none; width: 24px; }
QComboBox QAbstractItemView { background: @card; border: 1px solid @border; selection-background-color: @accent_soft;
                              selection-color: @text; outline: none; }
QSpinBox::up-button, QSpinBox::down-button, QTimeEdit::up-button, QTimeEdit::down-button { width: 16px; }

QProgressBar { background: @card2; border: none; border-radius: 4px; max-height: 8px; min-height: 8px; text-align: center; }
QProgressBar::chunk { background: @accent; border-radius: 4px; }

QScrollArea { background: transparent; border: none; }
QScrollBar:vertical { background: transparent; width: 12px; margin: 2px; }
QScrollBar::handle:vertical { background: @border2; border-radius: 4px; min-height: 40px; margin: 0 2px; }
QScrollBar::handle:vertical:hover { background: @text2; }
QScrollBar:horizontal { background: transparent; height: 12px; margin: 2px; }
QScrollBar::handle:horizontal { background: @border2; border-radius: 4px; min-width: 40px; margin: 2px 0; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }

QTableWidget, QTableView { background: @card; alternate-background-color: @card; border: 1px solid @border;
    border-radius: 12px; gridline-color: transparent; selection-background-color: @accent_soft;
    selection-color: @text; outline: none; }
QTableWidget::item { padding: 5px 8px; border-bottom: 1px solid @border; }
QHeaderView::section { background: @card2; color: @text2; border: none; border-bottom: 1px solid @border;
                       padding: 8px; font-weight: 600; }
QTableCornerButton::section { background: @card2; border: none; }

QTabWidget::pane { border: none; top: 8px; }
QTabBar::tab { background: transparent; color: @text2; padding: 8px 18px; border-radius: 16px; margin-right: 6px;
               font-weight: 600; }
QTabBar::tab:selected { background: @accent_soft; color: @text; }
QTabBar::tab:hover:!selected { background: @hover; }

QPlainTextEdit { background: @surface; border: 1px solid @border; border-radius: 12px; padding: 8px;
                 font-family: Consolas, "Cascadia Mono", monospace; font-size: 9pt; }
QMenu { background: @card; border: 1px solid @border; border-radius: 10px; padding: 6px; }
QMenu::item { padding: 7px 22px; border-radius: 6px; }
QMenu::item:selected { background: @accent_soft; }
QMessageBox, QDialog { background: @card; }
QLabel#toast { background: @card2; color: @text; border: 1px solid @border2; border-radius: 14px; padding: 12px 20px; }
"""


def stylesheet(p: dict) -> str:
    return re.sub(r"@(\w+)", lambda m: p.get(m.group(1), m.group(0)), QSS)
