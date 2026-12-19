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
from .shifts import NONE, OFF, event_for_day, get_shifts, shift_map
from .store import ShiftPlan


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities(
        [ShiftDaySensor(entry, "today", 0), ShiftDaySensor(entry, "tomorrow", 1)]
    )


class ShiftDaySensor(SensorEntity):
    """Zustand: Name der Schicht, 'frei' oder 'none' (nicht geplant)."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_device_class = SensorDeviceClass.ENUM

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
    def options(self) -> list[str]:
        return [s.name for s in get_shifts(self._entry.options)] + [OFF, NONE]

    @property
    def native_value(self) -> str:
        value = self._plan.days.get(self._day.isoformat())
        if value == OFF:
            return OFF
        info = shift_map(self._entry.options).get(value or "")
        return info.name if info else NONE

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        attrs: dict[str, Any] = {"date": self._day.isoformat()}
        value = self._plan.days.get(self._day.isoformat())
        info = shift_map(self._entry.options).get(value or "")
        if info:
            event = event_for_day(
                self._plan.days, self._entry.options, self._day, dt_util.get_default_time_zone()
            )
            attrs["shift_id"] = info.id
            attrs["color"] = info.color
            attrs["start"] = event.start.isoformat() if event else None
            attrs["end"] = event.end.isoformat() if event else None
        return attrs
