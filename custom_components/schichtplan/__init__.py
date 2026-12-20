"""Schichtplan – Schichtkalender mit frei definierbaren Schichten für Home Assistant."""

from __future__ import annotations

import json
import logging
from datetime import date, timedelta
from pathlib import Path

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .const import CARD_FILE, DOMAIN, SERVICE_SET_SHIFT, STATIC_URL
from .shifts import (
    CLEAR,
    CUSTOM,
    OFF,
    URLAUB,
    check_unique_names,
    custom_value,
    find_place,
    find_shift,
    get_places,
    get_shifts,
    migrate_options,
    month_days,
    normalize_places,
    normalize_shifts,
    place_value,
)
from .store import ShiftPlan

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [Platform.CALENDAR, Platform.SENSOR]

type ShiftConfigEntry = ConfigEntry[ShiftPlan]

MAX_RANGE_DAYS = 366

SET_SHIFT_SCHEMA = vol.Schema(
    {
        vol.Required("date"): cv.date,
        vol.Optional("end_date"): cv.date,
        vol.Required("shift"): cv.string,
        vol.Optional("start"): cv.time,
        vol.Optional("end"): cv.time,
        vol.Optional("title"): cv.string,
        vol.Optional("remove", default=False): cv.boolean,
        vol.Optional("entry_id"): cv.string,
    }
)

PLACE_ITEM = vol.Schema(
    {
        vol.Optional("id"): str,
        vol.Required("name"): str,
        vol.Optional("end"): str,
        vol.Optional("color"): str,
    }
)

SHIFT_ITEM = vol.Schema(
    {
        vol.Optional("id"): str,
        vol.Required("name"): str,
        vol.Required("start"): str,
        vol.Required("end"): str,
        vol.Optional("color"): str,
    }
)


def _version() -> str:
    manifest = Path(__file__).parent / "manifest.json"
    return json.loads(manifest.read_text(encoding="utf-8")).get("version", "0")


