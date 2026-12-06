"""Список установленных программ и их удаление."""
from __future__ import annotations

import subprocess
from dataclasses import dataclass

from . import registry as reg

UNINST = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"
WOW = r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"


@dataclass
class App:
    name: str
    publisher: str
    version: str
    size_kb: int
    date: str
    uninstall: str
    quiet: str
    location: str


def _fmt_date(s) -> str:
    s = str(s or "")
    return f"{s[6:8]}.{s[4:6]}.{s[:4]}" if len(s) == 8 and s.isdigit() else ""


def list_apps() -> list[App]:
    apps: dict[str, App] = {}
    for hive, path in (("HKLM", UNINST), ("HKLM", WOW), ("HKCU", UNINST)):
        for sub in reg.subkeys(hive, path):
            kp = f"{path}\\{sub}"
            g = lambda n: reg.read(hive, kp, n)
            name, un = g("DisplayName"), g("UninstallString")
            if not name or not un or g("SystemComponent") == 1 or g("ParentKeyName"):
                continue
            size = g("EstimatedSize")
            app = App(str(name), str(g("Publisher") or ""), str(g("DisplayVersion") or ""),
                      int(size) if isinstance(size, int) else 0, _fmt_date(g("InstallDate")),
                      str(un), str(g("QuietUninstallString") or ""), str(g("InstallLocation") or ""))
            apps.setdefault(app.name.lower() + app.version, app)
    return sorted(apps.values(), key=lambda a: a.name.lower())


def uninstall(app: App, quiet: bool = False) -> None:
    cmd = app.quiet if (quiet and app.quiet) else app.uninstall
    subprocess.Popen(cmd, shell=True)
