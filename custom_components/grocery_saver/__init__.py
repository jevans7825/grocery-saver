"""Grocery Saver: price your Home Assistant shopping list at Woolworths, Coles and Aldi."""

from __future__ import annotations

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import ServiceValidationError
import homeassistant.helpers.config_validation as cv
from homeassistant.helpers.event import async_track_time_change

from .const import DOMAIN, SERVICE_ADD_RESULT, SERVICE_REFRESH, SERVICE_SEARCH
from .coordinator import GrocerySaverCoordinator

PLATFORMS = [Platform.SELECT, Platform.SENSOR, Platform.TEXT, Platform.TODO]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    async def _refresh(call: ServiceCall) -> None:
        for entry in hass.config_entries.async_loaded_entries(DOMAIN):
            coordinator: GrocerySaverCoordinator = entry.runtime_data
            if call.data.get("clear_cache"):
                coordinator.clear_cache()
            await coordinator.async_refresh()

    hass.services.async_register(
        DOMAIN,
        SERVICE_REFRESH,
        _refresh,
        schema=vol.Schema({vol.Optional("clear_cache", default=False): cv.boolean}),
    )

    def _coordinators() -> list[GrocerySaverCoordinator]:
        coords = [e.runtime_data for e in hass.config_entries.async_loaded_entries(DOMAIN)]
        if not coords:
            raise ServiceValidationError("Grocery Saver is not set up")
        return coords

    async def _search(call: ServiceCall) -> ServiceResponse:
        results = await _coordinators()[0].async_search(call.data["query"])
        return {"results": [p.as_dict() for p in results]}

    async def _add(call: ServiceCall) -> ServiceResponse:
        try:
            added = await _coordinators()[0].async_add_search_result(
                call.data["index"] - 1, call.data["qty"], call.data["target"]
            )
        except ValueError as err:
            raise ServiceValidationError(str(err)) from err
        return {"added": added}

    hass.services.async_register(
        DOMAIN, SERVICE_SEARCH, _search,
        schema=vol.Schema({vol.Required("query"): cv.string}),
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_ADD_RESULT, _add,
        schema=vol.Schema({vol.Required("index"): vol.All(vol.Coerce(int), vol.Range(min=1)),
                           vol.Optional("qty", default=1): vol.All(vol.Coerce(int), vol.Range(min=1, max=99)),
                           vol.Optional("target", default="list"): vol.In(["list", "watch"])}),
        supports_response=SupportsResponse.OPTIONAL,
    )

    async def _add_item(call: ServiceCall) -> ServiceResponse:
        added = await _coordinators()[0].async_add_item(
            call.data["item"], call.data["qty"], call.data.get("store"), call.data.get("product_id")
        )
        return {"added": added}

    async def _watch_from_list(call: ServiceCall) -> ServiceResponse:
        return {"added": await _coordinators()[0].async_watch_from_list()}

    async def _refresh_watch(call: ServiceCall) -> None:
        await _coordinators()[0].async_price_watch()

    hass.services.async_register(
        DOMAIN, "add_item", _add_item,
        schema=vol.Schema({vol.Required("item"): cv.string,
                           vol.Optional("qty", default=1): vol.All(vol.Coerce(int), vol.Range(min=1, max=99)),
                           vol.Optional("store"): vol.In(["woolworths", "coles", "aldi"]),
                           vol.Optional("product_id"): cv.string}),
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(DOMAIN, "watch_from_list", _watch_from_list,
                                 supports_response=SupportsResponse.OPTIONAL)
    hass.services.async_register(DOMAIN, "refresh_watch", _refresh_watch)

    async def _fix_pin(call: ServiceCall) -> None:
        try:
            await _coordinators()[0].async_fix_pin(call.data["index"] - 1)
        except ValueError as err:
            raise ServiceValidationError(str(err)) from err

    async def _fix_clear(call: ServiceCall) -> None:
        await _coordinators()[0].async_fix_clear()

    hass.services.async_register(DOMAIN, "use_candidate", _fix_pin,
                                 schema=vol.Schema({vol.Required("index"): vol.All(vol.Coerce(int), vol.Range(min=1))}))
    hass.services.async_register(DOMAIN, "auto_match", _fix_clear)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    coordinator = GrocerySaverCoordinator(hass, entry)
    await coordinator.async_load()
    entry.runtime_data = coordinator
    coordinator.async_start_listening()
    entry.async_on_unload(coordinator.async_stop_listening)
    entry.async_on_unload(entry.add_update_listener(_reload))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    # Pricing a long list for the first time takes minutes (stores are paced),
    # so don't hold up Home Assistant's startup for it.
    entry.async_create_background_task(hass, coordinator.async_refresh(), f"{DOMAIN} first refresh")

    # Watch list is priced every night at 3:17, gently, while nobody is shopping.
    async def _nightly(now) -> None:
        await coordinator.async_price_watch()

    entry.async_on_unload(async_track_time_change(hass, _nightly, hour=3, minute=17, second=0))
    if coordinator.watch and not coordinator.watch_result.get("last_run"):
        entry.async_create_background_task(hass, coordinator.async_price_watch(), f"{DOMAIN} first watch run")
    return True


async def _reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
