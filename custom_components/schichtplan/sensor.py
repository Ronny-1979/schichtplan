"""Sensoren: Schicht heute / morgen / aktuell."""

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
from .shifts import OFF, URLAUB, as_list, current_event, events_for_day, get_places, get_shifts
from .store import ShiftPlan


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities(
        [
            ShiftDaySensor(entry, "today", 0), ShiftDaySensor(entry, "tomorrow", 1), ShiftNowSensor(entry),
            ShiftPeriodSensor(entry),
            ShiftDayPeriodSensor(entry, "today_period", 0),
            ShiftDayPeriodSensor(entry, "tomorrow_period", 1),
        ]
    )


class ShiftDaySensor(SensorEntity):
    """Zustand: Name der Schicht oder 'frei' (auch wenn nichts eingetragen ist)."""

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
        if self._offset == 0:  # heute: Wechsel zum zweiten Eintrag zur Startzeit
            self.async_on_remove(async_track_time_change(self.hass, self._midnight, second=0))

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
        opts = self._entry.options
        names = [s.name for s in get_shifts(opts)] + [p.name for p in get_places(opts)] + [OFF, URLAUB]
        # Manuelle Einzeltag-Einträge haben beliebige Titel: den aktuellen Wert immer zulassen,
        # sonst wirft der ENUM-Sensor einen ValueError (kann Home Assistant zum Absturz bringen).
        value = self.native_value
        if value not in names:
            names.append(value)
        return names

    def _events(self):
        return events_for_day(
            self._plan.days, self._entry.options, self._day, dt_util.get_default_time_zone()
        )

    def _idle(self) -> str:
        """Ohne Termin: 'urlaub' (wenn der Tag so eingetragen ist), sonst 'frei'."""
        return URLAUB if URLAUB in as_list(self._plan.days.get(self._day.isoformat())) else OFF

    def _shown(self, events):
        """Angezeigter Eintrag: heute der zuletzt begonnene (sonst der erste), morgen der erste."""
        if not events:
            return None
        if self._offset == 0:
            now = dt_util.now()
            started = [e for e in events if e.start <= now]
            return started[-1] if started else events[0]
        return events[0]

    @property
    def native_value(self) -> str:
        events = self._events()
        shown = self._shown(events)
        return shown.name if shown else self._idle()

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        attrs: dict[str, Any] = {"date": self._day.isoformat()}
        events = self._events()
        if events:
            event = self._shown(events)
            attrs["shift_id"] = event.key
            attrs["color"] = event.color
            attrs["place"] = event.location is not None
            attrs["start"] = event.start.isoformat()
            attrs["end"] = event.end.isoformat()
            attrs["entries"] = [
                {
                    "name": e.name,
                    "place": e.location is not None,
                    "start": e.start.isoformat(),
                    "end": e.end.isoformat(),
                }
                for e in events
            ]
        return attrs


class ShiftNowSensor(ShiftDaySensor):
    """Zustand: Name der gerade laufenden Schicht bzw. des Ortes, sonst 'frei'."""

    def __init__(self, entry) -> None:
        super().__init__(entry, "now", 0)

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, SIGNAL_UPDATED.format(self._entry.entry_id), self._changed
            )
        )
        # jede volle Minute prüfen, damit Beginn und Ende der Schicht pünktlich umschalten
        self.async_on_remove(async_track_time_change(self.hass, self._midnight, second=0))

    def _current(self):
        return current_event(
            self._plan.days, self._entry.options, dt_util.now(), dt_util.get_default_time_zone()
        )

    @property
    def native_value(self) -> str:
        event = self._current()
        if event:
            return event.name
        today = dt_util.now().date().isoformat()
        return URLAUB if URLAUB in as_list(self._plan.days.get(today)) else OFF

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        event = self._current()
        if not event:
            return {}
        now = dt_util.now()
        return {
            "shift_id": event.key,
            "color": event.color,
            "place": event.location is not None,
            "start": event.start.isoformat(),
            "end": event.end.isoformat(),
            "period": f"{event.start:%H:%M}–{event.end:%H:%M}",
            "remaining_minutes": max(0, int((event.end - now).total_seconds() // 60)),
        }


class ShiftPeriodSensor(ShiftNowSensor):
    """Zustand: Zeitraum der laufenden Schicht, z. B. '05:30–13:30', sonst '–'."""

    _attr_device_class = None

    def __init__(self, entry) -> None:
        ShiftDaySensor.__init__(self, entry, "period", 0)

    @property
    def options(self):  # kein ENUM
        return None

    @property
    def native_value(self) -> str:
        event = self._current()
        return f"{event.start:%H:%M}–{event.end:%H:%M}" if event else "–"


class ShiftDayPeriodSensor(ShiftDaySensor):
    """Zeit des angezeigten Eintrags (wie der Namens-Sensor), z. B. '05:30–13:30', sonst '–'."""

    _attr_device_class = None

    @property
    def options(self):  # kein ENUM
        return None

    @property
    def native_value(self) -> str:
        shown = self._shown(self._events())
        return f"{shown.start:%H:%M}–{shown.end:%H:%M}" if shown else "–"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        events = self._events()
        return {
            "date": self._day.isoformat(),
            "all": ", ".join(f"{e.start:%H:%M}–{e.end:%H:%M}" for e in events),
        }
