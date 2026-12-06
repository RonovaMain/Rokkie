from __future__ import annotations

import os
import time

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QAbstractItemView, QFileDialog, QHBoxLayout, QHeaderView, QLineEdit, QProgressBar,
                             QSpinBox, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget)

from ...core import disk
from ...core.utils import fixed_drives, human_size, open_in_explorer
from ..widgets import NumItem, Page, ask, button, label, run_async


def _table(cols: list[str], stretch: int) -> QTableWidget:
    t = QTableWidget(0, len(cols))
    t.setHorizontalHeaderLabels(cols)
    t.verticalHeader().hide()
    t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    t.setShowGrid(False)
    t.setMinimumHeight(340)
    hh = t.horizontalHeader()
    for i in range(len(cols)):
        hh.setSectionResizeMode(i, QHeaderView.ResizeMode.Stretch if i == stretch
                                else QHeaderView.ResizeMode.ResizeToContents)
    return t


class _Scanner(QWidget):
    """Общий каркас вкладки: выбор папки, запуск/остановка, прогресс."""

    def __init__(self, page: "DiskPage", with_min: bool, default_mb: int):
        super().__init__()
        self.page, self.worker = page, None
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 4, 0, 0)
        v.setSpacing(10)
        row = QHBoxLayout()
        drives = fixed_drives()
        self.path = QLineEdit(drives[0] if drives else os.path.expanduser("~"))
        row.addWidget(self.path, 1)
        row.addWidget(button("Папка…", "tonal", "folder", self._pick))
        row.addWidget(label("Мин. размер, МБ:", "muted"))
        self.min_mb = QSpinBox()
        self.min_mb.setRange(1, 100000)
        self.min_mb.setValue(default_mb)
        row.addWidget(self.min_mb)
        self.btn_go = button("Сканировать", "primary", "search", self.start)
        self.btn_stop = button("Стоп", "danger", "stop", self._stop)
        self.btn_stop.hide()
        row.addWidget(self.btn_go)
        row.addWidget(self.btn_stop)
        v.addLayout(row)
        self.bar = QProgressBar()
        self.bar.setRange(0, 0)
        self.bar.setTextVisible(False)
        self.bar.hide()
        self.status = label("", "muted")
        v.addWidget(self.bar)
        v.addWidget(self.status)
        self.v = v

    def _pick(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Выберите папку", self.path.text())
        if d:
            self.path.setText(os.path.normpath(d))

    def _busy(self, on: bool) -> None:
        self.btn_go.setVisible(not on)
        self.btn_stop.setVisible(on)
        self.bar.setVisible(on)

    def _stop(self) -> None:
        if self.worker:
            self.worker.cancel()

    def start(self) -> None:  # переопределяется
        pass


class LargeTab(_Scanner):
    def __init__(self, page):
        super().__init__(page, True, 200)
        self.table = _table(["Размер", "Файл", "Изменён"], 1)
        self.table.setSortingEnabled(True)
        self.v.addWidget(self.table, 1)
        row = QHBoxLayout()
        row.addWidget(button("Показать в папке", "tonal", "folder", self._show))
        row.addWidget(button("В корзину", "danger", "trash", self._trash))
        row.addStretch(1)
        self.v.addLayout(row)

    def start(self) -> None:
        root = self.path.text().strip()
        if not os.path.isdir(root):
            self.page.win.toast("Папка не найдена")
            return
        mn = self.min_mb.value() * 1024 * 1024
        self._busy(True)
        self.status.setText("Сканирование…")

        def job(w):
            return disk.find_large(root, mn, 300, lambda p: w.progress.emit(p), w.is_cancelled)

        self.worker = run_async(self, job, self._done, lambda p: self.status.setText(str(p)[-90:]))

    def _done(self, res, err) -> None:
        self._busy(False)
        if err or res is None:
            self.status.setText("Ошибка сканирования")
            return
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(res))
        for i, (path, size, mtime) in enumerate(res):
            s = NumItem(human_size(size))
            s.setData(Qt.ItemDataRole.UserRole, size)
            m = NumItem(time.strftime("%d.%m.%Y", time.localtime(mtime)))
            m.setData(Qt.ItemDataRole.UserRole, mtime)
            self.table.setItem(i, 0, s)
            self.table.setItem(i, 1, QTableWidgetItem(path))
            self.table.setItem(i, 2, m)
        self.table.setSortingEnabled(True)
        total = sum(r[1] for r in res)
        self.status.setText(f"Найдено файлов: {len(res)} · суммарно {human_size(total)}")

    def _selected_paths(self) -> list[str]:
        rows = sorted({i.row() for i in self.table.selectedItems()})
        return [self.table.item(r, 1).text() for r in rows]

    def _show(self) -> None:
        p = self._selected_paths()
        if p:
            open_in_explorer(p[0])

    def _trash(self) -> None:
        paths = self._selected_paths()
        if not paths:
            self.page.win.toast("Выберите файлы в списке")
            return
        if not ask(self, "В корзину", f"Отправить в корзину файлов: {len(paths)}?", "В корзину"):
            return
        if disk.send_to_recycle(paths):
            self.page.win.toast("Файлы перемещены в корзину", "ok")
            self.start()
        else:
            self.page.win.toast("Не удалось переместить (возможно, файлы заняты)", "error")


