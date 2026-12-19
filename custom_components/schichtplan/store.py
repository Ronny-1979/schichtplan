"""Persistenz der Schichteinträge."""

from __future__ import annotations

from datetime import date

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import Store

from .const import DOMAIN, EVENT_UPDATED, SIGNAL_UPDATED


class ShiftPlan:
    """Hält den Plan (ISO-Datum -> Schicht-ID oder 'frei') und speichert ihn."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self.hass = hass
        self.entry_id = entry_id
        self.days: dict[str, str] = {}
        self._store: Store = Store(hass, 1, f"{DOMAIN}.{entry_id}")

    async def async_load(self) -> None:
        data = await self._store.async_load()
        if data:
            self.days = {k: v for k, v in data.get("days", {}).items() if isinstance(v, str)}

    async def async_remove(self) -> None:
        await self._store.async_remove()

    @callback
    def set_day(self, day: date, shift: str | None) -> None:
        """Schicht setzen; None löscht den Eintrag."""
        key = day.isoformat()
        if shift is None:
            self.days.pop(key, None)
        else:
            self.days[key] = shift

    @callback
    def purge(self, shift_ids: set[str]) -> int:
        """Alle Tage entfernen, die eine der (gelöschten) Schichten oder Orte nutzen."""
        gone = [k for k, v in self.days.items() if v.partition("@")[0] in shift_ids]
        for key in gone:
            del self.days[key]
        return len(gone)

    @callback
    def commit(self) -> None:
        """Speichern und alle Entitäten/Karten benachrichtigen."""
        self._store.async_delay_save(lambda: {"days": self.days}, 1)
        async_dispatcher_send(self.hass, SIGNAL_UPDATED.format(self.entry_id))
        self.hass.bus.async_fire(EVENT_UPDATED, {"entry_id": self.entry_id})
