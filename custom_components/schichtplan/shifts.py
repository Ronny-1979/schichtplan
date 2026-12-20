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
CUSTOM = "custom"
URLAUB = "urlaub"
RESERVED = {OFF, NONE, CLEAR, CUSTOM, URLAUB}
MAX_SHIFTS = 12
MAX_NAME = 30
MAX_PLACES = 12
DEFAULT_PLACE_END = "23:00"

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
class PlaceInfo:
    """Ort (z. B. Zweitjob): ohne feste Zeiten, beim Eintragen wird nur der Beginn angegeben."""

    id: str
    name: str
    end: time
    color: str

    def as_dict(self) -> dict[str, str]:
        return {
            "id": self.id,
            "name": self.name,
            "end": self.end.strftime("%H:%M"),
            "color": self.color,
        }


@dataclass(frozen=True)
class ShiftEvent:
    """Eine konkrete Schicht oder ein Orts-Einsatz an einem Datum."""

    key: str
    name: str
    day: date
    start: datetime
    end: datetime
    color: str = ""
    location: str | None = None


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


def get_places(options: dict) -> list[PlaceInfo]:
    """Alle Orte eines Plans in Anzeigereihenfolge."""
    result: list[PlaceInfo] = []
    for item in options.get("places") or []:
        try:
            result.append(
                PlaceInfo(
                    item["id"],
                    item["name"],
                    parse_time(item.get("end") or DEFAULT_PLACE_END),
                    item.get("color") or PALETTE[(len(result) + 5) % len(PALETTE)],
                )
            )
        except (KeyError, ValueError, TypeError):
            continue
    return result


def place_map(options: dict) -> dict[str, PlaceInfo]:
    return {p.id: p for p in get_places(options)}


def find_place(options: dict, ref: str) -> PlaceInfo | None:
    """Ort per ID oder Name (ohne Groß-/Kleinschreibung) finden."""
    places = get_places(options)
    for p in places:
        if p.id == ref:
            return p
    folded = ref.casefold()
    for p in places:
        if p.name.casefold() == folded:
            return p
    return None


def place_value(place_id: str, start: str | time) -> str:
    """Tageswert für einen Ort: '<id>@HH:MM'."""
    return f"{place_id}@{parse_time(start).strftime('%H:%M')}"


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


def normalize_places(raw: list[dict]) -> list[dict[str, str]]:
    """Orte prüfen und normalisieren. Wirft ValueError mit lesbarer Meldung."""
    if len(raw) > MAX_PLACES:
        raise ValueError(f"Maximal {MAX_PLACES} Orte")
    out: list[dict[str, str]] = []
    names: set[str] = set()
    ids: set[str] = set()
    for i, item in enumerate(raw):
        name = str(item.get("name", "")).strip()
        if not name:
            raise ValueError("Der Name des Ortes darf nicht leer sein")
        if len(name) > MAX_NAME:
            raise ValueError(f"Der Name ist zu lang (max. {MAX_NAME} Zeichen)")
        if name.casefold() in RESERVED:
            raise ValueError(f"'{name}' ist ein reservierter Name")
        if name.casefold() in names:
            raise ValueError(f"Der Name '{name}' kommt doppelt vor")
        try:
            end = parse_time(item.get("end") or DEFAULT_PLACE_END)
        except (ValueError, TypeError) as err:
            raise ValueError(f"Ungültige Endzeit bei '{name}'") from err
        color = item.get("color") or PALETTE[(i + 5) % len(PALETTE)]
        if not _HEX.fullmatch(color):
            raise ValueError(f"Ungültige Farbe bei '{name}'")
        pid = item.get("id") or "p" + uuid4().hex[:6]
        if not _ID.fullmatch(pid) or pid in RESERVED or pid in ids:
            raise ValueError(f"Ungültige oder doppelte ID bei '{name}'")
        names.add(name.casefold())
        ids.add(pid)
        out.append({"id": pid, "name": name, "end": end.strftime("%H:%M"), "color": color.lower()})
    return out


def check_unique_names(shifts: list[dict], places: list[dict]) -> None:
    """Schichten und Orte teilen sich Namen (Sensor, Service): keine Doppelungen."""
    names = {s["name"].casefold() for s in shifts}
    for place in places:
        if place["name"].casefold() in names:
            raise ValueError(f"Der Name '{place['name']}' ist bei Schichten und Orten doppelt")
    ids = {s["id"] for s in shifts}
    for place in places:
        if place["id"] in ids:
            raise ValueError(f"Doppelte ID '{place['id']}'")


def window(day: date, info: ShiftInfo, tz: tzinfo) -> tuple[datetime, datetime]:
    """Start/Ende einer Schicht. Ende <= Start bedeutet: endet am Folgetag."""
    start = datetime.combine(day, info.start, tzinfo=tz)
    end = datetime.combine(day, info.end, tzinfo=tz)
    if end <= start:
        end += timedelta(days=1)
    return start, end


def _event(
    shifts: dict[str, ShiftInfo], places: dict[str, PlaceInfo], value: str, day: date, tz: tzinfo
) -> ShiftEvent | None:
    """Eintrag eines Tages in ein Event wandeln (None bei frei, unbekannt oder gelöscht)."""
    if is_custom(value):
        parsed = parse_custom(value)
        if parsed is None:
            return None
        title, start_t, end_t = parsed
        start = datetime.combine(day, start_t, tzinfo=tz)
        end = datetime.combine(day, end_t, tzinfo=tz)
        if end <= start:
            end += timedelta(days=1)
        return ShiftEvent(value, title, day, start, end, CUSTOM_COLOR)
    ref, _, at = value.partition("@")
    if at:
        place = places.get(ref)
        if place is None:
            return None
        try:
            start_t = parse_time(at)
        except ValueError:
            return None
        start = datetime.combine(day, start_t, tzinfo=tz)
        end = datetime.combine(day, place.end, tzinfo=tz)
        if end <= start:
            end = start + timedelta(hours=1)
        return ShiftEvent(place.id, place.name, day, start, end, place.color, place.name)
    info = shifts.get(value)
    if info is None:
        return None
    start, end = window(day, info, tz)
    return ShiftEvent(info.id, info.name, day, start, end, info.color)


