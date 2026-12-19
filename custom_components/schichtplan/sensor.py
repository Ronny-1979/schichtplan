"""Sensoren: Schicht heute / morgen."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_time_change
from homeassistant.util import dt as dt_util

from .const import DOMAIN, SIGNAL_UPDATED
from .shifts import OFF, SHIFT_KEYS, VALID_SHIFTS, event_for_day, shift_info
from .store import ShiftPlan

NONE_STATE = "none"


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities(
        [ShiftDaySensor(entry, "today", 0), ShiftDaySensor(entry, "tomorrow", 1)]
    )


class ShiftDaySensor(SensorEntity):
    """Zustand: frueh | mittel | spaet | frei | none (Schlüssel bleiben sprachunabhängig)."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = [*VALID_SHIFTS, NONE_STATE]

    def __init__(self, entry, key: str, offset: int) -> None:
        self._entry = entry
        self._plan: ShiftPlan = entry.runtime_data
        self._offset = offset
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)}, name=entry.title, manufacturer="Schichtplan"
        )

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, SIGNAL_UPDATED.format(self._entry.entry_id), self._changed
            )
        )
        self.async_on_remove(
            async_track_time_change(self.hass, self._midnight, hour=0, minute=0, second=1)
        )

    @callback
    def _changed(self) -> None:
        self.async_write_ha_state()

    @callback
    def _midnight(self, _now: datetime) -> None:
        self.async_write_ha_state()

    @property
    def _day(self) -> date:
        return dt_util.now().date() + timedelta(days=self._offset)

    @property
    def native_value(self) -> str:
        return self._plan.days.get(self._day.isoformat(), NONE_STATE)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        key = self.native_value
        attrs: dict[str, Any] = {"date": self._day.isoformat()}
        if key in SHIFT_KEYS:
            info = shift_info(self._entry.options, key)
            event = event_for_day(
                self._plan.days, self._entry.options, self._day, dt_util.get_default_time_zone()
            )
            attrs["shift_name"] = info.name
            attrs["start"] = event.start.isoformat() if event else None
            attrs["end"] = event.end.isoformat() if event else None
        elif key == OFF:
            attrs["shift_name"] = None
        return attrs
