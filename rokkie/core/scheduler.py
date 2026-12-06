"""Автоочистка по расписанию через Планировщик заданий Windows (schtasks + XML)."""
from __future__ import annotations

import os
import tempfile
from xml.sax.saxutils import escape

from .admin import is_admin, self_command
from .utils import run

TASK_NAME = "Rokkie\\AutoClean"
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
          "October", "November", "December"]


def _user() -> str:
    dom, usr = os.environ.get("USERDOMAIN", ""), os.environ.get("USERNAME", "")
    return f"{dom}\\{usr}" if dom else usr


def build_xml(conf: dict, command: str, arguments: str, elevated: bool = True) -> str:
    hh, mm = (conf.get("time") or "03:00").split(":")[:2]
    start = f"2024-01-01T{int(hh):02d}:{int(mm):02d}:00"
    freq = conf.get("frequency", "daily")
    if freq == "weekly":
        days = "".join(f"<{DAYS[d]} />" for d in sorted(set(conf.get("weekdays") or [0])))
        trig = (f"<CalendarTrigger><StartBoundary>{start}</StartBoundary><Enabled>true</Enabled>"
                f"<ScheduleByWeek><DaysOfWeek>{days}</DaysOfWeek><WeeksInterval>1</WeeksInterval>"
                f"</ScheduleByWeek></CalendarTrigger>")
    elif freq == "monthly":
        day = max(1, min(28, int(conf.get("day_of_month", 1))))
        months = "".join(f"<{m} />" for m in MONTHS)
        trig = (f"<CalendarTrigger><StartBoundary>{start}</StartBoundary><Enabled>true</Enabled>"
                f"<ScheduleByMonth><DaysOfMonth><Day>{day}</Day></DaysOfMonth><Months>{months}</Months>"
                f"</ScheduleByMonth></CalendarTrigger>")
    elif freq == "logon":
        trig = (f"<LogonTrigger><Enabled>true</Enabled><UserId>{escape(_user())}</UserId>"
                f"<Delay>PT3M</Delay></LogonTrigger>")
    else:
        trig = (f"<CalendarTrigger><StartBoundary>{start}</StartBoundary><Enabled>true</Enabled>"
                f"<ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay></CalendarTrigger>")
    level = "HighestAvailable" if elevated else "LeastPrivilege"
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Author>Rokkie</Author><Description>Автоочистка Rokkie</Description></RegistrationInfo>
  <Triggers>{trig}</Triggers>
  <Principals><Principal id="Author"><UserId>{escape(_user())}</UserId><LogonType>InteractiveToken</LogonType><RunLevel>{level}</RunLevel></Principal></Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowHardTerminate>true</AllowHardTerminate>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <Enabled>true</Enabled>
    <Hidden>false</Hidden>
    <ExecutionTimeLimit>PT2H</ExecutionTimeLimit>
    <Priority>7</Priority>
  </Settings>
  <Actions Context="Author"><Exec><Command>{escape(command)}</Command><Arguments>{escape(arguments)}</Arguments></Exec></Actions>
</Task>
"""


def create_task(conf: dict) -> tuple[bool, str]:
    exe, args = self_command("--autoclean")
    xml = build_xml(conf, exe, args, elevated=is_admin())
    fd, path = tempfile.mkstemp(suffix=".xml")
    try:
        with os.fdopen(fd, "w", encoding="utf-16") as f:
            f.write(xml)
        rc, out = run(["schtasks", "/Create", "/TN", TASK_NAME, "/XML", path, "/F"], timeout=60)
        return rc == 0, out.strip()
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


def delete_task() -> bool:
    if not task_exists():
        return True
    return run(["schtasks", "/Delete", "/TN", TASK_NAME, "/F"])[0] == 0


def task_exists() -> bool:
    return run(["schtasks", "/Query", "/TN", TASK_NAME])[0] == 0


def run_task_now() -> bool:
    return run(["schtasks", "/Run", "/TN", TASK_NAME])[0] == 0
