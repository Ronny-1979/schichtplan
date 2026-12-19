"""Reine Schicht-Logik ohne Home-Assistant-Abhängigkeiten (leicht testbar)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, tzinfo

SHIFT_KEYS: tuple[str, ...] = ("frueh", "mittel", "spaet", "we1", "we2")
OFF = "frei"
VALID_SHIFTS: tuple[str, ...] = (*SHIFT_KEYS, OFF)

DEFAULTS: dict[str, str] = {
    "frueh_name": "Früh",
    "frueh_start": "05:30:00",
    "frueh_end": "13:30:00",
    "mittel_name": "Mittel",
    "mittel_start": "09:00:00",
    "mittel_end": "17:00:00",
    "spaet_name": "Spät",
    "spaet_start": "13:30:00",
    "spaet_end": "21:30:00",
    "we1_name": "WE Früh",
    "we1_start": "06:00:00",
    "we1_end": "14:00:00",
    "we2_name": "WE Spät",
    "we2_start": "14:00:00",
    "we2_end": "22:00:00",
}


@dataclass(frozen=True)
class ShiftInfo:
    """Konfigurierte Schicht (Name und Zeiten)."""

    key: str
    name: str
    start: time
    end: time


@dataclass(frozen=True)
class ShiftEvent:
    """Eine konkrete Schicht an einem Datum."""

    key: str
    name: str
    day: date
    start: datetime
    end: datetime


def parse_time(value: str | time) -> time:
    """'HH:MM' oder 'HH:MM:SS' in time wandeln."""
    if isinstance(value, time):
        return value
    return time.fromisoformat(value)


def shift_info(options: dict, key: str) -> ShiftInfo:
    """Konfiguration einer Schicht aus den Optionen lesen (mit Defaults)."""
    get = lambda field: options.get(f"{key}_{field}", DEFAULTS[f"{key}_{field}"])  # noqa: E731
    return ShiftInfo(key, get("name"), parse_time(get("start")), parse_time(get("end")))


def all_shifts(options: dict) -> dict[str, ShiftInfo]:
    """Alle drei Schichten."""
    return {key: shift_info(options, key) for key in SHIFT_KEYS}


def window(day: date, info: ShiftInfo, tz: tzinfo) -> tuple[datetime, datetime]:
    """Start/Ende einer Schicht. Ende <= Start bedeutet: endet am Folgetag."""
    start = datetime.combine(day, info.start, tzinfo=tz)
    end = datetime.combine(day, info.end, tzinfo=tz)
    if end <= start:
        end += timedelta(days=1)
    return start, end


def event_for_day(days: dict[str, str], options: dict, day: date, tz: tzinfo) -> ShiftEvent | None:
    """Schicht-Event für einen Tag (None bei frei/nicht geplant)."""
    key = days.get(day.isoformat())
    if key not in SHIFT_KEYS:
        return None
    info = shift_info(options, key)
    start, end = window(day, info, tz)
    return ShiftEvent(key, info.name, day, start, end)


def events_between(
    days: dict[str, str], options: dict, start: datetime, end: datetime, tz: tzinfo
) -> list[ShiftEvent]:
    """Alle Schichten, die den Zeitraum [start, end) berühren (inkl. Nachtschicht von gestern)."""
    first = start.astimezone(tz).date() - timedelta(days=1)
    last = end.astimezone(tz).date()
    result: list[ShiftEvent] = []
    day = first
    while day <= last:
        event = event_for_day(days, options, day, tz)
        if event and event.end > start and event.start < end:
            result.append(event)
        day += timedelta(days=1)
    return sorted(result, key=lambda e: e.start)


def month_days(days: dict[str, str], year: int, month: int) -> dict[str, str]:
    """Nur die Einträge eines Monats."""
    prefix = f"{year:04d}-{month:02d}-"
    return {k: v for k, v in days.items() if k.startswith(prefix)}
