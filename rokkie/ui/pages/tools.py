from __future__ import annotations

from PyQt6.QtWidgets import QHBoxLayout, QPlainTextEdit, QProgressBar

from ...core import system
from ...core.admin import is_admin
from ...core.config import cfg
from ...core.utils import run, run_stream
from ..widgets import Card, Page, ToggleRow, ask, button, label, run_async, tag


class ToolsPage(Page):
    title = "Инструменты"
    subtitle = "CompactOS, обслуживание системы и сети"

    def __init__(self, win):
        super().__init__(win)
        self.busy = False
        self.buttons = []

        # ── CompactOS
        card = Card()
        card.v.addWidget(label("CompactOS — сжатие системных файлов", "h2"))
        card.v.addWidget(label(
            "Windows хранит системные файлы в сжатом виде: обычно освобождается 2–6 ГБ без заметной потери "
            "скорости. Особенно полезно на небольших SSD. Операция занимает от 5 до 20 минут, ПК лучше не "
            "выключать.", "muted", wrap=True))
        self.co_state = label("Состояние: проверяю…", "muted")
        card.v.addWidget(self.co_state)
        row = QHBoxLayout()
        self.b_co_on = button("Включить сжатие", "primary", "check", lambda: self._compactos(True))
        self.b_co_off = button("Отключить сжатие", "tonal", "restore", lambda: self._compactos(False))
        row.addWidget(self.b_co_on)
        row.addWidget(self.b_co_off)
        row.addStretch(1)
        card.v.addLayout(row)
        self.buttons += [self.b_co_on, self.b_co_off]
        self.body.addWidget(card)

        # ── обслуживание
        self.body.addWidget(label("ОБСЛУЖИВАНИЕ", "groupTitle"))
        self._tool("Очистка хранилища компонентов (WinSxS)",
                   "DISM StartComponentCleanup — удаляет устаревшие версии системных компонентов.",
                   True, [("cmd", ["dism.exe", "/Online", "/Cleanup-Image", "/StartComponentCleanup"])])
        self._tool("Восстановление образа Windows",
                   "DISM RestoreHealth — исправляет повреждённое хранилище компонентов (нужен интернет).",
                   True, [("cmd", ["dism.exe", "/Online", "/Cleanup-Image", "/RestoreHealth"])])
        self._tool("Проверка системных файлов",
                   "sfc /scannow — ищет и восстанавливает повреждённые файлы Windows.",
                   True, [("cmd", ["sfc.exe", "/scannow"])])
        self._tool("Создать точку восстановления",
                   "Можно откатить систему, если после изменений что-то пошло не так.",
                   True, [("py", self._restore_point)])
        self.body.addWidget(label("СЕТЬ", "groupTitle"))
        self._tool("Сбросить кэш DNS", "ipconfig /flushdns", False, [("cmd", ["ipconfig", "/flushdns"])])
        self._tool("Сбросить Winsock и TCP/IP",
                   "Лечит «странные» проблемы с сетью. После сброса нужна перезагрузка.",
                   True, [("cmd", ["netsh", "winsock", "reset"]), ("cmd", ["netsh", "int", "ip", "reset"])])
        self.body.addWidget(label("ПРОВОДНИК", "groupTitle"))
        self._tool("Перезапустить Проводник", "Применяет изменения интерфейса без выхода из системы.",
                   False, [("py", lambda emit: system.restart_explorer())])
        self._tool("Пересоздать кэш значков",
                   "Помогает, если ярлыки и значки отображаются неправильно (Проводник перезапустится).",
                   False, [("py", lambda emit: emit(f"Удалено файлов кэша: {system.rebuild_icon_cache()}"))])

        # ── журнал
        self.body.addWidget(label("ЖУРНАЛ", "groupTitle"))
        self.bar = QProgressBar()
        self.bar.setRange(0, 0)
        self.bar.setTextVisible(False)
        self.bar.hide()
        self.body.addWidget(self.bar)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMinimumHeight(200)
        self.log.setMaximumBlockCount(2000)
        self.body.addWidget(self.log)
        self.body.addStretch(1)
        self._co_loaded = False

    def _tool(self, title: str, desc: str, admin: bool, steps: list) -> None:
        row = ToggleRow(title, desc, [tag("админ", "admin")] if admin else [])
        row.switch.hide()
        b = button("Запустить", "tonal", "play", lambda: self._start(title, steps, admin))
        row.layout().addWidget(b)
        self.buttons.append(b)
        self.body.addWidget(row)

    def on_show(self) -> None:
        if not self._co_loaded:
            self._co_loaded = True
            self._refresh_co()

    def _refresh_co(self) -> None:
        def done(state, err):
            txt = {True: "включено (системные файлы сжаты)", False: "выключено"}.get(state, "не удалось определить")
            self.co_state.setText("Состояние: " + txt)
            if state is not None:
                cfg().set("compactos_hint", state)
        run_async(self, lambda w: system.compactos_state(), done)

    # ── запуск
    def _set_busy(self, on: bool) -> None:
        self.busy = on
        self.bar.setVisible(on)
        for b in self.buttons:
            b.setEnabled(not on)

    def _restore_point(self, emit) -> None:
        emit("Создаю точку восстановления…")
        ok, msg = system.create_restore_point("Rokkie")
        emit("Готово." if ok else f"Не удалось: {msg or 'защита системы отключена или лимит 1 точка в сутки'}")

    def _compactos(self, enable: bool) -> None:
        if enable and not ask(self, "CompactOS",
                              "Включить сжатие системных файлов?\nОперация может идти до 20 минут.", "Включить"):
            return
        mode = "always" if enable else "never"
        self._start("CompactOS " + ("включение" if enable else "отключение"),
                    [("cmd", ["compact.exe", f"/CompactOS:{mode}"]),
                     ("py", lambda emit: cfg().set("compactos_hint", enable))], True, then=self._refresh_co)

    def _start(self, title: str, steps: list, admin: bool, then=None) -> None:
        if self.busy:
            return
        if admin and not is_admin():
            self.win.need_admin("Это действие требует прав администратора.")
            return
        self.log.appendPlainText(f"\n▶ {title}")
        self._set_busy(True)

        def job(w):
            rc_total = 0
            for kind, what in steps:
                if kind == "cmd":
                    rc = run_stream(what, lambda ln: w.progress.emit(ln))
                    rc_total = rc_total or rc
                else:
                    what(lambda ln: w.progress.emit(ln))
            return rc_total

        def done(rc, err):
            self._set_busy(False)
            if err:
                self.log.appendPlainText(f"Ошибка: {err}")
                self.win.toast("Ошибка выполнения", "error")
            else:
                self.log.appendPlainText("■ Завершено" + (f" (код {rc})" if rc else ""))
                self.win.toast(f"Готово: {title}" if not rc else f"Завершено с кодом {rc}: {title}",
                               "ok" if not rc else "error")
            if then:
                then()

        run_async(self, job, done, lambda ln: self.log.appendPlainText(str(ln)))
