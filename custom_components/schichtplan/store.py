"""Persistenz der Schichteinträge."""

from __future__ import annotations

from datetime import date

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import Store

from .const import DOMAIN, EVENT_UPDATED, SIGNAL_UPDATED
from .shifts import as_list, entry_id, merge_entry, remove_entry


class ShiftPlan:
    """Hält den Plan (ISO-Datum -> Liste von Einträgen) und speichert ihn."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self.hass = hass
        self.entry_id = entry_id
        self.days: dict[str, list[str]] = {}
        self._store: Store = Store(hass, 1, f"{DOMAIN}.{entry_id}")

    async def async_load(self) -> None:
        data = await self._store.async_load()
        if data:
            self.days = {
                k: as_list(v) for k, v in data.get("days", {}).items() if as_list(v)
            }

    async def async_remove(self) -> None:
        await self._store.async_remove()

    @callback
    def set_day(self, day: date, value: str | None, *, remove: bool = False) -> None:
        """Eintrag eines Tages ändern.

        value=None leert den Tag. Sonst wird der Eintrag hinzugefügt bzw. ersetzt,
        mit remove=True stattdessen entfernt (value ist dann die ID).
        """
        key = day.isoformat()
        if value is None:
            self.days.pop(key, None)
            return
        current = self.days.get(key, [])
        new = remove_entry(current, value) if remove else merge_entry(current, value)
        if new:
            self.days[key] = new
        else:
            self.days.pop(key, None)

    @callback
    def purge(self, shift_ids: set[str]) -> int:
        """Gelöschte Schichten oder Orte aus allen Tagen entfernen."""
        changed = 0
        for key in list(self.days):
            kept = [v for v in self.days[key] if entry_id(v) not in shift_ids]
            if len(kept) != len(self.days[key]):
                changed += 1
                if kept:
                    self.days[key] = kept
                else:
                    del self.days[key]
        return changed

    @callback
    def commit(self) -> None:
        """Speichern und alle Entitäten/Karten benachrichtigen."""
        self._store.async_delay_save(lambda: {"days": self.days}, 1)
        async_dispatcher_send(self.hass, SIGNAL_UPDATED.format(self.entry_id))
        self.hass.bus.async_fire(EVENT_UPDATED, {"entry_id": self.entry_id})
