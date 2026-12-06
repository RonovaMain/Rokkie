"""Очистка мусора и кэшей: описание категорий, анализ и безопасное удаление."""
from __future__ import annotations

import ctypes
import glob
import os
import stat
import time
from dataclasses import dataclass, field
from typing import Callable, Optional

from .log import log
from .utils import IS_WIN, fixed_drives, is_reparse, run

Cancel = Optional[Callable[[], bool]]


@dataclass
class Category:
    id: str
    group: str
    title: str
    desc: str
    paths: list = field(default_factory=list)
    admin: bool = False
    default: bool = True
    danger: bool = False
    special: str = ""          # recycle | dns | evtlogs | wu


@dataclass
class ScanResult:
    size: int = 0
    files: int = 0


@dataclass
class CleanResult:
    freed: int = 0
    files: int = 0
    errors: int = 0
    samples: list = field(default_factory=list)

    def add(self, other: "CleanResult") -> None:
        self.freed += other.freed
        self.files += other.files
        self.errors += other.errors
        self.samples = (self.samples + other.samples)[:8]


# ───────────────────────── описание категорий ─────────────────────────

G_WIN, G_BR, G_APP, G_DEV, G_GPU = "Windows", "Браузеры", "Программы", "Для разработчиков", "Видеокарта и игры"
LA, AD, PD, UP = "%LOCALAPPDATA%", "%APPDATA%", "%ProgramData%", "%USERPROFILE%"
SR = "%SystemRoot%"
BR_NOTE = "Только кэш: пароли, куки, история и закладки не затрагиваются. Закройте браузер для полной очистки."


def _chromium(cid: str, name: str, root: str) -> Category:
    return Category(cid, G_BR, f"{name}: кэш", BR_NOTE, [
        root + r"\*\Cache", root + r"\*\Code Cache", root + r"\*\GPUCache",
        root + r"\*\Service Worker\CacheStorage", root + r"\ShaderCache", root + r"\GrShaderCache",
    ])


def _opera(cid: str, name: str, folder: str) -> Category:
    root = LA + "\\Opera Software\\" + folder
    return Category(cid, G_BR, f"{name}: кэш", BR_NOTE,
                    [root + r"\Cache", root + r"\Code Cache", root + r"\GPUCache"])


