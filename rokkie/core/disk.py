"""Анализ диска: крупные файлы, дубликаты, отправка в корзину."""
from __future__ import annotations

import ctypes
import hashlib
import heapq
import os
import stat
from collections import defaultdict
from ctypes import wintypes
from typing import Callable, Optional

from .utils import IS_WIN, is_reparse

Cancel = Optional[Callable[[], bool]]
SKIP_DIRS = {"$recycle.bin", "system volume information", "windows", "$windows.~bt", "$windowsapps"}


def _walk(root: str, cancel: Cancel, skip_system: bool):
    stack = [root]
    while stack:
        d = stack.pop()
        if cancel and cancel():
            return
        try:
            with os.scandir(d) as it:
                for e in it:
                    try:
                        st = e.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    if is_reparse(st):
                        continue
                    if stat.S_ISDIR(st.st_mode):
                        if skip_system and e.name.lower() in SKIP_DIRS:
                            continue
                        stack.append(e.path)
                    elif stat.S_ISREG(st.st_mode):
                        yield e.path, st.st_size, st.st_mtime
        except OSError:
            continue


def find_large(root: str, min_size: int, limit: int = 300, progress: Optional[Callable[[str], None]] = None,
               cancel: Cancel = None) -> list[tuple[str, int, float]]:
    heap: list[tuple[int, str, float]] = []
    n = 0
    for path, size, mtime in _walk(root, cancel, True):
        n += 1
        if progress and n % 2000 == 0:
            progress(path)
        if size >= min_size:
            item = (size, path, mtime)
            if len(heap) < limit:
                heapq.heappush(heap, item)
            elif size > heap[0][0]:
                heapq.heapreplace(heap, item)
    return [(p, s, m) for s, p, m in sorted(heap, reverse=True)]


def _hash(path: str, partial: bool) -> Optional[str]:
    h = hashlib.blake2b(digest_size=16)
    try:
        with open(path, "rb") as f:
            if partial:
                h.update(f.read(65536))
            else:
                while chunk := f.read(1 << 20):
                    h.update(chunk)
    except OSError:
        return None
    return h.hexdigest()


def find_duplicates(root: str, min_size: int = 1 << 20, progress: Optional[Callable[[str], None]] = None,
                    cancel: Cancel = None) -> list[list[tuple[str, int, float]]]:
    by_size: dict[int, list[tuple[str, float]]] = defaultdict(list)
    for path, size, mtime in _walk(root, cancel, True):
        if size >= min_size:
            by_size[size].append((path, mtime))
    groups = []
    for size, items in by_size.items():
        if cancel and cancel():
            break
        if len(items) < 2:
            continue
        part: dict[str, list] = defaultdict(list)
        for path, mtime in items:
            if progress:
                progress(path)
            h = _hash(path, True)
            if h:
                part[h].append((path, mtime))
        for cand in part.values():
            if len(cand) < 2:
                continue
            full: dict[str, list] = defaultdict(list)
            for path, mtime in cand:
                if cancel and cancel():
                    break
                h = _hash(path, False)
                if h:
                    full[h].append((path, size, mtime))
            groups += [g for g in full.values() if len(g) > 1]
    groups.sort(key=lambda g: g[0][1] * (len(g) - 1), reverse=True)
    return groups


class _SHFILEOPSTRUCT(ctypes.Structure):
    _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR),
                ("pTo", wintypes.LPCWSTR), ("fFlags", ctypes.c_ushort), ("fAnyOperationsAborted", wintypes.BOOL),
                ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR)]


def send_to_recycle(paths: list[str]) -> bool:
    """Отправка в корзину (можно восстановить). Возвращает True, если операция выполнена."""
    if not IS_WIN or not paths:
        return False
    buf = ctypes.create_unicode_buffer("\0".join(paths) + "\0")   # двойной нуль в конце
    op = _SHFILEOPSTRUCT()
    op.wFunc = 3                       # FO_DELETE
    op.pFrom = ctypes.cast(buf, wintypes.LPCWSTR)
    op.fFlags = 0x40 | 0x10 | 0x4 | 0x400   # ALLOWUNDO | NOCONFIRMATION | SILENT | NOERRORUI
    rc = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))  # type: ignore[attr-defined]
    return rc == 0 and not op.fAnyOperationsAborted
