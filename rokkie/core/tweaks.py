"""Твики Windows: каждый твик — набор компонентов (реестр, службы, задачи, команды)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable

from . import registry as reg
from .config import cfg
from .log import log
from .utils import run

DELETE = reg.DELETE


# ───────────────────────── компоненты ─────────────────────────

class RegValue:
    optional = False

    def __init__(self, hive, path, name, kind, on, off=DELETE):
        self.hive, self.path, self.name, self.kind, self.on, self.off = hive, path, name, kind, on, off
        self.admin = hive == "HKLM"

    def is_on(self):
        cur = reg.read(self.hive, self.path, self.name)
        return cur is not None and cur == self.on

    def apply(self):
        reg.write(self.hive, self.path, self.name, self.kind, self.on)

    def revert(self):
        if self.off is DELETE:
            reg.delete_value(self.hive, self.path, self.name)
        else:
            reg.write(self.hive, self.path, self.name, self.kind, self.off)


class RegKey:
    """Твик = наличие раздела реестра (например, классическое контекстное меню Windows 11)."""
    optional = False

    def __init__(self, hive, path):
        self.hive, self.path = hive, path
        self.admin = hive == "HKLM"

    def is_on(self):
        return reg.key_exists(self.hive, self.path)

    def apply(self):
        reg.create_key(self.hive, self.path)

    def revert(self):
        reg.delete_tree(self.hive, self.path)


class Service:
    admin = True
    optional = False

    def __init__(self, name, default="demand"):
        self.name, self.default = name, default
        self._key = rf"SYSTEM\CurrentControlSet\Services\{name}"

    def exists(self):
        return reg.key_exists("HKLM", self._key)

    def is_on(self):
        if not self.exists():
            return None
        return reg.read("HKLM", self._key, "Start") == 4

    def apply(self):
        if not self.exists():
            return
        rc, out = run(["sc", "config", self.name, "start=", "disabled"])
        if rc != 0:
            raise RuntimeError(f"Служба {self.name}: {out.strip()[:160]}")
        run(["sc", "stop", self.name], timeout=40)

    def revert(self):
        if not self.exists():
            return
        rc, out = run(["sc", "config", self.name, "start=", self.default])
        if rc != 0:
            raise RuntimeError(f"Служба {self.name}: {out.strip()[:160]}")


class Task:
    """Задача планировщика. Необязательная: на новых сборках часть задач защищена системой."""
    admin = True
    optional = True

    def __init__(self, path):
        self.path = path

    def is_on(self):
        return None

    def apply(self):
        rc, out = run(["schtasks", "/Change", "/TN", self.path, "/Disable"])
        if rc != 0:
            log.info("Задача %s не отключена: %s", self.path, out.strip()[:120])

    def revert(self):
        run(["schtasks", "/Change", "/TN", self.path, "/Enable"])


class Func:
    optional = False

    def __init__(self, check: Callable[[], bool], on: Callable[[], None], off: Callable[[], None], admin=True):
        self._check, self._on, self._off, self.admin = check, on, off, admin

    def is_on(self):
        try:
            return bool(self._check())
        except Exception:
            return None

    def apply(self):
        self._on()

    def revert(self):
        self._off()


# ───────────────────────── твик ─────────────────────────

@dataclass
class Tweak:
    id: str
    group: str
    title: str
    desc: str
    parts: list
    risk: str = "low"          # low | medium | high
    reboot: bool = False

    @property
    def needs_admin(self) -> bool:
        return any(p.admin for p in self.parts)

    def state(self) -> bool:
        vals = [p.is_on() for p in self.parts if not p.optional]
        vals = [v for v in vals if v is not None]
        return bool(vals) and all(vals)

    def _each(self, method: str) -> list[str]:
        errs = []
        for p in self.parts:
            try:
                getattr(p, method)()
            except Exception as e:
                if p.optional:
                    log.info("Необязательный шаг %s: %s", self.id, e)
                else:
                    errs.append(str(e))
        return errs

    def apply(self) -> list[str]:
        return self._each("apply")

    def revert(self) -> list[str]:
        return self._each("revert")


def _cmd(args, timeout=60):
    rc, out = run(args, timeout=timeout)
    if rc != 0:
        raise RuntimeError(out.strip()[:200] or f"код {rc}")
    return out


# ── электропитание
HIGH, BALANCED, ULTIMATE = ("8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c",
                            "381b4222-f694-41f0-9685-ff5bb260df2e",
                            "e9a42b02-d5df-448d-aa00-03f14749eb61")
_GUID = re.compile(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")


def _active_scheme() -> str:
    rc, out = run(["powercfg", "/getactivescheme"])
    m = _GUID.search(out)
    return m.group(0).lower() if m else ""


def _power_high_on() -> bool:
    known = {HIGH, ULTIMATE, *[g.lower() for g in cfg().get("power_extra_guids", [])]}
    return _active_scheme() in known


def _power_high_apply() -> None:
    if run(["powercfg", "/setactive", HIGH])[0] == 0:
        return
    rc, out = run(["powercfg", "-duplicatescheme", ULTIMATE])
    m = _GUID.search(out) if rc == 0 else None
    if not m:
        rc, out = run(["powercfg", "-duplicatescheme", HIGH])
        m = _GUID.search(out) if rc == 0 else None
    if not m:
        raise RuntimeError("Схема «Высокая производительность» недоступна на этом ПК")
    guid = m.group(0).lower()
    extra = cfg().get("power_extra_guids", [])
    cfg().set("power_extra_guids", list({*extra, guid}))
    _cmd(["powercfg", "/setactive", guid])


def _power_high_revert() -> None:
    _cmd(["powercfg", "/setactive", BALANCED])


# ── список твиков
W, P, S, U = "Обновления Windows", "Производительность", "Конфиденциальность", "Интерфейс и удобство"
POL = r"SOFTWARE\Policies\Microsoft\Windows"
CDM = r"Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager"
ADV = r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced"

_CDM_NAMES = ["ContentDeliveryAllowed", "OemPreInstalledAppsEnabled", "PreInstalledAppsEnabled",
              "PreInstalledAppsEverEnabled", "SilentInstalledAppsEnabled", "SystemPaneSuggestionsEnabled",
              "SoftLandingEnabled", "SubscribedContent-310093Enabled", "SubscribedContent-338387Enabled",
              "SubscribedContent-338388Enabled", "SubscribedContent-338389Enabled",
              "SubscribedContent-338393Enabled", "SubscribedContent-353694Enabled",
              "SubscribedContent-353696Enabled"]

_UPDATE_TASKS = [
    r"\Microsoft\Windows\UpdateOrchestrator\Schedule Scan",
    r"\Microsoft\Windows\UpdateOrchestrator\USO_UxBroker",
    r"\Microsoft\Windows\UpdateOrchestrator\Reboot_AC",
    r"\Microsoft\Windows\UpdateOrchestrator\Reboot_Battery",
    r"\Microsoft\Windows\UpdateOrchestrator\UpdateModelTask",
    r"\Microsoft\Windows\WindowsUpdate\Scheduled Start",
]

TWEAKS: list[Tweak] = [
    # ── Обновления
    Tweak("wu_policy", W, "Отключить автоматическое обновление Windows",
          "Политика NoAutoUpdate: Windows перестаёт сама скачивать и ставить обновления. "
          "Проверить вручную по-прежнему можно.",
          [RegValue("HKLM", POL + r"\WindowsUpdate\AU", "NoAutoUpdate", "dword", 1),
           RegValue("HKLM", POL + r"\WindowsUpdate\AU", "AUOptions", "dword", 2)], risk="medium"),
    Tweak("wu_services", W, "Полностью отключить службы и задачи обновления",
          "Останавливает службы wuauserv и UsoSvc и отключает задачи планировщика. Магазин Microsoft и "
          "обновление баз Defender могут перестать работать — включите обратно, когда нужно.",
          [Service("wuauserv", "demand"), Service("UsoSvc", "delayed-auto")]
          + [Task(t) for t in _UPDATE_TASKS], risk="high", reboot=True),
    Tweak("wu_drivers", W, "Не ставить драйверы через Центр обновления",
          "Драйверы видеокарты и чипсета обновляются только вами.",
          [RegValue("HKLM", POL + r"\WindowsUpdate", "ExcludeWUDriversInQualityUpdate", "dword", 1)]),
    Tweak("wu_reboot", W, "Не перезагружаться автоматически после обновлений",
          "Если вы вошли в систему, Windows не станет перезагружать ПК сама.",
          [RegValue("HKLM", POL + r"\WindowsUpdate\AU", "NoAutoRebootWithLoggedOnUsers", "dword", 1)]),
    Tweak("wu_delivery", W, "Отключить оптимизацию доставки",
          "ПК не раздаёт обновления другим компьютерам по сети и интернету.",
          [RegValue("HKLM", POL + r"\DeliveryOptimization", "DODownloadMode", "dword", 0)]),
    Tweak("wu_store", W, "Отключить автообновление приложений Магазина",
          "Приложения из Microsoft Store не обновляются сами.",
          [RegValue("HKLM", r"SOFTWARE\Policies\Microsoft\WindowsStore", "AutoDownload", "dword", 2)]),
    # ── Производительность
    Tweak("hibernate", P, "Отключить гибернацию",
          "Удаляет hiberfil.sys и освобождает несколько ГБ на системном диске. Заодно отключается быстрый запуск.",
          [Func(lambda: reg.read("HKLM", r"SYSTEM\CurrentControlSet\Control\Power", "HibernateEnabled") == 0,
                lambda: _cmd(["powercfg", "/h", "off"]), lambda: _cmd(["powercfg", "/h", "on"]))],
          risk="medium"),
    Tweak("fast_startup", P, "Отключить «быстрый запуск»",
          "Полное выключение вместо гибридного: меньше странных багов после включения, чуть дольше загрузка.",
          [RegValue("HKLM", r"SYSTEM\CurrentControlSet\Control\Session Manager\Power", "HiberbootEnabled",
                    "dword", 0, 1)], reboot=True),
    Tweak("sysmain", P, "Отключить SysMain (Superfetch)",
          "Полезно для HDD и слабых ПК; на SSD эффекта почти нет.",
          [Service("SysMain", "auto")], risk="medium"),
    Tweak("wsearch", P, "Отключить индексацию поиска Windows",
          "Останавливает WSearch: меньше нагрузка на диск, но поиск в Проводнике станет медленнее.",
          [Service("WSearch", "delayed-auto")], risk="medium"),
    Tweak("power_high", P, "Схема питания «Высокая производительность»",
          "Процессор не снижает частоты. Для ноутбуков увеличит расход батареи.",
          [Func(_power_high_on, _power_high_apply, _power_high_revert)]),
    Tweak("transparency", P, "Отключить прозрачность окон",
          "Чуть меньше нагрузка на видеокарту и более чёткий интерфейс.",
          [RegValue("HKCU", r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
                    "EnableTransparency", "dword", 0, 1)]),
    Tweak("animations", P, "Отключить анимации окон и панели задач",
          "Окна сворачиваются мгновенно.",
          [RegValue("HKCU", r"Control Panel\Desktop\WindowMetrics", "MinAnimate", "sz", "0", "1"),
           RegValue("HKCU", ADV, "TaskbarAnimations", "dword", 0, 1)]),
    Tweak("menu_delay", P, "Убрать задержку меню",
          "Меню появляются сразу (MenuShowDelay = 0).",
          [RegValue("HKCU", r"Control Panel\Desktop", "MenuShowDelay", "sz", "0", "400")]),
    Tweak("startup_delay", P, "Убрать задержку запуска программ автозагрузки",
          "Windows не ждёт несколько секунд перед стартом автозагрузки.",
          [RegValue("HKCU", r"Software\Microsoft\Windows\CurrentVersion\Explorer\Serialize",
                    "StartupDelayInMSec", "dword", 0)]),
    Tweak("fast_shutdown", P, "Ускорить завершение работы",
          "Сокращает ожидание зависших программ и служб до 2 секунд.",
          [RegValue("HKCU", r"Control Panel\Desktop", "WaitToKillAppTimeout", "sz", "2000"),
           RegValue("HKCU", r"Control Panel\Desktop", "HungAppTimeout", "sz", "2000"),
           RegValue("HKLM", r"SYSTEM\CurrentControlSet\Control", "WaitToKillServiceTimeout", "sz", "2000")]),
    Tweak("gamedvr", P, "Отключить Xbox Game Bar и фоновую запись игр",
          "Меньше просадок FPS из-за Game DVR.",
          [RegValue("HKCU", r"System\GameConfigStore", "GameDVR_Enabled", "dword", 0, 1),
           RegValue("HKCU", r"Software\Microsoft\Windows\CurrentVersion\GameDVR", "AppCaptureEnabled",
                    "dword", 0, 1)]),
    Tweak("ntfs_atime", P, "Не обновлять время последнего доступа к файлам",
          "Меньше записей на диск (fsutil disablelastaccess).",
          [RegValue("HKLM", r"SYSTEM\CurrentControlSet\Control\FileSystem", "NtfsDisableLastAccessUpdate",
                    "dword", 0x80000001, 0x80000002)], reboot=True),
    Tweak("longpaths", P, "Включить длинные пути (больше 260 символов)",
          "Удобно для разработки: глубокие папки node_modules, Gradle и т. п.",
          [RegValue("HKLM", r"SYSTEM\CurrentControlSet\Control\FileSystem", "LongPathsEnabled", "dword", 1, 0)]),
    # ── Конфиденциальность
    Tweak("telemetry", S, "Отключить телеметрию Windows",
          "Политика AllowTelemetry и службы DiagTrack / dmwappushservice.",
          [RegValue("HKLM", POL + r"\DataCollection", "AllowTelemetry", "dword", 0),
           Service("DiagTrack", "auto"), Service("dmwappushservice", "demand")], risk="medium"),
    Tweak("adid", S, "Отключить рекламный идентификатор",
          "Приложения не получают персональный рекламный ID.",
          [RegValue("HKCU", r"Software\Microsoft\Windows\CurrentVersion\AdvertisingInfo", "Enabled",
                    "dword", 0, 1)]),
    Tweak("suggestions", S, "Убрать рекламу и «рекомендации» в Пуске и Параметрах",
          "Отключает предустановку промо-приложений, подсказки и советы Windows.",
          [RegValue("HKCU", CDM, n, "dword", 0, 1) for n in _CDM_NAMES]),
    Tweak("websearch", S, "Отключить поиск Bing в меню Пуск",
          "Поиск в Пуске ищет только на ПК.",
          [RegValue("HKCU", r"Software\Microsoft\Windows\CurrentVersion\Search", "BingSearchEnabled", "dword", 0, 1),
           RegValue("HKCU", r"Software\Policies\Microsoft\Windows\Explorer", "DisableSearchBoxSuggestions",
                    "dword", 1)]),
    Tweak("activity", S, "Отключить журнал действий (Timeline)",
          "Windows не собирает и не отправляет историю ваших действий.",
          [RegValue("HKLM", POL + r"\System", n, "dword", 0)
           for n in ("EnableActivityFeed", "PublishUserActivities", "UploadUserActivities")]),
    Tweak("wer", S, "Отключить отправку отчётов об ошибках",
          "Windows Error Reporting не отправляет данные в Microsoft.",
          [RegValue("HKLM", r"SOFTWARE\Microsoft\Windows\Windows Error Reporting", "Disabled", "dword", 1)]),
    Tweak("ceip", S, "Отключить программу улучшения качества (CEIP)", "",
          [RegValue("HKLM", r"SOFTWARE\Policies\Microsoft\SQMClient\Windows", "CEIPEnable", "dword", 0)]),
    Tweak("copilot", S, "Отключить Windows Copilot",
          "Скрывает кнопку и отключает Copilot для текущего пользователя.",
          [RegValue("HKCU", r"Software\Policies\Microsoft\Windows\WindowsCopilot", "TurnOffWindowsCopilot",
                    "dword", 1)]),
    Tweak("widgets", S, "Отключить «Новости и интересы» / Виджеты",
          "Убирает фоновую загрузку новостей и погоды.",
          [RegValue("HKLM", r"SOFTWARE\Policies\Microsoft\Dsh", "AllowNewsAndInterests", "dword", 0)]),
    Tweak("onedrive", S, "Отключить OneDrive политикой",
          "Синхронизация OneDrive не запускается. Ваши файлы не удаляются.",
          [RegValue("HKLM", POL + r"\OneDrive", "DisableFileSyncNGSC", "dword", 1)], risk="medium"),
    # ── Интерфейс
    Tweak("file_ext", U, "Показывать расширения файлов",
          "Видно .exe, .png, .docx и т. д. — безопаснее.",
          [RegValue("HKCU", ADV, "HideFileExt", "dword", 0, 1)]),
    Tweak("hidden", U, "Показывать скрытые файлы и папки", "",
          [RegValue("HKCU", ADV, "Hidden", "dword", 1, 2)]),
    Tweak("this_pc", U, "Открывать Проводник на «Этот компьютер»",
          "Вместо «Быстрого доступа».",
          [RegValue("HKCU", ADV, "LaunchTo", "dword", 1, 2)]),
    Tweak("clock_seconds", U, "Секунды в часах на панели задач", "",
          [RegValue("HKCU", ADV, "ShowSecondsInSystemClock", "dword", 1, 0)]),
    Tweak("classic_menu", U, "Классическое контекстное меню (Windows 11)",
          "Полное меню сразу, без «Показать дополнительные параметры». Перезапустите Проводник "
          "(раздел «Инструменты»).",
          [RegKey("HKCU", r"Software\Classes\CLSID\{86ca1aa0-34aa-4e8b-a509-50c905bae2a2}\InprocServer32")]),
    Tweak("sticky", U, "Отключить залипание клавиш (5×Shift)",
          "Окно «Залипание клавиш» больше не выскакивает в играх.",
          [RegValue("HKCU", r"Control Panel\Accessibility\StickyKeys", "Flags", "sz", "506", "510"),
           RegValue("HKCU", r"Control Panel\Accessibility\Keyboard Response", "Flags", "sz", "122", "126"),
           RegValue("HKCU", r"Control Panel\Accessibility\ToggleKeys", "Flags", "sz", "58", "62")]),
]

BY_ID = {t.id: t for t in TWEAKS}
GROUPS = [W, P, S, U]