CATEGORIES: list[Category] = [
    # ── Windows
    Category("user_temp", G_WIN, "Временные файлы пользователя",
             "Папка %TEMP% — мусор, который оставляют установщики и программы.",
             ["%TEMP%", LA + r"\Temp"]),
    Category("win_temp", G_WIN, "Временные файлы Windows",
             r"C:\Windows\Temp. Нужны права администратора.", [SR + r"\Temp"], admin=True),
    Category("recycle", G_WIN, "Корзина", "Удалённые файлы на всех локальных дисках.", special="recycle"),
    Category("thumbs", G_WIN, "Кэш эскизов",
             "Миниатюры изображений и видео в Проводнике (пересоздаются сами).",
             [LA + r"\Microsoft\Windows\Explorer\thumbcache_*.db"]),
    Category("wer", G_WIN, "Отчёты об ошибках Windows", "Архивы и очереди отчётов WER.",
             [PD + r"\Microsoft\Windows\WER\ReportArchive", PD + r"\Microsoft\Windows\WER\ReportQueue",
              PD + r"\Microsoft\Windows\WER\Temp", LA + r"\Microsoft\Windows\WER"], admin=True),
    Category("dumps", G_WIN, "Дампы памяти и сбоев", "Minidump, MEMORY.DMP, CrashDumps.",
             [LA + r"\CrashDumps", SR + r"\Minidump", SR + r"\MEMORY.DMP", SR + r"\LiveKernelReports\*.dmp"],
             admin=True),
    Category("logs", G_WIN, "Журналы обслуживания Windows", "Логи CBS и DISM.",
             [SR + r"\Logs\CBS\*.log", SR + r"\Logs\DISM\*.log"], admin=True),
    Category("wu_cache", G_WIN, "Кэш Центра обновления",
             "SoftwareDistribution\\Download. Служба обновлений на время очистки останавливается.",
             [SR + r"\SoftwareDistribution\Download"], admin=True, special="wu"),
    Category("do_cache", G_WIN, "Кэш оптимизации доставки", "Файлы, скачанные для раздачи другим ПК.",
             [SR + r"\ServiceProfiles\NetworkService\AppData\Local\Microsoft\Windows\DeliveryOptimization\Cache"],
             admin=True),
    Category("dns", G_WIN, "Кэш DNS", "Сброс кэша DNS-имён (ipconfig /flushdns).", special="dns", admin=True),
    Category("recent", G_WIN, "Список недавних документов",
             "Ярлыки в «Недавних». Закреплённые элементы списков переходов остаются.",
             [AD + r"\Microsoft\Windows\Recent\*.lnk"], default=False),
    Category("evtlogs", G_WIN, "Журналы событий Windows",
             "Очищает все журналы Просмотра событий. Диагностика прошлых сбоев станет невозможной.",
             special="evtlogs", admin=True, default=False, danger=True),
    # ── Браузеры
    _chromium("br_chrome", "Google Chrome", LA + r"\Google\Chrome\User Data"),
    _chromium("br_edge", "Microsoft Edge", LA + r"\Microsoft\Edge\User Data"),
    _chromium("br_brave", "Brave", LA + r"\BraveSoftware\Brave-Browser\User Data"),
    _chromium("br_vivaldi", "Vivaldi", LA + r"\Vivaldi\User Data"),
    _chromium("br_yandex", "Яндекс Браузер", LA + r"\Yandex\YandexBrowser\User Data"),
    _opera("br_opera", "Opera", "Opera Stable"),
    _opera("br_operagx", "Opera GX", "Opera GX Stable"),
    Category("br_firefox", G_BR, "Mozilla Firefox: кэш", BR_NOTE,
             [LA + r"\Mozilla\Firefox\Profiles\*\cache2", LA + r"\Mozilla\Firefox\Profiles\*\startupCache",
              LA + r"\Mozilla\Firefox\Profiles\*\jumpListCache"]),
    # ── Программы
    Category("app_discord", G_APP, "Discord: кэш", "Кэш изображений и скриптов.",
             [AD + r"\discord\Cache", AD + r"\discord\Code Cache", AD + r"\discord\GPUCache"]),
    Category("app_spotify", G_APP, "Spotify: кэш", "Скачанные в кэш треки и данные.",
             [LA + r"\Spotify\Storage", LA + r"\Spotify\Data"]),
    Category("app_steam", G_APP, "Steam: веб-кэш", "htmlcache встроенного браузера Steam.",
             [LA + r"\Steam\htmlcache"]),
    Category("app_teams", G_APP, "Microsoft Teams: кэш", "Кэш классической и новой версии Teams.",
             [AD + r"\Microsoft\Teams\Cache", AD + r"\Microsoft\Teams\Code Cache",
              AD + r"\Microsoft\Teams\GPUCache", LA + r"\Packages\MSTeams_8wekyb3d8bbwe\LocalCache"]),
    Category("app_slack", G_APP, "Slack: кэш", "",
             [AD + r"\Slack\Cache", AD + r"\Slack\Code Cache", AD + r"\Slack\GPUCache"]),
    Category("app_vscode", G_APP, "Visual Studio Code: кэш и логи", "",
             [AD + r"\Code\Cache", AD + r"\Code\CachedData", AD + r"\Code\CachedExtensionVSIXs",
              AD + r"\Code\Code Cache", AD + r"\Code\GPUCache", AD + r"\Code\logs"]),
    # ── Разработка
    Category("dev_pip", G_DEV, "Кэш pip", "Скачанные пакеты Python.", [LA + r"\pip\Cache"]),
    Category("dev_npm", G_DEV, "Кэш npm", "", [LA + r"\npm-cache"]),
    Category("dev_nuget", G_DEV, "Кэш NuGet", "", [LA + r"\NuGet\v3-cache"]),
    Category("dev_android", G_DEV, "Кэш Android SDK/эмуляторов", "~/.android/cache и build-cache.",
             [UP + r"\.android\cache", UP + r"\.android\build-cache"]),
    Category("dev_gradle", G_DEV, "Кэш Gradle",
             "Может занимать гигабайты, но следующая сборка заново скачает зависимости.",
             [UP + r"\.gradle\caches"], default=False),
    # ── GPU
    Category("gpu_shader", G_GPU, "Кэш шейдеров (NVIDIA / AMD / DirectX)",
             "Пересоздаётся при запуске игр — первые минуты возможны подтормаживания.",
             [LA + r"\NVIDIA\DXCache", LA + r"\NVIDIA\GLCache", LA + r"\D3DSCache", LA + r"\AMD\DxCache",
              LA + r"\AMD\GLCache"], default=False),
]

