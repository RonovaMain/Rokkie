from __future__ import annotations

from PyQt6.QtWidgets import QHBoxLayout, QProgressBar, QSpinBox

from ...core.admin import is_admin
from ...core.cleaner import CATEGORIES, Cleaner, default_ids, run_selected
from ...core.config import cfg
from ...core.utils import human_size
from ..widgets import Card, Page, ToggleRow, ask, button, label, run_async, tag

GROUPS = ["Windows", "Браузеры", "Программы", "Для разработчиков", "Видеокарта и игры"]


class CleanRow(ToggleRow):
    def __init__(self, cat):
        tags = []
        if cat.admin:
            tags.append(tag("админ", "admin"))
        if cat.danger:
            tags.append(tag("осторожно", "danger"))
        super().__init__(cat.title, cat.desc, tags, right_text=True)
        self.cat = cat


class CleanerPage(Page):
    title = "Очистка"
    subtitle = "Мусор Windows, кэши браузеров, программ и видеокарты"

    def __init__(self, win):
        super().__init__(win)
        self.sizes: dict[str, tuple[int, int]] = {}
        self.rows: dict[str, CleanRow] = {}
        self.busy = False
        self.worker = None

        self.btn_all = button("Рекомендуемые", "text", None, self._select_default)
        self.btn_none = button("Снять всё", "text", None, lambda: self._select([]))
        self.btn_scan = button("Анализ", "tonal", "search", self.analyze)
        self.btn_clean = button("Очистить", "primary", "trash", self.clean)
        self.btn_stop = button("Стоп", "danger", "stop", self._stop)
        self.btn_stop.hide()
        for b in (self.btn_all, self.btn_none, self.btn_scan, self.btn_clean, self.btn_stop):
            self.actions.addWidget(b)

        card = Card()
        top = QHBoxLayout()
        self.total = label("Нажмите «Анализ»", "big")
        top.addWidget(self.total, 1)
        top.addWidget(label("Не трогать файлы новее, дней:", "muted"))
        self.age = QSpinBox()
        self.age.setRange(0, 365)
        self.age.setValue(int(cfg().get("min_age_days", 0)))
        self.age.valueChanged.connect(lambda v: cfg().set("min_age_days", v))
        top.addWidget(self.age)
        card.v.addLayout(top)
        self.status = label("", "muted")
        card.v.addWidget(self.status)
        self.bar = QProgressBar()
        self.bar.setRange(0, 0)
        self.bar.setTextVisible(False)
        self.bar.hide()
        card.v.addWidget(self.bar)
        self.body.addWidget(card)

        selected = cfg().get("clean_selected")
        selected = set(default_ids() if selected is None else selected)
        for g in GROUPS:
            self.body.addWidget(label(g.upper(), "groupTitle"))
            for cat in [c for c in CATEGORIES if c.group == g]:
                row = CleanRow(cat)
                row.switch.set_silent(cat.id in selected)
                row.switch.toggled.connect(self._changed)
                self.rows[cat.id] = row
                self.body.addWidget(row)
        self.body.addStretch(1)

    # ── выбор
    def selected_ids(self) -> list[str]:
        return [cid for cid, r in self.rows.items() if r.switch.isChecked()]

    def _select(self, ids: list[str]) -> None:
        for cid, r in self.rows.items():
            r.switch.set_silent(cid in ids)
        self._changed()

    def _select_default(self) -> None:
        self._select(default_ids())

    def _changed(self) -> None:
        cfg().set("clean_selected", self.selected_ids())
        self._update_total()

    def _update_total(self) -> None:
        if not self.sizes:
            return
        size = sum(self.sizes.get(c, (0, 0))[0] for c in self.selected_ids())
        files = sum(self.sizes.get(c, (0, 0))[1] for c in self.selected_ids())
        self.total.setText(f"Можно освободить: {human_size(size)}")
        self.status.setText(f"Выбрано категорий: {len(self.selected_ids())} · файлов: {files}")

    # ── состояние
    def _busy(self, on: bool, text: str = "") -> None:
        self.busy = on
        for b in (self.btn_scan, self.btn_clean, self.btn_all, self.btn_none):
            b.setEnabled(not on)
        self.btn_stop.setVisible(on)
        self.bar.setVisible(on)
        if text:
            self.status.setText(text)

    def _stop(self) -> None:
        if self.worker:
            self.worker.cancel()

    # ── анализ
    def analyze(self) -> None:
        if self.busy:
            return
        self._busy(True, "Идёт анализ…")
        age = self.age.value()

        def job(w):
            cl = Cleaner(age)
            for cat in CATEGORIES:
                if w.is_cancelled():
                    break
                r = cl.scan(cat, w.is_cancelled)
                w.progress.emit((cat.id, r.size, r.files))

        self.worker = run_async(self, job, self._scan_done, self._scan_progress)

    def _scan_progress(self, item) -> None:
        cid, size, files = item
        self.sizes[cid] = (size, files)
        self.rows[cid].right.setText(human_size(size) if size else "—")
        self._update_total()

    def _scan_done(self, _res, err) -> None:
        self._busy(False)
        self._update_total()
        if err:
            self.win.toast(f"Ошибка анализа: {err}", "error")

    # ── очистка
    def clean(self) -> None:
        if self.busy:
            return
        ids = self.selected_ids()
        if not ids:
            self.win.toast("Ничего не выбрано")
            return
        size = sum(self.sizes.get(c, (0, 0))[0] for c in ids)
        note = f"\n\nПримерно {human_size(size)} будет освобождено." if size else ""
        if any(self.rows[c].cat.danger for c in ids):
            note += "\n\nВ выборе есть категории с пометкой «осторожно» — отменить это действие нельзя."
        if not is_admin() and any(self.rows[c].cat.admin for c in ids):
            note += "\n\nБез прав администратора часть системных категорий очистится не полностью."
        if not ask(self, "Очистка", f"Очистить выбранные категории ({len(ids)})?{note}", "Очистить"):
            return
        self._busy(True, "Идёт очистка…")
        age = self.age.value()

        def job(w):
            return run_selected(ids, age, lambda cid, r: w.progress.emit((cid, r)), w.is_cancelled)

        def prog(item):
            cid, r = item
            self.rows[cid].right.setText("− " + human_size(r.freed))

        self.worker = run_async(self, job, self._clean_done, prog)

    def _clean_done(self, res, err) -> None:
        self._busy(False)
        if err or res is None:
            self.win.toast(f"Ошибка очистки: {err}", "error")
            return
        cfg().add_history("manual", res.freed, res.files, res.errors)
        msg = f"Освобождено {human_size(res.freed)} · удалено файлов: {res.files}"
        if res.errors:
            msg += f" · пропущено (занято/нет доступа): {res.errors}"
        self.win.toast(msg, "ok")
        self.sizes.clear()
        self.analyze()
