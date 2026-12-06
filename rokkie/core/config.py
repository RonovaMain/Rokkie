"""Настройки и история Rokkie (JSON в %APPDATA%\\Rokkie)."""
from __future__ import annotations

import copy
import json
import os
import threading
import time
from pathlib import Path
from typing import Any


def data_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home())
    p = Path(base) / "Rokkie"
    p.mkdir(parents=True, exist_ok=True)
    return p


DEFAULTS: dict[str, Any] = {
    "theme": "dark",            # dark | light | system
    "accent": "teal",
    "tray_enabled": True,
    "close_to_tray": True,
    "start_minimized": True,
    "restore_point": True,
    "min_age_days": 0,
    "clean_selected": None,     # None -> категории по умолчанию
    "autoclean": {
        "enabled": False,
        "frequency": "daily",   # daily | weekly | monthly | logon
        "time": "03:00",
        "weekdays": [0],        # 0 = понедельник
        "day_of_month": 1,
        "notify": True,
        "min_age_days": 1,
    },
    "history": [],
    "stats": {"total_freed": 0, "total_runs": 0},
    "power_extra_guids": [],
    "compactos_hint": None,
}


def _merge(base: dict, new: dict) -> None:
    for k, v in new.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _merge(base[k], v)
        else:
            base[k] = v


class Config:
    def __init__(self, path: Path | None = None):
        self.path = path or (data_dir() / "config.json")
        self._lock = threading.RLock()
        self.data: dict[str, Any] = copy.deepcopy(DEFAULTS)
        self.load()

    def load(self) -> None:
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                _merge(self.data, loaded)
        except (OSError, ValueError):
            pass

    def save(self) -> None:
        with self._lock:
            try:
                tmp = str(self.path) + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(self.data, f, ensure_ascii=False, indent=2)
                os.replace(tmp, self.path)
            except OSError:
                pass

    def get(self, key: str, default: Any = None) -> Any:
        with self._lock:
            return copy.deepcopy(self.data.get(key, default))

    def set(self, key: str, value: Any) -> None:
        with self._lock:
            self.data[key] = value
            self.save()

    def set_nested(self, key: str, sub: str, value: Any) -> None:
        with self._lock:
            self.data.setdefault(key, {})[sub] = value
            self.save()

    def add_history(self, trigger: str, freed: int, files: int, errors: int) -> None:
        with self._lock:
            hist = self.data.setdefault("history", [])
            hist.insert(0, {
                "ts": time.strftime("%Y-%m-%d %H:%M"),
                "trigger": trigger, "freed": int(freed), "files": int(files), "errors": int(errors),
            })
            del hist[200:]
            st = self.data.setdefault("stats", {"total_freed": 0, "total_runs": 0})
            st["total_freed"] = int(st.get("total_freed", 0)) + int(freed)
            st["total_runs"] = int(st.get("total_runs", 0)) + 1
            self.save()

    def reset(self) -> None:
        with self._lock:
            keep = {k: self.data[k] for k in ("history", "stats")}
            self.data = copy.deepcopy(DEFAULTS)
            self.data.update(keep)
            self.save()


_cfg: Config | None = None


def cfg() -> Config:
    global _cfg
    if _cfg is None:
        _cfg = Config()
    return _cfg
