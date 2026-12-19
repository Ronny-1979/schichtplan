"""Schichtplan – Schichtkalender mit Früh/Mittel/Spät für Home Assistant."""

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

from .const import CARD_FILE, CLEAR, DOMAIN, SERVICE_SET_SHIFT, STATIC_URL
from .shifts import VALID_SHIFTS, all_shifts, month_days
from .store import ShiftPlan

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [Platform.CALENDAR, Platform.SENSOR]

type ShiftConfigEntry = ConfigEntry[ShiftPlan]

MAX_RANGE_DAYS = 366

SET_SHIFT_SCHEMA = vol.Schema(
    {
        vol.Required("date"): cv.date,
        vol.Optional("end_date"): cv.date,
        vol.Required("shift"): vol.In([*VALID_SHIFTS, CLEAR]),
        vol.Optional("entry_id"): cv.string,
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
    add_extra_js_url(hass, f"{STATIC_URL}/{CARD_FILE}?v={await hass.async_add_executor_job(_version)}")

    websocket_api.async_register_command(hass, ws_get_month)
    websocket_api.async_register_command(hass, ws_list_entries)

    async def handle_set_shift(call: ServiceCall) -> None:
        entry = _resolve_entry(hass, call.data.get("entry_id"))
        plan: ShiftPlan = entry.runtime_data
        start: date = call.data["date"]
        end: date = call.data.get("end_date", start)
        if end < start:
            raise ServiceValidationError("end_date liegt vor date")
        if (end - start).days >= MAX_RANGE_DAYS:
            raise ServiceValidationError(f"Maximal {MAX_RANGE_DAYS} Tage pro Aufruf")
        shift = None if call.data["shift"] == CLEAR else call.data["shift"]
        day = start
        while day <= end:
            plan.set_day(day, shift)
            day += timedelta(days=1)
        plan.commit()

    hass.services.async_register(DOMAIN, SERVICE_SET_SHIFT, handle_set_shift, SET_SHIFT_SCHEMA)
    return True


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
@websocket_api.async_response
async def ws_get_month(hass: HomeAssistant, connection, msg: dict) -> None:
    """Monatsdaten und Schichtkonfiguration für die Lovelace-Karte."""
    try:
        entry = _resolve_entry(hass, msg.get("entry_id"))
    except ServiceValidationError as err:
        connection.send_error(msg["id"], "not_found", str(err))
        return
    plan: ShiftPlan = entry.runtime_data
    shifts = {
        key: {
            "name": info.name,
            "start": info.start.strftime("%H:%M"),
            "end": info.end.strftime("%H:%M"),
        }
        for key, info in all_shifts(entry.options).items()
    }
    connection.send_result(
        msg["id"],
        {
            "entry_id": entry.entry_id,
            "title": entry.title,
            "days": month_days(plan.days, msg["year"], msg["month"]),
            "shifts": shifts,
        },
    )


async def async_setup_entry(hass: HomeAssistant, entry: ShiftConfigEntry) -> bool:
    plan = ShiftPlan(hass, entry.entry_id)
    await plan.async_load()
    entry.runtime_data = plan
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def _async_reload(hass: HomeAssistant, entry: ShiftConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ShiftConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: ShiftConfigEntry) -> None:
    """Gespeicherten Plan löschen, wenn der Eintrag entfernt wird."""
    await ShiftPlan(hass, entry.entry_id).async_remove()
