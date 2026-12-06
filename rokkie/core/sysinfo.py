"""Сведения о системе для панели «Обзор»."""
from __future__ import annotations

import os
import platform
import shutil
import time

from . import registry as reg
from .utils import fixed_drives


def os_name() -> str:
    try:
        name = reg.read("HKLM", r"SOFTWARE\Microsoft\Windows NT\CurrentVersion", "ProductName")
        build = int(reg.read("HKLM", r"SOFTWARE\Microsoft\Windows NT\CurrentVersion", "CurrentBuildNumber") or 0)
        if name:
            if build >= 22000:
                name = str(name).replace("Windows 10", "Windows 11")
            return f"{name} (сборка {build})"
    except Exception:
        pass
    return platform.platform()


def cpu_name() -> str:
    n = reg.read("HKLM", r"HARDWARE\DESCRIPTION\System\CentralProcessor\0", "ProcessorNameString")
    return str(n).strip() if n else (platform.processor() or "—")


def memory():
    import psutil
    return psutil.virtual_memory()


def uptime_text() -> str:
    import psutil
    s = int(time.time() - psutil.boot_time())
    d, s = divmod(s, 86400)
    h, s = divmod(s, 3600)
    m = s // 60
    return (f"{d} д " if d else "") + f"{h} ч {m} мин"


def drives() -> list[tuple[str, int, int]]:
    out = []
    for root in fixed_drives() or [os.path.abspath(os.sep)]:
        try:
            u = shutil.disk_usage(root)
            out.append((root, u.used, u.total))
        except OSError:
            pass
    return out


def system_drive() -> str:
    return (os.environ.get("SystemDrive", "C:") + "\\")
