"""Config- und Options-Flow: Name und Zeiten der Schichten."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers.selector import TextSelector, TimeSelector

from .const import DOMAIN
from .shifts import DEFAULTS, SHIFT_KEYS, parse_time


def _fields(current: dict[str, Any]) -> dict[Any, Any]:
    fields: dict[Any, Any] = {}
    for key in SHIFT_KEYS:
        for field, selector in (
            ("name", TextSelector()),
            ("start", TimeSelector()),
            ("end", TimeSelector()),
        ):
            name = f"{key}_{field}"
            fields[vol.Required(name, default=current.get(name, DEFAULTS[name]))] = selector
    return fields


def _validate(user_input: dict[str, Any]) -> dict[str, str]:
    errors: dict[str, str] = {}
    for key in SHIFT_KEYS:
        if not str(user_input[f"{key}_name"]).strip():
            errors[f"{key}_name"] = "name_empty"
        elif parse_time(user_input[f"{key}_start"]) == parse_time(user_input[f"{key}_end"]):
            errors[f"{key}_end"] = "same_time"
    return errors


class SchichtplanConfigFlow(ConfigFlow, domain=DOMAIN):
    """Einrichtung über die Oberfläche."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = _validate(user_input)
            if not errors:
                options = {k: v for k, v in user_input.items() if k != CONF_NAME}
                return self.async_create_entry(
                    title=user_input[CONF_NAME].strip() or "Schichtplan",
                    data={},
                    options=options,
                )
        current = user_input or {}
        schema = vol.Schema(
            {vol.Required(CONF_NAME, default=current.get(CONF_NAME, "Schichtplan")): TextSelector(),
             **_fields(current)}
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry) -> "SchichtplanOptionsFlow":
        return SchichtplanOptionsFlow()


class SchichtplanOptionsFlow(OptionsFlow):
    """Zeiten und Namen der Schichten später ändern."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = _validate(user_input)
            if not errors:
                return self.async_create_entry(data=user_input)
        current = user_input or dict(self.config_entry.options)
        return self.async_show_form(
            step_id="init", data_schema=vol.Schema(_fields(current)), errors=errors
        )
