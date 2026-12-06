from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QAbstractItemView, QHeaderView, QLineEdit, QTableWidget, QTableWidgetItem

from ...core import apps
from ...core.utils import human_size
from ..widgets import NumItem, Page, ask, button, run_async


class AppsPage(Page):
    title = "Программы"
    subtitle = "Удаление установленных программ"

    def __init__(self, win):
        super().__init__(win)
        self.items: list[apps.App] = []
        self.loaded = False
        self.search = QLineEdit()
        self.search.setPlaceholderText("Поиск по названию…")
        self.search.setMinimumWidth(220)
        self.search.textChanged.connect(self._filter)
        self.actions.addWidget(self.search)
        self.actions.addWidget(button("Обновить", "tonal", "refresh", self.load))
        self.actions.addWidget(button("Удалить", "danger", "trash", self._uninstall))
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Название", "Издатель", "Версия", "Размер", "Установлена"])
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setShowGrid(False)
        self.table.setSortingEnabled(True)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for i in (1, 2, 3, 4):
            hh.setSectionResizeMode(i, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setMinimumHeight(460)
        self.body.addWidget(self.table)

    def on_show(self) -> None:
        if not self.loaded:
            self.load()

    def load(self) -> None:
        self.loaded = True
        run_async(self, lambda w: apps.list_apps(), self._loaded)

    def _loaded(self, res, err) -> None:
        if err or res is None:
            self.loaded = False
            self.win.toast("Не удалось получить список программ", "error")
            return
        self.items = res
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(res))
        for i, a in enumerate(res):
            first = QTableWidgetItem(a.name)
            first.setData(Qt.ItemDataRole.UserRole, i)
            self.table.setItem(i, 0, first)
            self.table.setItem(i, 1, QTableWidgetItem(a.publisher))
            self.table.setItem(i, 2, QTableWidgetItem(a.version))
            sz = NumItem(human_size(a.size_kb * 1024) if a.size_kb else "")
            sz.setData(Qt.ItemDataRole.UserRole, a.size_kb)
            self.table.setItem(i, 3, sz)
            d = NumItem(a.date)
            d.setData(Qt.ItemDataRole.UserRole, a.date[6:] + a.date[3:5] + a.date[:2] if a.date else "")
            self.table.setItem(i, 4, d)
        self.table.setSortingEnabled(True)
        self._filter(self.search.text())

    def _filter(self, text: str) -> None:
        q = text.strip().lower()
        for r in range(self.table.rowCount()):
            it = self.table.item(r, 0)
            self.table.setRowHidden(r, bool(q) and q not in it.text().lower())

    def _uninstall(self) -> None:
        r = self.table.currentRow()
        if r < 0:
            self.win.toast("Выберите программу в списке")
            return
        a = self.items[self.table.item(r, 0).data(Qt.ItemDataRole.UserRole)]
        if not ask(self, "Удаление программы", f"Запустить деинсталлятор «{a.name}»?", "Удалить"):
            return
        try:
            apps.uninstall(a)
            self.win.toast("Деинсталлятор запущен. После удаления нажмите «Обновить».", "ok")
        except OSError as ex:
            self.win.toast(f"Не удалось запустить: {ex}", "error")
