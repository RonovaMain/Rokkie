from __future__ import annotations

import json
import os
import shutil

from PyQt6.QtWidgets import QComboBox, QFileDialog, QHBoxLayout, QPushButton

from ... import AUTHOR, __version__
from ...core import startup
from ...core.config import cfg, data_dir
from ...core.utils import open_in_explorer
from .. import theme
from ..widgets import Card, Page, ToggleRow, ask, button, label


class SettingsPage(Page):
    title = "Настройки"
    subtitle = "Внешний вид и поведение Rokkie"

    def __init__(self, win):
        super().__init__(win)
        c = cfg()
        card = Card()
        card.v.addWidget(label("Внешний вид", "h2"))
        row = QHBoxLayout()
        row.addWidget(label("Тема", "muted"))
        self.theme = QComboBox()
        for k, n in (("dark", "Тёмная"), ("light", "Светлая"), ("system", "Как в Windows")):
            self.theme.addItem(n, k)
        self.theme.setCurrentIndex(max(0, self.theme.findData(c.get("theme"))))
        self.theme.currentIndexChanged.connect(self._theme)
        row.addWidget(self.theme)
        row.addStretch(1)
        card.v.addLayout(row)
        chips = QHBoxLayout()
        chips.addWidget(label("Акцентный цвет", "muted"))
        mode = theme.resolve_mode(c.get("theme"))
        for key, (dk, lt) in theme.ACCENTS.items():
            color = dk if mode == "dark" else lt
            b = QPushButton()
            b.setFixedSize(32, 32)
            b.setToolTip(theme.ACCENT_NAMES[key])
            sel = key == c.get("accent")
            border = theme.pal()["text"] if sel else "transparent"
            b.setStyleSheet(f"QPushButton {{ background: {color}; border: 3px solid {border}; border-radius: 16px; "
                            f"padding: 0; }} QPushButton:hover {{ border-color: {theme.pal()['text2']}; }}")
            b.clicked.connect(lambda _=False, k=key: self._accent(k))
            chips.addWidget(b)
        chips.addStretch(1)
        card.v.addLayout(chips)
        self.body.addWidget(card)

        self._toggle("Запускать Rokkie вместе с Windows", "Значок в трее, окно не открывается.",
                     startup.self_autostart_enabled(), self._autostart)
        self._toggle("Значок в области уведомлений", "Быстрый доступ к очистке из трея.",
                     c.get("tray_enabled"), lambda on: self._set("tray_enabled", on, tray=True))
        self._toggle("Сворачивать в трей при закрытии окна", "Иначе крестик закрывает программу.",
                     c.get("close_to_tray"), lambda on: self._set("close_to_tray", on))
        self._toggle("Создавать точку восстановления перед твиками", "Один раз за сеанс; нужны права администратора.",
                     c.get("restore_point"), lambda on: self._set("restore_point", on))

        card = Card()
        card.v.addWidget(label("Данные", "h2"))
        r = QHBoxLayout()
        r.addWidget(button("Экспорт настроек", "tonal", "export", self._export))
        r.addWidget(button("Импорт настроек", "tonal", "restore", self._import))
        r.addWidget(button("Папка данных", "tonal", "folder", lambda: open_in_explorer(str(data_dir()))))
        r.addWidget(button("Сбросить настройки", "danger", "refresh", self._reset))
        r.addStretch(1)
        card.v.addLayout(r)
        self.body.addWidget(card)

        card = Card()
        card.v.addWidget(label("О программе", "h2"))
        card.v.addWidget(label(f"Rokkie {__version__} · автор {AUTHOR}"))
        card.v.addWidget(label(
            "Бесплатная утилита обслуживания Windows без рекламы, телеметрии и платных версий. "
            "Все изменения обратимы, данные хранятся только на вашем ПК.", "muted", wrap=True))
        self.body.addWidget(card)
        self.body.addStretch(1)

    def _toggle(self, title: str, desc: str, state: bool, fn) -> None:
        r = ToggleRow(title, desc)
        r.switch.set_silent(bool(state))
        r.switch.toggled.connect(fn)
        self.body.addWidget(r)

    def _set(self, key: str, on: bool, tray: bool = False) -> None:
        cfg().set(key, on)
        if tray:
            self.win.update_tray()

    def _autostart(self, on: bool) -> None:
        try:
            startup.set_self_autostart(on)
        except OSError as e:
            self.win.toast(f"Не удалось изменить автозапуск: {e}", "error")

    def _theme(self) -> None:
        cfg().set("theme", self.theme.currentData())
        self.win.apply_theme()

    def _accent(self, key: str) -> None:
        cfg().set("accent", key)
        self.win.apply_theme()

    def _export(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Экспорт настроек", "rokkie-settings.json", "JSON (*.json)")
        if path:
            shutil.copyfile(cfg().path, path)
            self.win.toast("Настройки сохранены", "ok")

    def _import(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Импорт настроек", "", "JSON (*.json)")
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            assert isinstance(data, dict)
        except Exception:
            self.win.toast("Файл не похож на настройки Rokkie", "error")
            return
        for k in ("history", "stats"):
            data.pop(k, None)
        cfg().data.update({k: v for k, v in data.items() if k in cfg().data})
        cfg().save()
        self.win.toast("Настройки импортированы", "ok")
        self.win.apply_theme()

    def _reset(self) -> None:
        if ask(self, "Сброс", "Вернуть все настройки по умолчанию? История очисток сохранится.", "Сбросить"):
            cfg().reset()
            self.win.toast("Настройки сброшены", "ok")
            self.win.apply_theme()
