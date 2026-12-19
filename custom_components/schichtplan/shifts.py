"""Reine Schicht-Logik ohne Home-Assistant-Abhängigkeiten (leicht testbar)."""

from __future__ import annotations

import re
from copy import deepcopy
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, tzinfo
from uuid import uuid4

OFF = "frei"
NONE = "none"
CLEAR = "clear"
RESERVED = {OFF, NONE, CLEAR}
MAX_SHIFTS = 12
MAX_NAME = 30

PALETTE = [
    "#f59e0b", "#14b8a6", "#8b5cf6", "#ec4899", "#3b82f6", "#22c55e",
    "#ef4444", "#06b6d4", "#a855f7", "#eab308", "#f97316", "#64748b",
]

DEFAULT_SHIFTS: list[dict[str, str]] = [
    {"id": "frueh", "name": "Früh", "start": "05:30", "end": "13:30", "color": PALETTE[0]},
    {"id": "mittel", "name": "Mittel", "start": "09:00", "end": "17:00", "color": PALETTE[1]},
    {"id": "spaet", "name": "Spät", "start": "13:30", "end": "21:30", "color": PALETTE[2]},
    {"id": "we1", "name": "WE Früh", "start": "06:00", "end": "14:00", "color": PALETTE[3]},
    {"id": "we2", "name": "WE Spät", "start": "14:00", "end": "22:00", "color": PALETTE[4]},
]

_HEX = re.compile(r"#[0-9a-fA-F]{6}")
_ID = re.compile(r"[a-z0-9_]{1,20}")


@dataclass(frozen=True)
class ShiftInfo:
    """Konfigurierte Schicht."""

    id: str
    name: str
    start: time
    end: time
    color: str

    def as_dict(self) -> dict[str, str]:
        return {
            "id": self.id,
            "name": self.name,
            "start": self.start.strftime("%H:%M"),
            "end": self.end.strftime("%H:%M"),
            "color": self.color,
        }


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


def default_shifts() -> list[dict[str, str]]:
    return deepcopy(DEFAULT_SHIFTS)


def migrate_options(options: dict) -> dict:
    """Alte Optionen (frueh_name, frueh_start, ...) in die Schichtliste überführen."""
    if isinstance(options.get("shifts"), list):
        return dict(options)
    shifts = []
    for default in DEFAULT_SHIFTS:
        key = default["id"]
        item = dict(default)
        item["name"] = options.get(f"{key}_name", default["name"])
        for field in ("start", "end"):
            try:
                item[field] = parse_time(options.get(f"{key}_{field}", default[field])).strftime("%H:%M")
            except ValueError:
                pass
        shifts.append(item)
    return {"shifts": shifts}


def get_shifts(options: dict) -> list[ShiftInfo]:
    """Alle Schichten eines Plans in Anzeigereihenfolge."""
    result: list[ShiftInfo] = []
    for item in migrate_options(options)["shifts"]:
        try:
            result.append(
                ShiftInfo(
                    item["id"],
                    item["name"],
                    parse_time(item["start"]),
                    parse_time(item["end"]),
                    item.get("color") or PALETTE[len(result) % len(PALETTE)],
                )
            )
        except (KeyError, ValueError, TypeError):
            continue
    return result


def shift_map(options: dict) -> dict[str, ShiftInfo]:
    return {s.id: s for s in get_shifts(options)}


def find_shift(options: dict, ref: str) -> ShiftInfo | None:
    """Schicht per ID oder Name (ohne Groß-/Kleinschreibung) finden."""
    shifts = get_shifts(options)
    for s in shifts:
        if s.id == ref:
            return s
    folded = ref.casefold()
    for s in shifts:
        if s.name.casefold() == folded:
            return s
    return None


def normalize_shifts(raw: list[dict]) -> list[dict[str, str]]:
    """Eingaben prüfen und normalisieren. Wirft ValueError mit lesbarer Meldung."""
    if len(raw) > MAX_SHIFTS:
        raise ValueError(f"Maximal {MAX_SHIFTS} Schichten")
    out: list[dict[str, str]] = []
    names: set[str] = set()
    ids: set[str] = set()
    for i, item in enumerate(raw):
        name = str(item.get("name", "")).strip()
        if not name:
            raise ValueError("Der Name darf nicht leer sein")
        if len(name) > MAX_NAME:
            raise ValueError(f"Der Name ist zu lang (max. {MAX_NAME} Zeichen)")
        if name.casefold() in RESERVED:
            raise ValueError(f"'{name}' ist ein reservierter Name")
        if name.casefold() in names:
            raise ValueError(f"Der Name '{name}' kommt doppelt vor")
        try:
            start = parse_time(item["start"])
            end = parse_time(item["end"])
        except (KeyError, ValueError, TypeError) as err:
            raise ValueError(f"Ungültige Uhrzeit bei '{name}'") from err
        if start == end:
            raise ValueError(f"Beginn und Ende von '{name}' sind gleich")
        color = item.get("color") or PALETTE[i % len(PALETTE)]
        if not _HEX.fullmatch(color):
            raise ValueError(f"Ungültige Farbe bei '{name}'")
        sid = item.get("id") or "s" + uuid4().hex[:6]
        if not _ID.fullmatch(sid) or sid in RESERVED or sid in ids:
            raise ValueError(f"Ungültige oder doppelte ID bei '{name}'")
        names.add(name.casefold())
        ids.add(sid)
        out.append(
            {
                "id": sid,
                "name": name,
                "start": start.strftime("%H:%M"),
                "end": end.strftime("%H:%M"),
                "color": color.lower(),
            }
        )
    return out


def window(day: date, info: ShiftInfo, tz: tzinfo) -> tuple[datetime, datetime]:
    """Start/Ende einer Schicht. Ende <= Start bedeutet: endet am Folgetag."""
    start = datetime.combine(day, info.start, tzinfo=tz)
    end = datetime.combine(day, info.end, tzinfo=tz)
    if end <= start:
        end += timedelta(days=1)
    return start, end


def event_for_day(days: dict[str, str], options: dict, day: date, tz: tzinfo) -> ShiftEvent | None:
    """Schicht-Event für einen Tag (None bei frei, nicht geplant oder gelöschter Schicht)."""
    info = shift_map(options).get(days.get(day.isoformat(), ""))
    if info is None:
        return None
    start, end = window(day, info, tz)
    return ShiftEvent(info.id, info.name, day, start, end)


def events_between(
    days: dict[str, str], options: dict, start: datetime, end: datetime, tz: tzinfo
) -> list[ShiftEvent]:
    """Alle Schichten, die den Zeitraum [start, end) berühren (inkl. Nachtschicht von gestern)."""
    shifts = shift_map(options)
    first = start.astimezone(tz).date() - timedelta(days=1)
    last = end.astimezone(tz).date()
    result: list[ShiftEvent] = []
    day = first
    while day <= last:
        info = shifts.get(days.get(day.isoformat(), ""))
        if info is not None:
            s, e = window(day, info, tz)
            if e > start and s < end:
                result.append(ShiftEvent(info.id, info.name, day, s, e))
        day += timedelta(days=1)
    return sorted(result, key=lambda ev: ev.start)


def month_days(days: dict[str, str], year: int, month: int) -> dict[str, str]:
    """Nur die Einträge eines Monats."""
    prefix = f"{year:04d}-{month:02d}-"
    return {k: v for k, v in days.items() if k.startswith(prefix)}
