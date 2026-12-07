"""Receipts: websocket commands for the receipts card, services, and serving the card."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
import homeassistant.helpers.config_validation as cv

from .const import DOMAIN
from .receipts import ReceiptBook, ReceiptError

_LOGGER = logging.getLogger(__name__)

CARD_URL = "/grocery_saver_static/grocery-saver-receipts-card.js"
CARD_FILE = Path(__file__).parent / "www" / "grocery-saver-receipts-card.js"
DATA_RECEIPTS = f"{DOMAIN}_receipts"


def get_receipts(hass: HomeAssistant) -> ReceiptBook:
    book = hass.data.get(DATA_RECEIPTS)
    if book is None:
        raise HomeAssistantError("Grocery Saver is not set up")
    return book


async def _run(connection, msg, coro) -> None:
    try:
        connection.send_result(msg["id"], await coro)
    except ReceiptError as err:
        connection.send_error(msg["id"], "receipt_error", str(err))


@websocket_api.websocket_command({vol.Required("type"): "grocery_saver/receipts/list"})
@websocket_api.async_response
async def ws_list(hass, connection, msg) -> None:
    from homeassistant.util import dt as dt_util

    book = get_receipts(hass)
    st = book.stats(dt_util.now().date(), book.coordinator.weekly_budget)
    connection.send_result(msg["id"], {"receipts": book.listing(), "month": st["month"], "stats": st})


@websocket_api.websocket_command({vol.Required("type"): "grocery_saver/receipts/get", vol.Required("receipt_id"): str,
                                  vol.Optional("with_image", default=False): bool})
@websocket_api.async_response
async def ws_get(hass, connection, msg) -> None:
    async def _get():
        book = get_receipts(hass)
        r = dict(book.get(msg["receipt_id"]))
        if msg["with_image"]:
            r["image_data"] = await book.async_image(msg["receipt_id"])
        return r
    await _run(connection, msg, _get())


@websocket_api.websocket_command({vol.Required("type"): "grocery_saver/receipts/scan", vol.Required("image"): str})
@websocket_api.async_response
async def ws_scan(hass, connection, msg) -> None:
    await _run(connection, msg, get_receipts(hass).async_scan(msg["image"]))


@websocket_api.websocket_command({
    vol.Required("type"): "grocery_saver/receipts/update", vol.Required("receipt_id"): str,
    vol.Optional("store"): str, vol.Optional("date"): str, vol.Optional("total"): vol.Coerce(float),
    vol.Optional("items"): [dict],
})
@websocket_api.async_response
async def ws_update(hass, connection, msg) -> None:
    changes = {k: v for k, v in msg.items() if k in ("store", "date", "total", "items")}
    await _run(connection, msg, get_receipts(hass).async_update(msg["receipt_id"], changes))


@websocket_api.websocket_command({vol.Required("type"): "grocery_saver/receipts/toggle_match", vol.Required("receipt_id"): str,
                                  vol.Required("index"): int, vol.Required("store"): str})
@websocket_api.async_response
async def ws_toggle(hass, connection, msg) -> None:
    await _run(connection, msg, get_receipts(hass).async_toggle_match(msg["receipt_id"], msg["index"], msg["store"]))


@websocket_api.websocket_command({vol.Required("type"): "grocery_saver/receipts/watch", vol.Required("receipt_id"): str})
@websocket_api.async_response
async def ws_watch(hass, connection, msg) -> None:
    """Watch every item on a receipt (they're things you buy)."""
    async def _w():
        book = get_receipts(hass)
        r = book.get(msg["receipt_id"])
        coord = book.coordinator
        added = [n for n in (book._bought_name(it) for it in r["items"] if not it.get("by_weight"))
                 if coord.watch_add(n, price_now=False)]
        if added:
            from .compare import parse_item
            hass.async_create_task(coord.async_price_watch(only=[parse_item(n).query.lower() for n in added]))
        return {"added": added}
    await _run(connection, msg, _w())


@websocket_api.websocket_command({vol.Required("type"): "grocery_saver/receipts/budget", vol.Required("budget"): vol.Coerce(float)})
@websocket_api.async_response
async def ws_budget(hass, connection, msg) -> None:
    book = get_receipts(hass)
    coord = book.coordinator
    coord.weekly_budget = max(0.0, msg["budget"])
    coord.budget_alerted = []
    coord._save()
    book._changed()
    coord.async_update_listeners()
    await book._check_budget()
    connection.send_result(msg["id"], {"budget": coord.weekly_budget})


@websocket_api.websocket_command({vol.Required("type"): "grocery_saver/receipts/delete", vol.Required("receipt_id"): str})
@websocket_api.async_response
async def ws_delete(hass, connection, msg) -> None:
    async def _del():
        await get_receipts(hass).async_delete(msg["receipt_id"])
        return {"deleted": msg["receipt_id"]}
    await _run(connection, msg, _del())


@websocket_api.websocket_command({vol.Required("type"): "grocery_saver/receipts/to_list", vol.Required("receipt_id"): str,
                                  vol.Required("items"): [vol.Coerce(int)]})
@websocket_api.async_response
async def ws_to_list(hass, connection, msg) -> None:
    """Put chosen receipt items back on the shopping list."""
    async def _add():
        book = get_receipts(hass)
        r = book.get(msg["receipt_id"])
        names = [r["items"][i]["name"] for i in msg["items"] if 0 <= i < len(r["items"])]
        return await book.coordinator.async_add_items(names)
    await _run(connection, msg, _add())


async def _register_card(hass: HomeAssistant) -> None:
    if "frontend" not in hass.config.components or getattr(hass, "http", None) is None:
        return
    from homeassistant.components.frontend import add_extra_js_url
    from homeassistant.components.http import StaticPathConfig

    await hass.http.async_register_static_paths([StaticPathConfig(CARD_URL, str(CARD_FILE), False)])
    version = await hass.async_add_executor_job(lambda: int(CARD_FILE.stat().st_mtime))
    add_extra_js_url(hass, f"{CARD_URL}?v={version}")


def async_setup_receipt_commands(hass: HomeAssistant) -> None:
    """Websocket commands and services (once per HA start)."""
    for cmd in (ws_list, ws_get, ws_scan, ws_update, ws_delete, ws_to_list, ws_toggle, ws_watch, ws_budget):
        websocket_api.async_register_command(hass, cmd)

    async def _scan_file(call: ServiceCall) -> ServiceResponse:
        import base64

        path = Path(call.data["file"])
        if not hass.config.is_allowed_path(str(path)):
            raise ServiceValidationError(f"{path} isn't in an allowed folder (allowlist_external_dirs)")
        data = await hass.async_add_executor_job(path.read_bytes)
        try:
            r = await get_receipts(hass).async_scan(base64.b64encode(data).decode())
        except ReceiptError as err:
            raise ServiceValidationError(str(err)) from err
        return {"receipt_id": r["id"], "store": r["store"], "total": r["total"], "items": len(r["items"])}

    hass.services.async_register(DOMAIN, "scan_receipt", _scan_file,
                                 schema=vol.Schema({vol.Required("file"): cv.string}),
                                 supports_response=SupportsResponse.OPTIONAL)


async def async_setup_receipts_entry(hass: HomeAssistant, coordinator) -> ReceiptBook:
    book = ReceiptBook(hass, coordinator)
    await book.async_load()
    hass.data[DATA_RECEIPTS] = book
    if not hass.data.get(f"{DATA_RECEIPTS}_card"):
        hass.data[f"{DATA_RECEIPTS}_card"] = True
        try:
            await _register_card(hass)
        except Exception:  # noqa: BLE001 - receipts still work via the service
            _LOGGER.exception("Couldn't register the receipts card")
    return book