BY_ID = {c.id: c for c in CATEGORIES}


def default_ids() -> list[str]:
    return [c.id for c in CATEGORIES if c.default]


# ───────────────────────── низкоуровневые операции ─────────────────────────

def _protected_roots() -> set[str]:
    names = ("USERPROFILE", "SystemRoot", "WINDIR", "LOCALAPPDATA", "APPDATA", "ProgramData",
             "ProgramFiles", "ProgramFiles(x86)", "HOMEDRIVE", "SystemDrive")
    roots = {os.path.normcase(os.path.normpath(os.environ[n])) for n in names if os.environ.get(n)}
    return roots


def _safe(path: str) -> bool:
    norm = os.path.normpath(path)
    parts = [x for x in norm.replace("/", "\\").split("\\") if x]
    if len(parts) < 3:
        return False
    return os.path.normcase(norm) not in _protected_roots()


def resolve_targets(cat: Category) -> list[str]:
    out, seen = [], set()
    for pat in cat.paths:
        p = os.path.expandvars(pat)
        if "%" in p:
            continue
        cands = glob.glob(p) if "*" in p else ([p] if os.path.lexists(p) else [])
        for c in cands:
            key = os.path.normcase(os.path.normpath(c))
            if key in seen or not _safe(key):
                continue
            seen.add(key)
            out.append(c)
    return out


def scan_dir(path: str, cutoff: Optional[float], cancel: Cancel = None) -> tuple[int, int]:
    size = files = 0
    stack = [path]
    while stack:
        d = stack.pop()
        try:
            with os.scandir(d) as it:
                for e in it:
                    if cancel and cancel():
                        return size, files
                    try:
                        st = e.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    if is_reparse(st):
                        continue
                    if stat.S_ISDIR(st.st_mode):
                        stack.append(e.path)
                    elif cutoff is None or st.st_mtime < cutoff:
                        size += st.st_size
                        files += 1
        except OSError:
            continue
    return size, files


def _remove_file(path: str) -> None:
    try:
        os.unlink(path)
    except PermissionError:
        os.chmod(path, stat.S_IWRITE)
        os.unlink(path)


def clean_dir(path: str, cutoff: Optional[float], res: CleanResult, cancel: Cancel = None) -> None:
    """Удаляет СОДЕРЖИМОЕ папки (саму папку не трогает)."""
    try:
        entries = list(os.scandir(path))
    except OSError as e:
        res.errors += 1
        res.samples.append(f"{path}: {e.strerror or e}")
        return
    for e in entries:
        if cancel and cancel():
            return
        try:
            st = e.stat(follow_symlinks=False)
            if is_reparse(st):
                os.rmdir(e.path) if stat.S_ISDIR(st.st_mode) else os.unlink(e.path)
                continue
            if stat.S_ISDIR(st.st_mode):
                clean_dir(e.path, cutoff, res, cancel)
                try:
                    os.rmdir(e.path)
                except OSError:
                    pass
            else:
                if cutoff is not None and st.st_mtime >= cutoff:
                    continue
                _remove_file(e.path)
                res.freed += st.st_size
                res.files += 1
        except OSError as ex:
            res.errors += 1
            if len(res.samples) < 8:
                res.samples.append(f"{e.path}: {ex.strerror or ex}")


# ───────────────────────── специальные категории ─────────────────────────