class DupTab(_Scanner):
    def __init__(self, page):
        super().__init__(page, True, 5)
        self.table = _table(["Группа", "Размер", "Файл"], 2)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.v.addWidget(self.table, 1)
        row = QHBoxLayout()
        row.addWidget(button("Отметить копии (кроме первого)", "tonal", "check", self._mark))
        row.addWidget(button("Показать в папке", "tonal", "folder", self._show))
        row.addWidget(button("Выбранные в корзину", "danger", "trash", self._trash))
        row.addStretch(1)
        self.v.addLayout(row)

    def start(self) -> None:
        root = self.path.text().strip()
        if not os.path.isdir(root):
            self.page.win.toast("Папка не найдена")
            return
        mn = self.min_mb.value() * 1024 * 1024
        self._busy(True)
        self.status.setText("Поиск дубликатов… (может занять время)")

        def job(w):
            return disk.find_duplicates(root, mn, lambda p: w.progress.emit(p), w.is_cancelled)

        self.worker = run_async(self, job, self._done, lambda p: self.status.setText(str(p)[-90:]))

    def _done(self, res, err) -> None:
        self._busy(False)
        if err or res is None:
            self.status.setText("Ошибка поиска")
            return
        rows = sum(len(g) for g in res)
        self.table.setRowCount(rows)
        i, waste = 0, 0
        for gi, g in enumerate(res, 1):
            waste += g[0][1] * (len(g) - 1)
            for path, size, _m in g:
                self.table.setItem(i, 0, QTableWidgetItem(str(gi)))
                self.table.setItem(i, 1, QTableWidgetItem(human_size(size)))
                self.table.setItem(i, 2, QTableWidgetItem(path))
                i += 1
        self.status.setText(f"Групп дубликатов: {len(res)} · можно освободить до {human_size(waste)}")

    def _mark(self) -> None:
        self.table.clearSelection()
        seen: set[str] = set()
        for r in range(self.table.rowCount()):
            g = self.table.item(r, 0).text()
            if g in seen:
                self.table.selectRow(r)
            seen.add(g)

    def _paths(self) -> list[str]:
        return [self.table.item(r, 2).text() for r in sorted({i.row() for i in self.table.selectedItems()})]

    def _show(self) -> None:
        p = self._paths()
        if p:
            open_in_explorer(p[0])

    def _trash(self) -> None:
        paths = self._paths()
        if not paths:
            self.page.win.toast("Сначала отметьте копии")
            return
        if not ask(self, "В корзину", f"Отправить в корзину файлов: {len(paths)}?\nУбедитесь, что в каждой группе "
                                      "остаётся хотя бы один файл.", "В корзину"):
            return
        if disk.send_to_recycle(paths):
            self.page.win.toast("Дубликаты перемещены в корзину", "ok")
            self.start()
        else:
            self.page.win.toast("Не удалось переместить", "error")


class DiskPage(Page):
    title = "Диск"
    subtitle = "Крупные файлы и дубликаты. Удаление — только в корзину"

    def __init__(self, win):
        super().__init__(win)
        tabs = QTabWidget()
        tabs.addTab(LargeTab(self), "Крупные файлы")
        tabs.addTab(DupTab(self), "Дубликаты")
        tabs.setMinimumHeight(560)
        self.body.addWidget(tabs)
