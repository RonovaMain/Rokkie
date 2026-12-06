from __future__ import annotations

from PyQt6.QtCore import QSize, Qt, QTimer
from PyQt6.QtGui import QAction
from PyQt6.QtWidgets import (QApplication, QButtonGroup, QFrame, QHBoxLayout, QLabel, QMainWindow, QMenu,
                             QStackedWidget, QSystemTrayIcon, QToolButton, QVBoxLayout, QWidget)

from ..core.admin import is_admin, relaunch_as_admin
from ..core.cleaner import default_ids, run_selected
from ..core.config import cfg
from ..core.utils import human_size
from . import theme
from .icons import app_icon, app_pixmap, make_icon
from .pages.apps import AppsPage
from .pages.cleaner import CleanerPage
from .pages.dashboard import DashboardPage
from .pages.disk import DiskPage
from .pages.schedule import SchedulePage
from .pages.settings import SettingsPage
from .pages.startup import StartupPage
from .pages.tools import ToolsPage
from .pages.tweaks import TweaksPage
from .widgets import ask, button, label, run_async

NAV = [("dashboard", "dashboard", "Обзор", DashboardPage), ("clean", "clean", "Очистка", CleanerPage),
       ("tweaks", "tweaks", "Твики", TweaksPage), ("startup", "startup", "Автозагрузка", StartupPage),
       ("apps", "apps", "Программы", AppsPage), ("disk", "disk", "Диск", DiskPage),
       ("tools", "tools", "Инструменты", ToolsPage), ("schedule", "schedule", "Расписание", SchedulePage),
       ("settings", "settings", "Настройки", SettingsPage)]


