"""Точка входа: GUI, трей, --autoclean (фон по расписанию), --selftest (проверка сборки в CI)."""
from __future__ import annotations

import os
import sys
import tempfile
import time

from . import __version__
from .core.cleaner import CATEGORIES, Cleaner, default_ids, run_selected
from .core.config import cfg
from .core.log import log, setup_logging
from .core.utils import human_size

SERVER_NAME = "RokkieSingleInstance"


def run_autoclean() -> int:
    c = cfg()
    conf = c.get("autoclean")
    ids = c.get("clean_selected")
    ids = default_ids() if ids is None else ids
    res = run_selected(ids, conf.get("min_age_days", 1))
    c.add_history("auto", res.freed, res.files, res.errors)
    if conf.get("notify", True):
        try:
            from PyQt6.QtCore import QTimer
            from PyQt6.QtWidgets import QApplication, QSystemTrayIcon

            from .ui.icons import app_icon
            app = QApplication(sys.argv)
            if QSystemTrayIcon.isSystemTrayAvailable():
                tray = QSystemTrayIcon(app_icon())
                tray.show()
                tray.showMessage("Rokkie: автоочистка", f"Освобождено {human_size(res.freed)}",
                                 QSystemTrayIcon.MessageIcon.Information, 6000)
                QTimer.singleShot(7000, app.quit)
                app.exec()
        except Exception:
            log.exception("Уведомление не показано")
    return 0


def run_selftest() -> int:
    """Прогон ключевых функций внутри собранного exe. Результат пишется в %TEMP%\\rokkie_selftest.txt."""
    out, ok = [f"Rokkie {__version__} selftest"], True

    def step(name, fn):
        nonlocal ok
        t = time.time()
        try:
            out.append(f"OK   {name}: {fn()} ({time.time() - t:.1f}s)")
        except Exception as e:  # noqa: BLE001
            ok = False
            out.append(f"FAIL {name}: {type(e).__name__}: {e}")

    from PyQt6.QtWidgets import QApplication

    from .core import apps, scheduler, startup, sysinfo
    from .core.tweaks import TWEAKS
    from .ui import theme
    app = QApplication(sys.argv)
    app.setStyleSheet(theme.stylesheet(theme.build("dark", "teal")))

    def scan_all():
        cl, total = Cleaner(0), 0
        for c in CATEGORIES:
            total += cl.scan(c).size
        return f"{len(CATEGORIES)} категорий, найдено {human_size(total)}"

    def window():
        from .ui.main_window import MainWindow
        w = MainWindow(start_hidden=True)
        for key in ("dashboard", "clean", "tweaks", "startup", "apps", "disk", "tools", "schedule", "settings"):
            w.goto(key)
            app.processEvents()
        w.quitting = True
        return f"{len(w.pages)} страниц"

    step("окно и страницы", window)
    step("анализ мусора", scan_all)
    step("состояния твиков", lambda: f"{sum(1 for t in TWEAKS if t.state())} из {len(TWEAKS)} включены")
    step("автозагрузка", lambda: f"{len(startup.list_entries())} записей")
    step("программы", lambda: f"{len(apps.list_apps())} программ")
    step("система", lambda: f"{sysinfo.os_name()} / {sysinfo.cpu_name()}")
    step("XML расписания", lambda: str(len(scheduler.build_xml(cfg().get('autoclean'), 'x', '--autoclean'))) + " байт")
    text = "\n".join(out)
    try:
        with open(os.path.join(tempfile.gettempdir(), "rokkie_selftest.txt"), "w", encoding="utf-8") as f:
            f.write(text)
    except OSError:
        pass
    print(text)
    return 0 if ok else 1


def _single_instance(app):
    """Если Rokkie уже запущен — просим его показать окно и выходим. Иначе поднимаем сервер."""
    from PyQt6.QtNetwork import QLocalServer, QLocalSocket
    sock = QLocalSocket()
    sock.connectToServer(SERVER_NAME)
    if sock.waitForConnected(300):
        sock.write(b"show")
        sock.waitForBytesWritten(300)
        return None, True
    QLocalServer.removeServer(SERVER_NAME)
    server = QLocalServer(app)
    server.listen(SERVER_NAME)       # если не получилось — просто работаем без контроля копий
    return server, False


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    setup_logging()
    if "--version" in argv:
        print(__version__)
        return 0
    if "--autoclean" in argv:
        return run_autoclean()
    if "--selftest" in argv:
        return run_selftest()

    from PyQt6.QtGui import QFont
    from PyQt6.QtWidgets import QApplication

    from .ui import theme
    from .ui.main_window import MainWindow

    app = QApplication(sys.argv)
    app.setApplicationName("Rokkie")
    app.setQuitOnLastWindowClosed(False)
    app.setFont(QFont("Segoe UI", 10))
    server = None
    if "--elevated" not in argv:
        server, already = _single_instance(app)
        if already:
            return 0
    else:
        from PyQt6.QtNetwork import QLocalServer
        QLocalServer.removeServer(SERVER_NAME)
        server = QLocalServer(app)
        server.listen(SERVER_NAME)
    app.setStyleSheet(theme.stylesheet(theme.build(cfg().get("theme", "dark"), cfg().get("accent", "teal"))))

    hidden = "--tray" in argv and bool(cfg().get("tray_enabled", True))
    win = MainWindow(start_hidden=hidden)
    if server is not None:
        def on_conn():
            conn = server.nextPendingConnection()
            if conn:
                conn.readyRead.connect(win.bring_to_front)
        server.newConnection.connect(on_conn)
    log.info("Rokkie %s запущен (admin=%s)", __version__, win.banner_wrap.isHidden())
    code = app.exec()
    return code