def _resolve_entry(hass: HomeAssistant, entry_id: str | None) -> ShiftConfigEntry:
    """Passenden geladenen Eintrag finden (bei genau einem Plan ist entry_id optional)."""
    entries = [
        e
        for e in hass.config_entries.async_entries(DOMAIN)
        if e.state is ConfigEntryState.LOADED
    ]
    if entry_id:
        for entry in entries:
            if entry.entry_id == entry_id or entry.title == entry_id:
                return entry
        raise ServiceValidationError(f"Schichtplan '{entry_id}' nicht gefunden")
    if not entries:
        raise ServiceValidationError("Kein Schichtplan eingerichtet")
    if len(entries) > 1:
        raise ServiceValidationError(
            "Mehrere Schichtpläne vorhanden – bitte in den Karteneinstellungen einen Plan auswählen (entry_id)"
        )
    return entries[0]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Karte, Websocket-API und Services einmalig registrieren."""
    card = Path(__file__).parent / "frontend" / CARD_FILE
    await hass.http.async_register_static_paths(
        [StaticPathConfig(f"{STATIC_URL}/{CARD_FILE}", str(card), False)]
    )
    version = await hass.async_add_executor_job(_version)
    add_extra_js_url(hass, f"{STATIC_URL}/{CARD_FILE}?v={version}")

    websocket_api.async_register_command(hass, ws_list_entries)
    websocket_api.async_register_command(hass, ws_get_month)
    websocket_api.async_register_command(hass, ws_get_shifts)
    websocket_api.async_register_command(hass, ws_set_shifts)

    async def handle_set_shift(call: ServiceCall) -> None:
        entry = _resolve_entry(hass, call.data.get("entry_id"))
        plan: ShiftPlan = entry.runtime_data
        start: date = call.data["date"]
        end: date = call.data.get("end_date", start)
        if end < start:
            raise ServiceValidationError("end_date liegt vor date")
        if (end - start).days >= MAX_RANGE_DAYS:
            raise ServiceValidationError(f"Maximal {MAX_RANGE_DAYS} Tage pro Aufruf")
        ref = call.data["shift"].strip()
        remove = call.data.get("remove", False)
        if ref.casefold() == CLEAR:
            value = None
        elif ref.casefold() == OFF:
            value = OFF
        elif ref.casefold() == URLAUB:
            value = URLAUB
        elif ref.casefold() == CUSTOM:
            missing = [k for k in ("title", "start", "end") if k not in call.data]
            if missing:
                raise ServiceValidationError(
                    f"Für einen eigenen Eintrag fehlt: {', '.join(missing)}"
                )
            try:
                value = custom_value(call.data["title"], call.data["start"], call.data["end"])
            except ValueError as err:
                raise ServiceValidationError(str(err)) from err
        else:
            info = find_shift(entry.options, ref)
            place = None if info else find_place(entry.options, ref)
            if info is not None:
                value = info.id
            elif place is not None:
                if remove:
                    value = place.id
                elif "start" not in call.data:
                    raise ServiceValidationError(f"Für den Ort '{place.name}' ist 'start' nötig")
                else:
                    value = place_value(place.id, call.data["start"])
            else:
                names = ", ".join(
                    [s.name for s in get_shifts(entry.options)]
                    + [p.name for p in get_places(entry.options)]
                )
                raise ServiceValidationError(
                    f"'{ref}' gibt es nicht. Verfügbar: {names}, {OFF}, {URLAUB}, {CLEAR}"
                )
        day = start
        while day <= end:
            plan.set_day(day, value, remove=remove and value is not None)
            day += timedelta(days=1)
        plan.commit()

    hass.services.async_register(DOMAIN, SERVICE_SET_SHIFT, handle_set_shift, SET_SHIFT_SCHEMA)
    return True


def _entry_or_error(hass: HomeAssistant, connection, msg: dict):
    try:
        return _resolve_entry(hass, msg.get("entry_id"))
    except ServiceValidationError as err:
        connection.send_error(msg["id"], "not_found", str(err))
        return None


@websocket_api.websocket_command({vol.Required("type"): "schichtplan/list_entries"})
@callback
def ws_list_entries(hass: HomeAssistant, connection, msg: dict) -> None:
    """Alle eingerichteten Schichtpläne (für den visuellen Karten-Editor)."""
    entries = [
        {"entry_id": e.entry_id, "title": e.title}
        for e in hass.config_entries.async_entries(DOMAIN)
        if e.state is ConfigEntryState.LOADED
    ]
    connection.send_result(msg["id"], {"entries": entries})


@websocket_api.websocket_command(
    {
        vol.Required("type"): "schichtplan/get_month",
        vol.Required("year"): vol.All(int, vol.Range(min=1970, max=2200)),
        vol.Required("month"): vol.All(int, vol.Range(min=1, max=12)),
        vol.Optional("entry_id"): str,
    }
)
@callback
def ws_get_month(hass: HomeAssistant, connection, msg: dict) -> None:
    """Monatsdaten und Schichtliste für die Lovelace-Karte."""
    entry = _entry_or_error(hass, connection, msg)
    if entry is None:
        return
    plan: ShiftPlan = entry.runtime_data
    connection.send_result(
        msg["id"],
        {
            "entry_id": entry.entry_id,
            "title": entry.title,
            "days": month_days(plan.days, msg["year"], msg["month"]),
            "shifts": [s.as_dict() for s in get_shifts(entry.options)],
            "places": [p.as_dict() for p in get_places(entry.options)],
            "rev": entry.options.get("rev", 0),
        },
    )


@websocket_api.websocket_command(
    {vol.Required("type"): "schichtplan/get_shifts", vol.Optional("entry_id"): str}
)
@callback
def ws_get_shifts(hass: HomeAssistant, connection, msg: dict) -> None:
    """Schichten eines Plans (für den Karten-Editor)."""
    entry = _entry_or_error(hass, connection, msg)
    if entry is None:
        return
    connection.send_result(
        msg["id"],
        {
            "entry_id": entry.entry_id,
            "title": entry.title,
            "shifts": [s.as_dict() for s in get_shifts(entry.options)],
            "places": [p.as_dict() for p in get_places(entry.options)],
            "rev": entry.options.get("rev", 0),
        },
    )


@websocket_api.websocket_command(
    {
        vol.Required("type"): "schichtplan/set_shifts",
        vol.Optional("rev"): vol.Coerce(float),
        vol.Optional("entry_id"): str,
        vol.Required("shifts"): [SHIFT_ITEM],
        vol.Optional("places"): [PLACE_ITEM],
    }
)
@websocket_api.require_admin
@callback
def ws_set_shifts(hass: HomeAssistant, connection, msg: dict) -> None:
    """Schichten eines Plans speichern (nur Administratoren)."""
    entry = _entry_or_error(hass, connection, msg)
    if entry is None:
        return
    rev = msg.get("rev")
    if rev is not None and rev <= entry.options.get("rev", 0):
        # veralteter Entwurf (schon übernommen oder von einem neueren überholt): nichts ändern
        connection.send_result(
            msg["id"],
            {
                "entry_id": entry.entry_id,
                "applied": False,
                "shifts": [s.as_dict() for s in get_shifts(entry.options)],
                "places": [p.as_dict() for p in get_places(entry.options)],
            },
        )
        return
    try:
        shifts = normalize_shifts(msg["shifts"])
        if "places" in msg:
            places = normalize_places(msg["places"])
        else:
            places = [p.as_dict() for p in get_places(entry.options)]
        check_unique_names(shifts, places)
    except ValueError as err:
        connection.send_error(msg["id"], "invalid_format", str(err))
        return
    plan: ShiftPlan = entry.runtime_data
    old_ids = {s.id for s in get_shifts(entry.options)} | {p.id for p in get_places(entry.options)}
    removed = old_ids - {s["id"] for s in shifts} - {p["id"] for p in places}
    if removed:
        plan.purge(removed)
    hass.config_entries.async_update_entry(
        entry,
        options={
            **entry.options,
            "shifts": shifts,
            "places": places,
            **({"rev": rev} if rev is not None else {}),
        },
    )
    connection.send_result(
        msg["id"],
        {"entry_id": entry.entry_id, "applied": True, "shifts": shifts, "places": places},
    )


async def async_setup_entry(hass: HomeAssistant, entry: ShiftConfigEntry) -> bool:
    if not isinstance(entry.options.get("shifts"), list):
        hass.config_entries.async_update_entry(entry, options=migrate_options(entry.options))
    plan = ShiftPlan(hass, entry.entry_id)
    await plan.async_load()
    entry.runtime_data = plan
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    return True


async def _async_options_updated(hass: HomeAssistant, entry: ShiftConfigEntry) -> None:
    """Optionen geändert: kein Neuladen nötig, Entitäten und Karten nur benachrichtigen."""
    entry.runtime_data.commit()


async def async_unload_entry(hass: HomeAssistant, entry: ShiftConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: ShiftConfigEntry) -> None:
    """Gespeicherten Plan löschen, wenn der Eintrag entfernt wird."""
    await ShiftPlan(hass, entry.entry_id).async_remove()