class MainWindow(QMainWindow):
    def __init__(self, start_hidden: bool = False):
        super().__init__()
        self.setWindowTitle("Rokkie")
        self.setWindowIcon(app_icon())
        self.resize(1120, 740)
        self.setMinimumSize(980, 640)
        self.pages: dict[str, QWidget] = {}
        self.current = "dashboard"
        self.quitting = False
        self.tray: QSystemTrayIcon | None = None
        self._toast = QLabel(self)
        self._toast.setObjectName("toast")
        self._toast.hide()
        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.timeout.connect(self._toast.hide)
        self._build()
        self.update_tray()
        if not start_hidden:
            self.show()

    # ── построение интерфейса
    def _build(self) -> None:
        root = QWidget()
        root.setObjectName("root")
        h = QHBoxLayout(root)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)

        nav = QFrame()
        nav.setObjectName("nav")
        nav.setFixedWidth(104)
        nv = QVBoxLayout(nav)
        nv.setContentsMargins(8, 14, 8, 10)
        nv.setSpacing(4)
        logo = QLabel()
        logo.setPixmap(app_pixmap(44))
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        nv.addWidget(logo)
        name = label("Rokkie", "brand")
        name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        nv.addWidget(name)
        nv.addSpacing(8)

        self.group = QButtonGroup(self)
        self.stack = QStackedWidget()
        self.pages = {}
        self.nav_buttons: dict[str, QToolButton] = {}
        for key, icon, text, cls in NAV:
            b = QToolButton()
            b.setObjectName("navbtn")
            b.setText(text)
            b.setIcon(make_icon(icon, theme.pal()["text2"], 24))
            b.setIconSize(QSize(24, 24))
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFixedHeight(58)
            b.setMinimumWidth(86)
            b.clicked.connect(lambda _=False, k=key: self.goto(k))
            self.group.addButton(b)
            nv.addWidget(b)
            self.nav_buttons[key] = b
            page = cls(self)
            self.pages[key] = page
            self.stack.addWidget(page)
        nv.addStretch(1)
        h.addWidget(nav)

        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(0)
        self.banner = QFrame()
        self.banner.setObjectName("banner")
        bl = QHBoxLayout(self.banner)
        bl.setContentsMargins(16, 8, 10, 8)
        bl.addWidget(label("Rokkie запущен без прав администратора — часть функций (твики, системные папки) недоступна."), 1)
        bl.addWidget(button("Перезапустить от администратора", "primary", "shield", self.restart_as_admin))
        wrap = QWidget()
        wl = QVBoxLayout(wrap)
        wl.setContentsMargins(20, 14, 20, 0)
        wl.addWidget(self.banner)
        self.banner_wrap = wrap
        right.addWidget(wrap)
        right.addWidget(self.stack, 1)
        h.addLayout(right, 1)
        self.setCentralWidget(root)
        self.banner_wrap.setVisible(not is_admin())
        self.goto(self.current)

    def goto(self, key: str) -> None:
        self.current = key
        self.nav_buttons[key].setChecked(True)
        for k, b in self.nav_buttons.items():
            name = next(i for kk, i, _t, _c in NAV if kk == k)
            col = theme.pal()["accent"] if k == key else theme.pal()["text2"]
            b.setIcon(make_icon(name, col, 24))
        page = self.pages[key]
        self.stack.setCurrentWidget(page)
        page.on_show()

    def apply_theme(self) -> None:
        p = theme.build(cfg().get("theme", "dark"), cfg().get("accent", "teal"))
        QApplication.instance().setStyleSheet(theme.stylesheet(p))
        QTimer.singleShot(0, self._build)   # setCentralWidget сам удалит старый интерфейс

    # ── уведомления
    def toast(self, text: str, kind: str = "info") -> None:
        p = theme.pal()
        border = {"ok": p["ok"], "error": p["danger"]}.get(kind, p["border2"])
        self._toast.setStyleSheet(f"QLabel#toast {{ border: 1px solid {border}; }}")
        self._toast.setText(text)
        self._toast.setMaximumWidth(max(300, self.width() - 160))
        self._toast.setWordWrap(True)
        self._toast.adjustSize()
        self._toast.move((self.width() - self._toast.width()) // 2, self.height() - self._toast.height() - 28)
        self._toast.raise_()
        self._toast.show()
        self._toast_timer.start(4500 if kind != "error" else 7000)

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        if self._toast.isVisible():
            self._toast.move((self.width() - self._toast.width()) // 2, self.height() - self._toast.height() - 28)

    # ── администратор
    def need_admin(self, text: str) -> None:
        if ask(self, "Нужны права администратора", text + "\n\nПерезапустить Rokkie от имени администратора?",
               "Перезапустить"):
            self.restart_as_admin()

    def restart_as_admin(self) -> None:
        if relaunch_as_admin():
            self.quit_app()
        else:
            self.toast("Запрос UAC отменён", "error")

    # ── трей
    def update_tray(self) -> None:
        want = bool(cfg().get("tray_enabled", True)) and QSystemTrayIcon.isSystemTrayAvailable()
        if want and self.tray is None:
            self.tray = QSystemTrayIcon(app_icon(), self)
            self.tray.setToolTip("Rokkie")
            menu = QMenu()
            a_open = QAction("Открыть Rokkie", menu)
            a_open.triggered.connect(self.bring_to_front)
            a_clean = QAction("Быстрая очистка", menu)
            a_clean.triggered.connect(self.quick_clean)
            a_quit = QAction("Выход", menu)
            a_quit.triggered.connect(self.quit_app)
            menu.addAction(a_open)
            menu.addAction(a_clean)
            menu.addSeparator()
            menu.addAction(a_quit)
            self._tray_menu = menu
            self.tray.setContextMenu(menu)
            self.tray.activated.connect(
                lambda r: self.bring_to_front() if r == QSystemTrayIcon.ActivationReason.Trigger else None)
            self.tray.show()
        elif not want and self.tray is not None:
            self.tray.hide()
            self.tray.deleteLater()
            self.tray = None

    def bring_to_front(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def quick_clean(self) -> None:
        ids = cfg().get("clean_selected") or default_ids()
        days = cfg().get("min_age_days", 0)

        def done(res, err):
            if res is None:
                return
            cfg().add_history("manual", res.freed, res.files, res.errors)
            if self.tray:
                self.tray.showMessage("Rokkie", f"Освобождено {human_size(res.freed)}",
                                      QSystemTrayIcon.MessageIcon.Information, 5000)
        run_async(self, lambda w: run_selected(ids, days), done)

    def quit_app(self) -> None:
        self.quitting = True
        if self.tray:
            self.tray.hide()
        QApplication.quit()

    def closeEvent(self, e) -> None:
        if (not self.quitting and self.tray is not None and cfg().get("close_to_tray", True)):
            e.ignore()
            self.hide()
            if not getattr(self, "_hinted", False):
                self._hinted = True
                self.tray.showMessage("Rokkie", "Программа продолжает работать в трее.",
                                      QSystemTrayIcon.MessageIcon.Information, 3000)
            return
        self.quitting = True
        if self.tray:
            self.tray.hide()
        super().closeEvent(e)
