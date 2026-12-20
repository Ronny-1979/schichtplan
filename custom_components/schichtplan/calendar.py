"""Kalender-Entität mit den Schichten als Termine."""

from __future__ import annotations

from datetime import datetime, timedelta

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import DOMAIN, SIGNAL_UPDATED
from .shifts import URLAUB, ShiftEvent, as_list, events_between
from .store import ShiftPlan


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([ShiftCalendar(entry)])


def _to_event(event: ShiftEvent) -> CalendarEvent:
    return CalendarEvent(
        start=event.start,
        end=event.end,
        summary=event.name,
        description=f"Ort: {event.name}" if event.location else f"Schicht: {event.name}",
        location=event.location,
        uid=f"{event.key}-{event.day.isoformat()}",
    )


class ShiftCalendar(CalendarEntity):
    """Kalender, der die Schichten eines Plans als Termine liefert."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_should_poll = False

    def __init__(self, entry) -> None:
        self._entry = entry
        self._plan: ShiftPlan = entry.runtime_data
        self._attr_unique_id = entry.entry_id
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)}, name=entry.title, manufacturer="Schichtplan"
        )

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, SIGNAL_UPDATED.format(self._entry.entry_id), self._changed
            )
        )

    @callback
    def _changed(self) -> None:
        self.async_write_ha_state()

    def _events(self, start: datetime, end: datetime) -> list[ShiftEvent]:
        return events_between(
            self._plan.days, self._entry.options, start, end, dt_util.get_default_time_zone()
        )

    @property
    def event(self) -> CalendarEvent | None:
        """Laufende oder nächste Schicht."""
        now = dt_util.now()
        upcoming = self._events(now, now + timedelta(days=60))
        return _to_event(upcoming[0]) if upcoming else None

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        result = [_to_event(e) for e in self._events(start_date, end_date)]
        day = start_date.astimezone(dt_util.get_default_time_zone()).date()
        last = end_date.astimezone(dt_util.get_default_time_zone()).date()
        while day <= last:
            if URLAUB in as_list(self._plan.days.get(day.isoformat())):
                result.append(
                    CalendarEvent(
                        start=day,
                        end=day + timedelta(days=1),
                        summary="Urlaub",
                        uid=f"{URLAUB}-{day.isoformat()}",
                    )
                )
            day += timedelta(days=1)
        return result
