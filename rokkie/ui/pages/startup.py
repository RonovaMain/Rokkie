from __future__ import annotations

import os

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QAbstractItemView, QHeaderView, QTableWidget, QTableWidgetItem

from ...core import startup
from ...core.admin import is_admin
from ...core.utils import open_in_explorer
from ..widgets import Page, ask, button, run_async


class StartupPage(Page):
    title = "Автозагрузка"
    subtitle = "Что запускается вместе с Windows. Галочка — программа включена"

    def __init__(self, win):
        super().__init__(win)
        self.entries: list[startup.StartupEntry] = []
        self.actions.addWidget(button("Обновить", "tonal", "refresh", self.load))
        self.actions.addWidget(button("Показать файл", "tonal", "folder", self._open))
        self.actions.addWidget(button("Удалить", "danger", "trash", self._delete))
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Программа", "Команда", "Источник"])
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setShowGrid(False)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setMinimumHeight(420)
        self.table.itemChanged.connect(self._changed)
        self.body.addWidget(self.table)

    def on_show(self) -> None:
        self.load()

    def load(self) -> None:
        run_async(self, lambda w: startup.list_entries(), self._loaded)

    def _loaded(self, res, err) -> None:
        if err or res is None:
            self.win.toast("Не удалось прочитать автозагрузку", "error")
            return
        self.entries = res
        self.table.blockSignals(True)
        self.table.setRowCount(len(res))
        for i, e in enumerate(res):
            it = QTableWidgetItem(e.name)
            it.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked if e.enabled else Qt.CheckState.Unchecked)
            self.table.setItem(i, 0, it)
            self.table.setItem(i, 1, QTableWidgetItem(e.command))
            self.table.setItem(i, 2, QTableWidgetItem(e.source))
        self.table.blockSignals(False)

    def _current(self):
        r = self.table.currentRow()
        return (r, self.entries[r]) if 0 <= r < len(self.entries) else (None, None)

    def _changed(self, item: QTableWidgetItem) -> None:
        if item.column() != 0 or item.row() >= len(self.entries):
            return
        e = self.entries[item.row()]
        want = item.checkState() == Qt.CheckState.Checked
        if e.needs_admin and not is_admin():
            self.table.blockSignals(True)
            item.setCheckState(Qt.CheckState.Checked if e.enabled else Qt.CheckState.Unchecked)
            self.table.blockSignals(False)
            self.win.need_admin("Эта запись относится ко всем пользователям — нужны права администратора.")
            return
        try:
            startup.set_enabled(e, want)
            self.win.toast(("Включено: " if want else "Отключено: ") + e.name, "ok")
        except OSError as ex:
            self.win.toast(f"Не удалось изменить: {ex}", "error")

    def _open(self) -> None:
        _r, e = self._current()
        if not e:
            return
        target = e.folder or e.command.strip().strip('"').split('" ')[0].split(" --")[0].strip('"')
        if os.path.exists(target):
            open_in_explorer(target)
        else:
            self.win.toast("Файл не найден по пути из команды")

    def _delete(self) -> None:
        _r, e = self._current()
        if not e:
            return
        if e.needs_admin and not is_admin():
            self.win.need_admin("Для удаления этой записи нужны права администратора.")
            return
        if not ask(self, "Удалить из автозагрузки", f"Удалить запись «{e.name}»?\nСама программа останется на ПК.",
                   "Удалить"):
            return
        try:
            startup.delete(e)
            self.win.toast("Запись удалена", "ok")
            self.load()
        except OSError as ex:
            self.win.toast(f"Не удалось удалить: {ex}", "error")
