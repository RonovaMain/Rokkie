from __future__ import annotations

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QGridLayout, QHBoxLayout, QProgressBar, QVBoxLayout

from ...core import sysinfo
from ...core.admin import is_admin
from ...core.config import cfg
from ...core.utils import human_size
from ..widgets import Card, Gauge, Page, button, clear_layout, label, tag


class DashboardPage(Page):
    title = "Обзор"
    subtitle = "Состояние компьютера и быстрые действия"

    def __init__(self, win):
        super().__init__(win)
        card = Card()
        row = QHBoxLayout()
        self.g_cpu, self.g_ram, self.g_disk = Gauge("Процессор"), Gauge("Память"), Gauge("Системный диск")
        for g in (self.g_cpu, self.g_ram, self.g_disk):
            row.addWidget(g, 1)
        card.v.addLayout(row)
        self.body.addWidget(card)

        grid = QGridLayout()
        grid.setSpacing(12)
        # система
        self.sys_card = Card()
        self.sys_card.v.addWidget(label("Система", "h2"))
        self.sys_lines = QVBoxLayout()
        self.sys_lines.setSpacing(4)
        self.sys_card.v.addLayout(self.sys_lines)
        grid.addWidget(self.sys_card, 0, 0)
        # быстрые действия
        qa = Card()
        qa.v.addWidget(label("Быстрые действия", "h2"))
        qa.v.addWidget(button("Умная очистка мусора", "primary", "clean", self._smart))
        qa.v.addWidget(button("Найти крупные файлы", "tonal", "disk", lambda: win.goto("disk")))
        qa.v.addWidget(button("Управление автозагрузкой", "tonal", "startup", lambda: win.goto("startup")))
        qa.v.addWidget(button("Настроить автоочистку", "tonal", "schedule", lambda: win.goto("schedule")))
        qa.v.addStretch(1)
        grid.addWidget(qa, 0, 1)
        # статистика
        self.stat_card = Card()
        self.stat_card.v.addWidget(label("Статистика Rokkie", "h2"))
        self.freed = label("", "big")
        self.stat_info = label("", "muted", wrap=True)
        self.stat_card.v.addWidget(self.freed)
        self.stat_card.v.addWidget(self.stat_info)
        self.stat_card.v.addStretch(1)
        grid.addWidget(self.stat_card, 1, 0)
        # диски
        self.disks_card = Card()
        self.disks_card.v.addWidget(label("Диски", "h2"))
        self.disks_box = QVBoxLayout()
        self.disks_box.setSpacing(8)
        self.disks_card.v.addLayout(self.disks_box)
        grid.addWidget(self.disks_card, 1, 1)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        self.body.addLayout(grid)
        self.body.addStretch(1)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(1500)
        self._tick()

    def _smart(self) -> None:
        self.win.goto("clean")
        self.win.pages["clean"].analyze()

    def _tick(self) -> None:
        try:
            import psutil
            self.g_cpu.set_value(psutil.cpu_percent(None))
            m = sysinfo.memory()
            self.g_ram.set_value(m.percent, f"{human_size(m.used)} / {human_size(m.total)}")
        except Exception:
            pass

    def on_show(self) -> None:
        clear_layout(self.sys_lines)
        try:
            m = sysinfo.memory()
            info = [("ОС", sysinfo.os_name()), ("Процессор", sysinfo.cpu_name()),
                    ("Память", human_size(m.total)), ("Работает", sysinfo.uptime_text())]
        except Exception:
            info = [("ОС", sysinfo.os_name())]
        for k, v in info:
            r = QHBoxLayout()
            r.addWidget(label(k, "muted"))
            lb = label(v, wrap=True)
            r.addWidget(lb, 1)
            self.sys_lines.addLayout(r)
        adm = QHBoxLayout()
        adm.addWidget(label("Права", "muted"))
        adm.addWidget(tag("Администратор", "admin") if is_admin() else tag("Обычный пользователь", "warn"))
        adm.addStretch(1)
        self.sys_lines.addLayout(adm)

        st = cfg().get("stats", {})
        self.freed.setText(human_size(st.get("total_freed", 0)))
        hist = cfg().get("history", [])
        last = f"Последняя очистка: {hist[0]['ts']}" if hist else "Очисток ещё не было"
        self.stat_info.setText(f"освобождено за всё время · запусков: {st.get('total_runs', 0)}\n{last}")

        clear_layout(self.disks_box)
        sysd = sysinfo.system_drive().upper()
        for root, used, total in sysinfo.drives():
            pct = int(used * 100 / total) if total else 0
            if root.upper() == sysd:
                self.g_disk.set_value(pct, human_size(total - used) + " своб.")
            self.disks_box.addWidget(label(f"{root}   {human_size(used)} из {human_size(total)}"))
            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setValue(pct)
            bar.setTextVisible(False)
            self.disks_box.addWidget(bar)
