"""Config-Flow: nur der Name des Plans. Die Schichten legst du im Karten-Editor an."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_NAME
from homeassistant.helpers.selector import TextSelector

from .const import DOMAIN
from .shifts import default_shifts


class SchichtplanConfigFlow(ConfigFlow, domain=DOMAIN):
    """Einrichtung über die Oberfläche."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            name = str(user_input[CONF_NAME]).strip()
            if not name:
                errors[CONF_NAME] = "name_empty"
            else:
                return self.async_create_entry(
                    title=name, data={}, options={"shifts": default_shifts()}
                )
        default = (user_input or {}).get(CONF_NAME, "Schichtplan")
        schema = vol.Schema({vol.Required(CONF_NAME, default=default): TextSelector()})
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)
