"""Shop card: each phone picks its own list, so two people can shop from different lists at once."""

from __future__ import annotations

import logging
from pathlib import Path

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

CARD_URL = "/grocery_saver_static/grocery-saver-shop-card.js"
CARD_FILE = Path(__file__).parent / "www" / "grocery-saver-shop-card.js"
WATCH_CARD_URL = "/grocery_saver_static/grocery-saver-watch-card.js"
WATCH_CARD_FILE = Path(__file__).parent / "www" / "grocery-saver-watch-card.js"
PRICES_CARD_URL = "/grocery_saver_static/grocery-saver-prices-card.js"
PRICES_CARD_FILE = Path(__file__).parent / "www" / "grocery-saver-prices-card.js"
STORES = {"": "", "any": "", "aldi": "Aldi", "woolworths": "Woolworths", "coles": "Coles", "iga": "IGA"}


def _coord(hass: HomeAssistant):
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    if not entries:
        raise HomeAssistantError("Grocery Saver is not set up")
    return entries[0].runtime_data


async def _run(connection, msg, coro) -> None:
    try:
        connection.send_result(msg["id"], await coro)
    except (ValueError, HomeAssistantError) as err:
        connection.send_error(msg["id"], "shop_error", str(err))


def _user(connection) -> str | None:
    return connection.user.id if connection.user else None


@websocket_api.websocket_command({vol.Required("type"): "grocery_saver/shop/view", vol.Optional("list", default="main"): str,
                                  vol.Optional("shop_at", default=""): str})
@websocket_api.async_response
async def ws_view(hass, connection, msg) -> None:
    from .coordinator import async_shop_view

    shop_at = STORES.get(msg["shop_at"].lower(), "")
    await _run(connection, msg, async_shop_view(_coord(hass), msg["list"], _user(connection), shop_at))


@websocket_api.websocket_command({vol.Required("type"): "grocery_saver/shop/tick", vol.Required("list"): str,
                                  vol.Required("uid"): str, vol.Optional("done", default=True): bool})
@websocket_api.async_response
async def ws_tick(hass, connection, msg) -> None:
    from .coordinator import async_shop_tick

    async def _go():
        await async_shop_tick(_coord(hass), msg["list"], msg["uid"], msg["done"])
        return {"ok": True}
    await _run(connection, msg, _go())


@websocket_api.websocket_command({vol.Required("type"): "grocery_saver/shop/clear", vol.Required("list"): str})
@websocket_api.async_response
async def ws_clear(hass, connection, msg) -> None:
    from .coordinator import async_shop_clear

    async def _go():
        await async_shop_clear(_coord(hass), msg["list"])
        return {"ok": True}
    await _run(connection, msg, _go())


@websocket_api.websocket_command({vol.Required("type"): "grocery_saver/shop/add", vol.Required("list"): str,
                                  vol.Required("text"): str})
@websocket_api.async_response
async def ws_add(hass, connection, msg) -> None:
    from .shopping import split_items

    await _run(connection, msg, _coord(hass).async_add_items(split_items(msg["text"]), None, msg["list"],
                                                             _user(connection)))


@websocket_api.websocket_command({vol.Required("type"): "grocery_saver/shop/subscribe"})
@callback
def ws_subscribe(hass, connection, msg) -> None:
    """Tell the card when any list changes or new prices arrive, so it can reload."""
    coord = _coord(hass)

    @callback
    def _changed(*_args) -> None:
        connection.send_message(websocket_api.event_message(msg["id"], {"changed": True}))

    unsubs = [coord.add_list_listener(_changed), coord.book.add_listener(_changed),
              coord.async_add_listener(_changed)]
    connection.subscriptions[msg["id"]] = lambda: [u() for u in unsubs]
    connection.send_result(msg["id"])


@websocket_api.websocket_command({vol.Required("type"): "grocery_saver/history/items"})
@websocket_api.async_response
async def ws_history_items(hass, connection, msg) -> None:
    async def _go():
        return {"items": _coord(hass).history_items()}
    await _run(connection, msg, _go())


@websocket_api.websocket_command({vol.Required("type"): "grocery_saver/history/get", vol.Required("item"): str})
@websocket_api.async_response
async def ws_history_get(hass, connection, msg) -> None:
    async def _go():
        return _coord(hass).price_history(msg["item"])
    await _run(connection, msg, _go())


@websocket_api.websocket_command({vol.Required("type"): "grocery_saver/price/save", vol.Required("item"): str,
                                  vol.Required("price"): vol.Any(None, vol.Coerce(float))})
@websocket_api.async_response
async def ws_save_price(hass, connection, msg) -> None:
    async def _go():
        await _coord(hass).async_save_price(msg["item"], msg["price"])
        return {"ok": True}
    await _run(connection, msg, _go())


def async_setup_shop_commands(hass: HomeAssistant) -> None:
    for cmd in (ws_view, ws_tick, ws_clear, ws_add, ws_subscribe, ws_history_items, ws_history_get, ws_save_price):
        websocket_api.async_register_command(hass, cmd)


async def async_register_shop_card(hass: HomeAssistant) -> None:
    if "frontend" not in hass.config.components or getattr(hass, "http", None) is None:
        return
    key = f"{DOMAIN}_shop_card"
    if hass.data.get(key):
        return
    hass.data[key] = True
    try:
        from homeassistant.components.frontend import add_extra_js_url
        from homeassistant.components.http import StaticPathConfig

        cards = [(CARD_URL, CARD_FILE), (WATCH_CARD_URL, WATCH_CARD_FILE), (PRICES_CARD_URL, PRICES_CARD_FILE)]
        await hass.http.async_register_static_paths(
            [StaticPathConfig(url, str(path), False) for url, path in cards]
        )
        for url, path in cards:
            version = await hass.async_add_executor_job(lambda p=path: int(p.stat().st_mtime))
            add_extra_js_url(hass, f"{url}?v={version}")
    except Exception:  # noqa: BLE001 - the rest of the integration still works
        _LOGGER.exception("Couldn't register the shop card")
