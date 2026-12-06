"""Менеджер автозагрузки (реестр Run + папки Startup) с переключателем как в Диспетчере задач."""
from __future__ import annotations

import os
import struct
import time
from dataclasses import dataclass

from . import registry as reg
from .admin import self_command

RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN32 = r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Run"
APPR = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved"


@dataclass
class StartupEntry:
    name: str
    command: str
    source: str
    hive: str            # HKCU / HKLM
    run_path: str        # ключ Run или "" для папки
    appr_path: str       # ключ StartupApproved\...
    folder: str = ""     # путь к файлу в папке автозагрузки
    enabled: bool = True

    @property
    def needs_admin(self) -> bool:
        return self.hive == "HKLM"


def _enabled(hive: str, appr_path: str, name: str) -> bool:
    data = reg.read(hive, appr_path, name)
    if isinstance(data, (bytes, bytearray)) and data:
        return data[0] % 2 == 0
    return True


def _folder_entries(path: str, hive: str, source: str) -> list[StartupEntry]:
    out = []
    if not os.path.isdir(path):
        return out
    for fn in os.listdir(path):
        if fn.lower() == "desktop.ini":
            continue
        full = os.path.join(path, fn)
        out.append(StartupEntry(fn, full, source, hive, "", APPR + r"\StartupFolder", full,
                                _enabled(hive, APPR + r"\StartupFolder", fn)))
    return out


def list_entries() -> list[StartupEntry]:
    out: list[StartupEntry] = []
    for hive, run_path, appr, source in (
        ("HKCU", RUN, APPR + r"\Run", "Реестр (пользователь)"),
        ("HKLM", RUN, APPR + r"\Run", "Реестр (все пользователи)"),
        ("HKLM", RUN32, APPR + r"\Run32", "Реестр (32-бит)"),
    ):
        for name, value, _t in reg.values(hive, run_path):
            out.append(StartupEntry(name, str(value), source, hive, run_path, appr, "",
                                    _enabled(hive, appr, name)))
    appdata, pdata = os.environ.get("APPDATA", ""), os.environ.get("ProgramData", "")
    out += _folder_entries(os.path.join(appdata, r"Microsoft\Windows\Start Menu\Programs\Startup"),
                           "HKCU", "Папка автозагрузки (пользователь)")
    out += _folder_entries(os.path.join(pdata, r"Microsoft\Windows\Start Menu\Programs\Startup"),
                           "HKLM", "Папка автозагрузки (общая)")
    return out


def approval_bytes(enabled: bool) -> bytes:
    if enabled:
        return b"\x02" + b"\x00" * 11
    ft = int((time.time() + 11644473600) * 10_000_000)
    return b"\x03\x00\x00\x00" + struct.pack("<Q", ft)


def set_enabled(e: StartupEntry, enabled: bool) -> None:
    reg.write(e.hive, e.appr_path, e.name, "binary", approval_bytes(enabled))
    e.enabled = enabled


def delete(e: StartupEntry) -> None:
    if e.folder:
        os.remove(e.folder)
    else:
        reg.delete_value(e.hive, e.run_path, e.name)
    reg.delete_value(e.hive, e.appr_path, e.name)


# ── автозапуск самого Rokkie (в трее)
def self_autostart_enabled() -> bool:
    return reg.read("HKCU", RUN, "Rokkie") is not None


def set_self_autostart(on: bool) -> None:
    if on:
        exe, args = self_command("--tray")
        reg.write("HKCU", RUN, "Rokkie", "sz", f'"{exe}" {args}'.strip())
    else:
        reg.delete_value("HKCU", RUN, "Rokkie")
