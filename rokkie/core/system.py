"""Системные операции: CompactOS, точки восстановления, перезапуск Проводника, кэш значков."""
from __future__ import annotations

import glob
import os
import subprocess
import time

from .config import cfg
from .utils import IS_WIN, run, run_ps


def create_restore_point(desc: str = "Rokkie") -> tuple[bool, str]:
    rc, out = run_ps(
        f"Checkpoint-Computer -Description '{desc}' -RestorePointType MODIFY_SETTINGS -ErrorAction Stop",
        timeout=240)
    return rc == 0, out.strip()


def compactos_state():
    """True / False / None (не удалось определить). Вывод compact.exe локализован — смотрим на маркеры."""
    rc, out = run(["compact.exe", "/CompactOS:query"], timeout=30)
    t = f" {out.lower()} "
    if rc == 0:
        neg = any(m in t for m in (" not ", " не ", "nicht", " pas ", " no ", " non "))
        pos = any(m in t for m in ("compact", "сжат", "komprim", "compress"))
        if pos:
            return not neg
    hint = cfg().get("compactos_hint")
    return hint if isinstance(hint, bool) else None


def restart_explorer() -> None:
    run(["taskkill", "/f", "/im", "explorer.exe"], timeout=20)
    time.sleep(1)
    if IS_WIN:
        subprocess.Popen(["explorer.exe"])


def rebuild_icon_cache() -> int:
    run(["taskkill", "/f", "/im", "explorer.exe"], timeout=20)
    time.sleep(1)
    local = os.environ.get("LOCALAPPDATA", "")
    n = 0
    for pattern in (os.path.join(local, "IconCache.db"),
                    os.path.join(local, "Microsoft", "Windows", "Explorer", "iconcache_*.db")):
        for f in glob.glob(pattern):
            try:
                os.remove(f)
                n += 1
            except OSError:
                pass
    if IS_WIN:
        subprocess.Popen(["explorer.exe"])
    return n
