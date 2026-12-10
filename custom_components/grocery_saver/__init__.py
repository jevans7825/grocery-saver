"""Grocery Saver: price your Home Assistant shopping list at Woolworths, Coles, Aldi and IGA."""

from __future__ import annotations

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import ServiceValidationError
import homeassistant.helpers.config_validation as cv
from homeassistant.helpers.event import async_track_time_change

from .const import (
    CONF_IGA_STORE, CONF_STORES, DEFAULT_IGA_STORE, DOMAIN, SERVICE_ADD_RESULT, SERVICE_REFRESH, SERVICE_SEARCH,
)
from .coordinator import GrocerySaverCoordinator
from .recipe_api import async_setup_recipes
from .shop_api import async_register_shop_card, async_setup_shop_commands
from .receipt_api import async_setup_receipt_commands, async_setup_receipts_entry

PLATFORMS = [Platform.CALENDAR, Platform.NUMBER, Platform.SELECT, Platform.SENSOR, Platform.TEXT, Platform.TODO]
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
                           vol.Optional("store"): vol.In(["woolworths", "coles", "aldi", "iga"]),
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

    # ---- Shopping list ----
    def _wrap(fn):
        async def _handler(call: ServiceCall):
            try:
                return await fn(_coordinators()[0], {**call.data, "_user": call.context.user_id})
            except ValueError as err:
                raise ServiceValidationError(str(err)) from err
        return _handler

    def _items(value):
        if isinstance(value, str):
            from .shopping import split_items
            return split_items(value)
        return [str(v) for v in cv.ensure_list(value)]

    async def _add_items(c, d):
        return await c.async_add_items(_items(d["items"]), d.get("source"), d.get("list"), d["_user"])

    async def _set_qty(c, d):
        if "qty" not in d and "change" not in d:
            raise ValueError("Give qty or change")
        await c.async_set_qty(d["item"], d.get("qty"), d.get("change"))

    async def _add_suggestion(c, d):
        return {"added": await c.async_add_suggestion(d["index"] - 1, d["qty"])}

    async def _watch_add(c, d):
        for item in _items(d["items"]):
            c.watch_add(item)

    async def _watch_remove(c, d):
        key = d["item"].strip().lower()
        uids = [w["uid"] for w in c.watch if key in (w["uid"].lower(), w["summary"].lower())]
        if not uids:
            raise ValueError(f"{d['item']} isn't on the watch list")
        c.watch_remove(uids)

    async def _named(coro):
        return {"list": await coro}

    ITEM = vol.Required("item")
    for name, fn, schema, resp in [
        ("add_items", _add_items, {vol.Required("items"): vol.Any(cv.string, [cv.string]),
                                   vol.Optional("source"): cv.string, vol.Optional("list"): cv.string}, True),
        ("show_list", lambda c, d: _named(c.async_show_list(d["list"], d["_user"])), {vol.Required("list"): cv.string}, True),
        ("create_list", lambda c, d: _named(c.async_create_list(d["name"], d["show"])),
         {vol.Required("name"): cv.string, vol.Optional("show", default=True): cv.boolean}, True),
        ("delete_list", lambda c, d: _named(c.async_delete_list(d["list"])), {vol.Required("list"): cv.string}, True),
        ("set_quantity", _set_qty, {ITEM: cv.string, vol.Optional("qty"): vol.All(vol.Coerce(int), vol.Range(min=0, max=99)),
                                    vol.Optional("change"): vol.All(vol.Coerce(int), vol.Range(min=-99, max=99))}, False),
        ("tick_item", lambda c, d: c.async_tick(d["item"]), {ITEM: cv.string}, False),
        ("undo_tick", lambda c, d: c.async_undo_tick(), {}, False),
        ("set_aisle", lambda c, d: c.async_set_aisle(d["item"], d["aisle"]), {ITEM: cv.string, vol.Required("aisle"): cv.string}, False),
        ("set_note", lambda c, d: c.async_set_note(d["item"], d.get("note", "")), {ITEM: cv.string, vol.Optional("note", default=""): cv.string}, False),
        ("edit_item", lambda c, d: c.async_edit(d.get("item") or None), {vol.Optional("item"): vol.Any(None, cv.string)}, False),
        ("clear_ticked", lambda c, d: c.async_clear_done(), {}, False),
        ("watch_add", _watch_add, {vol.Required("items"): vol.Any(cv.string, [cv.string])}, False),
        ("watch_remove", _watch_remove, {ITEM: cv.string}, False),
        ("add_suggestion", _add_suggestion, {vol.Required("index"): vol.All(vol.Coerce(int), vol.Range(min=1)),
                                             vol.Optional("qty", default=1): vol.All(vol.Coerce(int), vol.Range(min=1, max=99))}, True),
    ]:
        hass.services.async_register(
            DOMAIN, name, _wrap(fn), schema=vol.Schema(schema),
            supports_response=SupportsResponse.OPTIONAL if resp else SupportsResponse.NONE,
        )

    await async_setup_recipes(hass)
    async_setup_receipt_commands(hass)
    async_setup_shop_commands(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    coordinator = GrocerySaverCoordinator(hass, entry)
    await coordinator.async_load()
    coordinator.receipts = await async_setup_receipts_entry(hass, coordinator)
    entry.runtime_data = coordinator
    coordinator.async_start_listening()
    entry.async_on_unload(coordinator.async_stop_listening)
    entry.async_on_unload(entry.add_update_listener(_reload))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await async_register_shop_card(hass)
    # Pricing a long list for the first time takes minutes (stores are paced),
    # so don't hold up Home Assistant's startup for it.
    entry.async_create_background_task(hass, coordinator.async_update_list_view(), f"{DOMAIN} list view")
    entry.async_create_background_task(hass, coordinator.async_refresh(), f"{DOMAIN} first refresh")

    # Watch list is priced every night at 3:17, gently, while nobody is shopping.
    async def _nightly(now) -> None:
        await coordinator.async_price_watch()

    entry.async_on_unload(async_track_time_change(hass, _nightly, hour=3, minute=17, second=0))
    if coordinator.watch and not coordinator.watch_result.get("last_run"):
        entry.async_create_background_task(hass, coordinator.async_price_watch(), f"{DOMAIN} first watch run")
    return True


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """1.1 -> 1.2: IGA added as a fourth store, priced at the chosen IGA."""
    if entry.version > 1:
        return False
    if entry.minor_version < 2:
        data, options = dict(entry.data), dict(entry.options)
        for d in (data, options):
            if CONF_STORES in d and "iga" not in d[CONF_STORES]:
                d[CONF_STORES] = [*d[CONF_STORES], "iga"]
        data.setdefault(CONF_IGA_STORE, DEFAULT_IGA_STORE)
        hass.config_entries.async_update_entry(entry, data=data, options=options, minor_version=2)
    return True


async def _reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
