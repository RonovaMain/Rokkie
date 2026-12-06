"""Тонкая обёртка над winreg (на не-Windows модуль импортируется, но ничего не делает)."""
from __future__ import annotations

try:
    import winreg
except ImportError:  # pragma: no cover
    winreg = None  # type: ignore[assignment]

DELETE = object()   # «удалить значение» в качестве off-состояния


def available() -> bool:
    return winreg is not None


def _hive(name: str):
    return {"HKCU": winreg.HKEY_CURRENT_USER, "HKLM": winreg.HKEY_LOCAL_MACHINE}[name]


def _kind(name: str) -> int:
    return {"dword": winreg.REG_DWORD, "sz": winreg.REG_SZ, "binary": winreg.REG_BINARY,
            "expand": winreg.REG_EXPAND_SZ}[name]


def read(hive: str, path: str, name: str, default=None):
    if winreg is None:
        return default
    try:
        with winreg.OpenKey(_hive(hive), path, 0, winreg.KEY_READ) as k:
            return winreg.QueryValueEx(k, name)[0]
    except OSError:
        return default


def write(hive: str, path: str, name: str, kind: str, value) -> None:
    if winreg is None:
        raise OSError("Реестр доступен только в Windows")
    with winreg.CreateKeyEx(_hive(hive), path, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, name, 0, _kind(kind), value)


def delete_value(hive: str, path: str, name: str) -> None:
    if winreg is None:
        return
    try:
        with winreg.OpenKey(_hive(hive), path, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, name)
    except FileNotFoundError:
        pass


def key_exists(hive: str, path: str) -> bool:
    if winreg is None:
        return False
    try:
        with winreg.OpenKey(_hive(hive), path, 0, winreg.KEY_READ):
            return True
    except OSError:
        return False


def create_key(hive: str, path: str) -> None:
    if winreg is None:
        raise OSError("Реестр доступен только в Windows")
    with winreg.CreateKeyEx(_hive(hive), path, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, "", 0, winreg.REG_SZ, "")


def delete_tree(hive: str, path: str) -> None:
    if winreg is None:
        return
    try:
        k = winreg.OpenKey(_hive(hive), path, 0, winreg.KEY_ALL_ACCESS)
    except OSError:
        return
    with k:
        while True:
            try:
                sub = winreg.EnumKey(k, 0)
            except OSError:
                break
            delete_tree(hive, path + "\\" + sub)
    try:
        winreg.DeleteKey(_hive(hive), path)
    except OSError:
        pass


def subkeys(hive: str, path: str, view: int = 0) -> list[str]:
    if winreg is None:
        return []
    out = []
    try:
        with winreg.OpenKey(_hive(hive), path, 0, winreg.KEY_READ | view) as k:
            i = 0
            while True:
                try:
                    out.append(winreg.EnumKey(k, i))
                    i += 1
                except OSError:
                    break
    except OSError:
        pass
    return out


def values(hive: str, path: str, view: int = 0) -> list[tuple]:
    if winreg is None:
        return []
    out = []
    try:
        with winreg.OpenKey(_hive(hive), path, 0, winreg.KEY_READ | view) as k:
            i = 0
            while True:
                try:
                    out.append(winreg.EnumValue(k, i))
                    i += 1
                except OSError:
                    break
    except OSError:
        pass
    return out


def read_view(hive: str, path: str, name: str, view: int = 0, default=None):
    if winreg is None:
        return default
    try:
        with winreg.OpenKey(_hive(hive), path, 0, winreg.KEY_READ | view) as k:
            return winreg.QueryValueEx(k, name)[0]
    except OSError:
        return default