def _recycle_size() -> ScanResult:
    r = ScanResult()
    for drv in fixed_drives():
        s, n = scan_dir(drv + "$Recycle.Bin", None)
        r.size += s
        r.files += n
    return r


def _empty_recycle() -> None:
    if IS_WIN:
        # SHERB_NOCONFIRMATION | SHERB_NOPROGRESSUI | SHERB_NOSOUND
        ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 7)  # type: ignore[attr-defined]


def _svc_running(name: str) -> bool:
    try:
        import psutil
        return psutil.win_service_get(name).status() == "running"
    except Exception:
        return False


def _stop_service(name: str, timeout: float = 25.0) -> bool:
    was = _svc_running(name)
    if was:
        run(["sc", "stop", name], timeout=30)
        end = time.time() + timeout
        while time.time() < end and _svc_running(name):
            time.sleep(0.5)
    return was


# ───────────────────────── основной класс ─────────────────────────

class Cleaner:
    def __init__(self, min_age_days: float = 0):
        self.cutoff = time.time() - min_age_days * 86400 if min_age_days and min_age_days > 0 else None

    def scan(self, cat: Category, cancel: Cancel = None) -> ScanResult:
        if cat.special == "recycle":
            return _recycle_size()
        if cat.special in ("dns", "evtlogs"):
            return ScanResult()
        res = ScanResult()
        for t in resolve_targets(cat):
            if cancel and cancel():
                break
            try:
                st = os.lstat(t)
            except OSError:
                continue
            if stat.S_ISDIR(st.st_mode) and not is_reparse(st):
                s, n = scan_dir(t, self.cutoff, cancel)
                res.size += s
                res.files += n
            elif stat.S_ISREG(st.st_mode) and (self.cutoff is None or st.st_mtime < self.cutoff):
                res.size += st.st_size
                res.files += 1
        return res

    def clean(self, cat: Category, cancel: Cancel = None) -> CleanResult:
        res = CleanResult()
        try:
            if cat.special == "recycle":
                before = _recycle_size()
                _empty_recycle()
                res.freed, res.files = before.size, before.files
            elif cat.special == "dns":
                run(["ipconfig", "/flushdns"], timeout=20)
            elif cat.special == "evtlogs":
                rc, out = run(["wevtutil", "el"], timeout=30)
                for name in [x.strip() for x in out.splitlines() if x.strip()]:
                    if cancel and cancel():
                        break
                    if run(["wevtutil", "cl", name], timeout=30)[0] == 0:
                        res.files += 1
            else:
                restart = _stop_service("wuauserv") if cat.special == "wu" else False
                try:
                    for t in resolve_targets(cat):
                        if cancel and cancel():
                            break
                        try:
                            st = os.lstat(t)
                        except OSError:
                            continue
                        if stat.S_ISDIR(st.st_mode) and not is_reparse(st):
                            clean_dir(t, self.cutoff, res, cancel)
                        elif stat.S_ISREG(st.st_mode):
                            if self.cutoff is not None and st.st_mtime >= self.cutoff:
                                continue
                            try:
                                _remove_file(t)
                                res.freed += st.st_size
                                res.files += 1
                            except OSError as ex:
                                res.errors += 1
                                res.samples.append(f"{t}: {ex.strerror or ex}")
                finally:
                    if restart:
                        run(["sc", "start", "wuauserv"], timeout=30)
        except Exception as e:  # категория не должна ронять всю очистку
            log.exception("clean %s", cat.id)
            res.errors += 1
            res.samples.append(str(e))
        return res


def run_selected(ids: list[str], min_age_days: float = 0,
                 on_progress: Optional[Callable[[str, CleanResult], None]] = None,
                 cancel: Cancel = None) -> CleanResult:
    cl = Cleaner(min_age_days)
    total = CleanResult()
    for cid in ids:
        cat = BY_ID.get(cid)
        if cat is None:
            continue
        if cancel and cancel():
            break
        r = cl.clean(cat, cancel)
        total.add(r)
        if on_progress:
            on_progress(cid, r)
    log.info("Очистка: освобождено %s байт, файлов %s, ошибок %s", total.freed, total.files, total.errors)
    return total