def as_list(value) -> list[str]:
    """Tageswert (alt: Text, neu: Liste) in eine Liste von Einträgen wandeln."""
    if isinstance(value, str):
        return [value] if value else []
    if isinstance(value, (list, tuple)):
        return [v for v in value if isinstance(v, str) and v]
    return []


CUSTOM_COLOR = "#64748b"
MAX_TITLE = 30


def is_custom(value: str) -> bool:
    """Manueller Eintrag für einen einzelnen Tag: '~HH:MM-HH:MM~Titel'."""
    return value.startswith("~")


def custom_value(title: str, start: str | time, end: str | time) -> str:
    """Tageseintrag für einen manuellen Eintrag bauen (Titel wird bereinigt)."""
    clean = " ".join(str(title).split())[:MAX_TITLE]
    if not clean:
        raise ValueError("Titel fehlt")
    s, e = parse_time(start), parse_time(end)
    return f"~{s:%H:%M}-{e:%H:%M}~{clean}"


def parse_custom(value: str) -> tuple[str, time, time] | None:
    """(Titel, Beginn, Ende) aus einem manuellen Eintrag, None bei ungültigem Wert."""
    try:
        times, title = value[1:].split("~", 1)
        start, end = times.split("-", 1)
        if not title.strip():
            return None
        return title, parse_time(start), parse_time(end)
    except ValueError:
        return None


def _is_extra(value: str) -> bool:
    """Ort oder manueller Eintrag (kommt zusätzlich zur Schicht)."""
    return is_custom(value) or "@" in value


def _start_key(value: str) -> str:
    if is_custom(value):
        return value[1:6]
    return value.partition("@")[2]


def entry_id(value: str) -> str:
    """ID einer Schicht bzw. eines Ortes aus einem Tageseintrag (bei manuellen: der ganze Wert)."""
    return value if is_custom(value) else value.partition("@")[0]


def _order(values: list[str]) -> list[str]:
    main = [v for v in values if not _is_extra(v)]
    extra = sorted((v for v in values if _is_extra(v)), key=_start_key)
    return main + extra


def merge_entry(current: list[str], new: str) -> list[str]:
    """Eintrag zu einem Tag hinzufügen.

    Schicht/frei ersetzt die bisherige Schicht (Orte und manuelle Einträge bleiben, außer bei frei).
    Ein Ort ersetzt denselben Ort, ein manueller Eintrag steht zusätzlich. Beide lösen 'frei' ab.
    """
    if new in (OFF, URLAUB):
        return [new]
    if _is_extra(new):
        kept = [v for v in current if v not in (OFF, URLAUB) and entry_id(v) != entry_id(new)]
        return _order(kept + [new])
    kept = [v for v in current if _is_extra(v)]
    return _order([new] + kept)


def remove_entry(current: list[str], ref: str) -> list[str]:
    """Eintrag mit dieser ID (Schicht, Ort oder 'frei') entfernen."""
    return [v for v in current if entry_id(v) != ref]


def events_for_day(days: dict, options: dict, day: date, tz: tzinfo) -> list[ShiftEvent]:
    """Alle Einträge eines Tages als Events (leer bei frei oder nicht geplant)."""
    shifts = shift_map(options)
    places = place_map(options)
    result = [
        ev
        for v in as_list(days.get(day.isoformat()))
        if (ev := _event(shifts, places, v, day, tz)) is not None
    ]
    return sorted(result, key=lambda ev: ev.start)


def event_for_day(days: dict, options: dict, day: date, tz: tzinfo) -> ShiftEvent | None:
    """Erstes Event eines Tages (None bei frei, nicht geplant oder gelöscht)."""
    events = events_for_day(days, options, day, tz)
    return events[0] if events else None


def events_between(
    days: dict, options: dict, start: datetime, end: datetime, tz: tzinfo
) -> list[ShiftEvent]:
    """Alle Einträge, die den Zeitraum [start, end) berühren (inkl. Nachtschicht von gestern)."""
    first = start.astimezone(tz).date() - timedelta(days=1)
    last = end.astimezone(tz).date()
    result: list[ShiftEvent] = []
    day = first
    while day <= last:
        for ev in events_for_day(days, options, day, tz):
            if ev.end > start and ev.start < end:
                result.append(ev)
        day += timedelta(days=1)
    return sorted(result, key=lambda ev: ev.start)


def month_days(days: dict, year: int, month: int) -> dict[str, list[str]]:
    """Nur die Einträge eines Monats (je Tag eine Liste)."""
    prefix = f"{year:04d}-{month:02d}-"
    return {k: as_list(v) for k, v in days.items() if k.startswith(prefix) and as_list(v)}


def current_event(days: dict, options: dict, now: datetime, tz: tzinfo) -> ShiftEvent | None:
    """Eintrag, der zum Zeitpunkt now läuft (inkl. Nachtschicht von gestern), sonst None."""
    now = now.astimezone(tz)
    for offset in (0, -1):
        for ev in events_for_day(days, options, now.date() + timedelta(days=offset), tz):
            if ev.start <= now < ev.end:
                return ev
    return None
