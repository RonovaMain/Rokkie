"""Права администратора и перезапуск с повышением."""
from __future__ import annotations

import ctypes
import os
import sys

from .utils import IS_WIN


def is_admin() -> bool:
    if not IS_WIN:
        return hasattr(os, "geteuid") and os.geteuid() == 0
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())  # type: ignore[attr-defined]
    except Exception:
        return False


def frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def self_command(*args: str) -> tuple[str, str]:
    """(исполняемый файл, строка параметров) для повторного запуска самого себя."""
    if frozen():
        return sys.executable, " ".join(args)
    exe = sys.executable
    if exe.lower().endswith("python.exe"):
        pw = exe[:-10] + "pythonw.exe"
        if os.path.exists(pw):
            exe = pw
    script = os.path.abspath(sys.argv[0])
    return exe, " ".join([f'"{script}"', *args])


def relaunch_as_admin(*extra: str) -> bool:
    if not IS_WIN:
        return False
    exe, params = self_command("--elevated", *extra)
    try:
        rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, params, None, 1)  # type: ignore[attr-defined]
        return rc > 32
    except Exception:
        return False
