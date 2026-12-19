"""Konstanten für Schichtplan."""

DOMAIN = "schichtplan"

EVENT_UPDATED = f"{DOMAIN}_updated"
SIGNAL_UPDATED = f"{DOMAIN}_updated_{{}}"

SERVICE_SET_SHIFT = "set_shift"
CLEAR = "clear"

STATIC_URL = f"/{DOMAIN}_static"
CARD_FILE = "schichtplan-card.js"
