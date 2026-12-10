"""Config flow for Grocery Saver."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    CONF_CACHE_HOURS,
    CONF_IGA_STORE,
    CONF_NOTIFY,
    CONF_STORES,
    CONF_TODO_ENTITY,
    CONF_UPDATE_MINUTES,
    DEFAULT_CACHE_HOURS,
    DEFAULT_IGA_STORE,
    DEFAULT_STORES,
    DEFAULT_TODO_ENTITY,
    DEFAULT_UPDATE_MINUTES,
    DOMAIN,
)

STORE_OPTIONS = [
    selector.SelectOptionDict(value="woolworths", label="Woolworths"),
    selector.SelectOptionDict(value="coles", label="Coles"),
    selector.SelectOptionDict(value="aldi", label="Aldi"),
    selector.SelectOptionDict(value="iga", label="IGA"),
]


def _schema(defaults: dict[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_TODO_ENTITY, default=defaults.get(CONF_TODO_ENTITY, DEFAULT_TODO_ENTITY)): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="todo")
            ),
            vol.Required(CONF_STORES, default=defaults.get(CONF_STORES, DEFAULT_STORES)): selector.SelectSelector(
                selector.SelectSelectorConfig(options=STORE_OPTIONS, multiple=True, mode=selector.SelectSelectorMode.LIST)
            ),
            vol.Required(CONF_CACHE_HOURS, default=defaults.get(CONF_CACHE_HOURS, DEFAULT_CACHE_HOURS)): selector.NumberSelector(
                selector.NumberSelectorConfig(min=1, max=72, step=1, unit_of_measurement="h", mode=selector.NumberSelectorMode.BOX)
            ),
            vol.Required(CONF_UPDATE_MINUTES, default=defaults.get(CONF_UPDATE_MINUTES, DEFAULT_UPDATE_MINUTES)): selector.NumberSelector(
                selector.NumberSelectorConfig(min=10, max=1440, step=5, unit_of_measurement="min", mode=selector.NumberSelectorMode.BOX)
            ),
            vol.Required(CONF_IGA_STORE, default=str(defaults.get(CONF_IGA_STORE) or DEFAULT_IGA_STORE)): selector.TextSelector(),
            vol.Optional(CONF_NOTIFY, description={"suggested_value": defaults.get(CONF_NOTIFY, "")}): selector.TextSelector(),
        }
    )


class GrocerySaverConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1
    MINOR_VERSION = 2

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            user_input[CONF_IGA_STORE] = str(user_input.get(CONF_IGA_STORE) or DEFAULT_IGA_STORE).strip()
            if not user_input[CONF_STORES]:
                errors[CONF_STORES] = "no_stores"
            elif not user_input[CONF_IGA_STORE].isdigit():
                errors[CONF_IGA_STORE] = "bad_iga_store"
            else:
                await self.async_set_unique_id(user_input[CONF_TODO_ENTITY])
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title="Grocery Saver", data=user_input)
        return self.async_show_form(step_id="user", data_schema=_schema(user_input or {}), errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return GrocerySaverOptionsFlow()


class GrocerySaverOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            notify = (user_input.get(CONF_NOTIFY) or "").strip()
            if notify.startswith("notify."):
                notify = notify[len("notify."):]
            user_input[CONF_NOTIFY] = notify
            user_input[CONF_IGA_STORE] = str(user_input.get(CONF_IGA_STORE) or DEFAULT_IGA_STORE).strip()
            if not user_input[CONF_STORES]:
                errors[CONF_STORES] = "no_stores"
            elif not user_input[CONF_IGA_STORE].isdigit():
                errors[CONF_IGA_STORE] = "bad_iga_store"
            elif notify and not self.hass.services.has_service("notify", notify):
                errors[CONF_NOTIFY] = "bad_notify"
            else:
                return self.async_create_entry(data=user_input)
        current = {**self.config_entry.data, **self.config_entry.options}
        return self.async_show_form(step_id="init", data_schema=_schema(current), errors=errors)
