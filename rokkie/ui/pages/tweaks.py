from __future__ import annotations

from PyQt6.QtWidgets import QLineEdit

from ...core.admin import is_admin
from ...core.config import cfg
from ...core.system import create_restore_point
from ...core.tweaks import GROUPS, TWEAKS, Tweak
from ..widgets import Page, ToggleRow, label, run_async, tag


class TweakRow(ToggleRow):
    def __init__(self, t: Tweak):
        tags = []
        if t.needs_admin:
            tags.append(tag("админ", "admin"))
        if t.risk == "medium":
            tags.append(tag("с осторожностью", "warn"))
        elif t.risk == "high":
            tags.append(tag("осторожно", "danger"))
        if t.reboot:
            tags.append(tag("нужна перезагрузка"))
        super().__init__(t.title, t.desc, tags)
        self.t = t


class TweaksPage(Page):
    title = "Твики Windows"
    subtitle = "Обновления, производительность, приватность. Каждое изменение обратимо"

    def __init__(self, win):
        super().__init__(win)
        self.rows: dict[str, TweakRow] = {}
        self.headers: dict[str, object] = {}
        self.loaded = False
        self.restore_done = False
        self.search = QLineEdit()
        self.search.setPlaceholderText("Поиск твиков…")
        self.search.setMinimumWidth(240)
        self.search.textChanged.connect(self._filter)
        self.actions.addWidget(self.search)

        for g in GROUPS:
            h = label(g.upper(), "groupTitle")
            self.headers[g] = h
            self.body.addWidget(h)
            for t in [x for x in TWEAKS if x.group == g]:
                row = TweakRow(t)
                row.setEnabled(False)
                row.switch.toggled.connect(lambda on, r=row: self._toggled(r, on))
                self.rows[t.id] = row
                self.body.addWidget(row)
        self.body.addStretch(1)

    def on_show(self) -> None:
        if self.loaded:
            return
        self.loaded = True

        def job(_w):
            return {t.id: t.state() for t in TWEAKS}

        def done(states, err):
            if err or not states:
                self.loaded = False
                return
            for tid, on in states.items():
                row = self.rows[tid]
                row.switch.set_silent(bool(on))
                row.setEnabled(True)

        run_async(self, job, done)

    def refresh(self) -> None:
        self.loaded = False
        self.on_show()

    def _filter(self, text: str) -> None:
        q = text.strip().lower()
        for g in GROUPS:
            any_vis = False
            for t in [x for x in TWEAKS if x.group == g]:
                vis = not q or q in t.title.lower() or q in t.desc.lower()
                self.rows[t.id].setVisible(vis)
                any_vis |= vis
            self.headers[g].setVisible(any_vis)

    def _toggled(self, row: TweakRow, on: bool) -> None:
        t = row.t
        if t.needs_admin and not is_admin():
            row.switch.set_silent(not on)
            self.win.need_admin("Для этого твика нужны права администратора.")
            return
        row.setEnabled(False)
        make_rp = cfg().get("restore_point", True) and not self.restore_done and t.needs_admin

        def job(_w):
            note = ""
            if make_rp:
                ok, msg = create_restore_point("Rokkie: " + t.title[:60])
                note = "" if ok else "точка восстановления не создана"
            errs = t.apply() if on else t.revert()
            return errs, t.state(), note, make_rp

        def done(res, err):
            row.setEnabled(True)
            if err or res is None:
                row.switch.set_silent(not on)
                self.win.toast(f"Ошибка: {err}", "error")
                return
            errs, state, note, tried = res
            if tried:
                self.restore_done = True
            row.switch.set_silent(state)
            if errs:
                self.win.toast("Выполнено не полностью: " + errs[0][:140], "error")
            else:
                msg = "Применено" if on else "Возвращено по умолчанию"
                if t.reboot:
                    msg += " · потребуется перезагрузка"
                if note:
                    msg += f" ({note})"
                self.win.toast(f"{msg}: {t.title}", "ok")

        run_async(self, job, done)
