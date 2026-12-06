from __future__ import annotations

from PyQt6.QtCore import QTime
from PyQt6.QtWidgets import QComboBox, QGridLayout, QHBoxLayout, QPushButton, QSpinBox, QTableWidget, \
    QTableWidgetItem, QTimeEdit, QAbstractItemView, QHeaderView

from ...core import scheduler
from ...core.admin import is_admin
from ...core.config import cfg
from ...core.utils import human_size
from ..widgets import Card, Page, ToggleRow, button, label, run_async

FREQ = [("daily", "Каждый день"), ("weekly", "По дням недели"), ("monthly", "Раз в месяц"),
        ("logon", "При входе в Windows")]
WD = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]


class SchedulePage(Page):
    title = "Расписание"
    subtitle = "Автоочистка в фоне: выбранные на странице «Очистка» категории"

    def __init__(self, win):
        super().__init__(win)
        c = cfg().get("autoclean")
        self.enable = ToggleRow("Включить автоочистку по расписанию",
                                "Rokkie сам запустится в нужное время, очистит выбранное и закроется. "
                                "Пропущенный запуск выполнится при первой возможности.")
        self.enable.switch.set_silent(bool(c["enabled"]))
        self.body.addWidget(self.enable)

        card = Card()
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(12)
        self.freq = QComboBox()
        for k, name in FREQ:
            self.freq.addItem(name, k)
        self.freq.setCurrentIndex(max(0, [k for k, _ in FREQ].index(c["frequency"])))
        self.freq.currentIndexChanged.connect(self._sync)
        self.time = QTimeEdit(QTime.fromString(c["time"], "HH:mm"))
        self.time.setDisplayFormat("HH:mm")
        self.day = QSpinBox()
        self.day.setRange(1, 28)
        self.day.setValue(int(c["day_of_month"]))
        self.age = QSpinBox()
        self.age.setRange(0, 365)
        self.age.setValue(int(c["min_age_days"]))
        grid.addWidget(label("Периодичность", "muted"), 0, 0)
        grid.addWidget(self.freq, 0, 1)
        self.l_time = label("Время запуска", "muted")
        grid.addWidget(self.l_time, 1, 0)
        grid.addWidget(self.time, 1, 1)
        self.l_wd = label("Дни недели", "muted")
        grid.addWidget(self.l_wd, 2, 0)
        wd_row = QHBoxLayout()
        self.wd = []
        for i, name in enumerate(WD):
            b = QPushButton(name)
            b.setCheckable(True)
            b.setProperty("chip", True)
            b.setProperty("variant", "tonal")
            b.setChecked(i in c["weekdays"])
            b.setFixedWidth(46)
            self.wd.append(b)
            wd_row.addWidget(b)
        wd_row.addStretch(1)
        self.wd_box = wd_row
        grid.addLayout(wd_row, 2, 1)
        self.l_day = label("День месяца", "muted")
        grid.addWidget(self.l_day, 3, 0)
        grid.addWidget(self.day, 3, 1)
        grid.addWidget(label("Не трогать файлы новее, дней", "muted"), 4, 0)
        grid.addWidget(self.age, 4, 1)
        grid.setColumnStretch(2, 1)
        card.v.addLayout(grid)
        self.body.addWidget(card)

        self.notify = ToggleRow("Показывать уведомление по завершении", "Сколько места освободила автоочистка.")
        self.notify.switch.set_silent(bool(c["notify"]))
        self.body.addWidget(self.notify)

        row = QHBoxLayout()
        row.addWidget(button("Сохранить расписание", "primary", "check", self.save))
        row.addWidget(button("Запустить сейчас", "tonal", "play", self.run_now))
        row.addStretch(1)
        self.status = label("", "muted")
        self.body.addLayout(row)
        self.body.addWidget(self.status)

        self.body.addWidget(label("ИСТОРИЯ ОЧИСТОК", "groupTitle"))
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Когда", "Запуск", "Освобождено", "Файлов / пропущено"])
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.table.setShowGrid(False)
        self.table.setMinimumHeight(240)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.body.addWidget(self.table)
        self.body.addStretch(1)
        self._sync()

    def _sync(self) -> None:
        f = self.freq.currentData()
        for w in (self.l_time, self.time):
            w.setVisible(f != "logon")
        for w in [self.l_wd, *self.wd]:
            w.setVisible(f == "weekly")
        for w in (self.l_day, self.day):
            w.setVisible(f == "monthly")

    def on_show(self) -> None:
        run_async(self, lambda w: scheduler.task_exists(), self._exists)
        hist = cfg().get("history", [])[:60]
        self.table.setRowCount(len(hist))
        for i, h in enumerate(hist):
            vals = [h["ts"], "Автоматически" if h["trigger"] == "auto" else "Вручную", human_size(h["freed"]),
                    f"{h['files']} / {h['errors']}"]
            for j, v in enumerate(vals):
                self.table.setItem(i, j, QTableWidgetItem(v))

    def _exists(self, ok, _err) -> None:
        on = bool(cfg().get("autoclean")["enabled"])
        if ok:
            self.status.setText("Задача в Планировщике Windows создана (Rokkie\\AutoClean)." +
                                ("" if is_admin() else " Права администратора не получены — "
                                 "системные папки автоочистка не затронет."))
        else:
            self.status.setText("Задача не создана." if on else "Автоочистка выключена.")

    def _collect(self) -> dict:
        c = cfg().get("autoclean")
        c.update({
            "enabled": self.enable.switch.isChecked(),
            "frequency": self.freq.currentData(),
            "time": self.time.time().toString("HH:mm"),
            "weekdays": [i for i, b in enumerate(self.wd) if b.isChecked()] or [0],
            "day_of_month": self.day.value(),
            "notify": self.notify.switch.isChecked(),
            "min_age_days": self.age.value(),
        })
        return c

    def save(self) -> None:
        conf = self._collect()
        cfg().set("autoclean", conf)
        if conf["enabled"]:
            run_async(self, lambda w: scheduler.create_task(conf), self._saved)
        else:
            run_async(self, lambda w: scheduler.delete_task(), self._removed)

    def _saved(self, res, err) -> None:
        ok, msg = res if res else (False, str(err))
        if ok:
            self.win.toast("Расписание сохранено", "ok")
            if not is_admin():
                self.win.need_admin("Чтобы автоочистка могла чистить системные папки (Windows\\Temp, кэш обновлений), "
                                    "задачу нужно создать от имени администратора.")
        else:
            self.win.toast("Не удалось создать задачу: " + (msg or "")[:140], "error")
        self.on_show()

    def _removed(self, ok, _err) -> None:
        self.win.toast("Автоочистка выключена" if ok else "Не удалось удалить задачу", "ok" if ok else "error")
        self.on_show()

    def run_now(self) -> None:
        def done(ok, _e):
            self.win.toast("Задача запущена, результат появится в истории" if ok
                           else "Сначала сохраните расписание", "ok" if ok else "error")
        run_async(self, lambda w: scheduler.run_task_now(), done)
