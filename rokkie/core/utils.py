"""Мелкие общие помощники: запуск процессов, форматирование, диски."""
from __future__ import annotations

import ctypes
import os
import re
import subprocess
import sys
from typing import Callable, Optional

IS_WIN = sys.platform == "win32"
CREATE_NO_WINDOW = 0x08000000


def human_size(n: float) -> str:
    n = float(n)
    for unit in ("Б", "КБ", "МБ", "ГБ", "ТБ"):
        if n < 1024 or unit == "ТБ":
            return f"{int(n)} {unit}" if unit == "Б" else f"{n:.1f} {unit}"
        n /= 1024
    return "0 Б"


def _oem_encoding() -> str:
    if IS_WIN:
        try:
            return f"cp{ctypes.windll.kernel32.GetOEMCP()}"  # type: ignore[attr-defined]
        except Exception:
            pass
    return "utf-8"


def decode(data: bytes, enc: Optional[str] = None) -> str:
    """Декодирует вывод консольной программы (OEM-кодировка) и чистит NUL (sfc пишет UTF-16)."""
    text = None
    for e in (enc or _oem_encoding(), "utf-8"):
        try:
            text = data.decode(e)
            break
        except (UnicodeDecodeError, LookupError):
            continue
    if text is None:
        text = data.decode("utf-8", "replace")
    return text.replace("\x00", "")


def _popen_kwargs() -> dict:
    if not IS_WIN:
        return {}
    si = subprocess.STARTUPINFO()  # type: ignore[attr-defined]
    si.dwFlags |= subprocess.STARTF_USESHOWWINDOW  # type: ignore[attr-defined]
    si.wShowWindow = 0
    return {"creationflags": CREATE_NO_WINDOW, "startupinfo": si}


def run(cmd, timeout: int = 120, enc: Optional[str] = None) -> tuple[int, str]:
    """Запускает команду без окна консоли. Возвращает (код, вывод)."""
    try:
        p = subprocess.run(
            cmd, capture_output=True, timeout=timeout,
            stdin=subprocess.DEVNULL, **_popen_kwargs(),
        )
        return p.returncode, decode(p.stdout + p.stderr, enc)
    except subprocess.TimeoutExpired:
        return -1, "timeout"
    except OSError as e:
        return -2, str(e)


def run_ps(script: str, timeout: int = 120) -> tuple[int, str]:
    prefix = "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; $ProgressPreference='SilentlyContinue'; "
    return run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
         "-Command", prefix + script],
        timeout=timeout, enc="utf-8",
    )


def run_stream(cmd, on_line: Callable[[str], None], cancel: Optional[Callable[[], bool]] = None) -> int:
    """Запускает команду и построчно (по \\r и \\n) отдаёт вывод."""
    try:
        proc = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL, **_popen_kwargs(),
        )
    except OSError as e:
        on_line(f"Не удалось запустить: {e}")
        return -2
    buf = b""
    assert proc.stdout is not None
    while True:
        if cancel and cancel():
            proc.terminate()
            break
        chunk = proc.stdout.read1(512)  # type: ignore[attr-defined]
        if not chunk:
            break
        buf += chunk
        parts = re.split(rb"[\r\n]+", buf)
        buf = parts.pop()
        for part in parts:
            line = decode(part).strip()
            if line:
                on_line(line)
    if buf:
        line = decode(buf).strip()
        if line:
            on_line(line)
    return proc.wait()


def fixed_drives() -> list[str]:
    if not IS_WIN:
        return []
    out = []
    mask = ctypes.windll.kernel32.GetLogicalDrives()  # type: ignore[attr-defined]
    for i in range(26):
        if mask & (1 << i):
            root = f"{chr(65 + i)}:\\"
            if ctypes.windll.kernel32.GetDriveTypeW(root) == 3:  # type: ignore[attr-defined]
                out.append(root)
    return out


def open_in_explorer(path: str) -> None:
    try:
        if os.path.isdir(path):
            os.startfile(path)  # type: ignore[attr-defined]
        else:
            subprocess.Popen(f'explorer /select,"{path}"')
    except Exception:
        pass


def is_reparse(st: os.stat_result) -> bool:
    """Символьная ссылка или junction — по ним не ходим."""
    attrs = getattr(st, "st_file_attributes", 0)
    return bool(attrs & 0x400) or (st.st_mode & 0o170000) == 0o120000
