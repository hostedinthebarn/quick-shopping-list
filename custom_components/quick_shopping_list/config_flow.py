"""Config flow for Quick Shopping List."""

from __future__ import annotations

import secrets
from typing import Any

from homeassistant.config_entries import (
    CONN_CLASS_LOCAL_PUSH,
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback

from .const import CONFIG_STEP_USER_DATA_SCHEMA, DOMAIN, NAME, get_options_schema


class QuickShoppingListConfigFlow(ConfigFlow, domain=DOMAIN):
    """Config flow for Quick Shopping List."""

    VERSION = 1
    CONNECTION_CLASS = CONN_CLASS_LOCAL_PUSH

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle initial setup."""
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")

        if user_input is None:
            return self.async_show_form(
                step_id="user", data_schema=CONFIG_STEP_USER_DATA_SCHEMA
            )

        await self.async_set_unique_id(secrets.token_hex(6))
        self._abort_if_unique_id_configured(updates=user_input)
        return self.async_create_entry(title=NAME, data=user_input, options=user_input)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow."""
        return QuickShoppingListOptionsFlow()


class QuickShoppingListOptionsFlow(OptionsFlow):
    """Options flow for Quick Shopping List."""

    # NO __init__ storing config_entry. `OptionsFlow.config_entry` became a
    # read-only PROPERTY in HA 2024.11+, so assigning it raised
    # "property 'config_entry' ... has no setter" and every attempt to open
    # Configure returned a 500. The framework supplies self.config_entry.

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle options update."""
        if user_input is not None:
            result = self.async_create_entry(title="", data=user_input)
            self.hass.async_create_task(
                self.hass.config_entries.async_reload(self.config_entry.entry_id)
            )
            return result

        return self.async_show_form(
            step_id="init",
            data_schema=get_options_schema(self.config_entry),
        )
