"""Recipes: websocket commands for the recipes card, services, and serving the card."""

from __future__ import annotations

import inspect
import logging
import re
from datetime import timedelta
from pathlib import Path
from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
import homeassistant.helpers.config_validation as cv

from .const import DOMAIN
from .recipes import RecipeBook, RecipeError, gluten_check

_LOGGER = logging.getLogger(__name__)

CARD_URL = "/grocery_saver_static/grocery-saver-recipes-card.js"
CARD_FILE = Path(__file__).parent / "www" / "grocery-saver-recipes-card.js"
DATA_BOOK = f"{DOMAIN}_recipes"

RECIPE_SCHEMA = vol.Schema({
    vol.Optional("id"): vol.Any(None, str),
    vol.Required("name"): str,
    vol.Optional("description"): vol.Any(None, str),
    vol.Optional("author"): vol.Any(None, str),
    vol.Optional("notes"): vol.Any(None, str),
    vol.Optional("image"): vol.Any(None, str),
    vol.Optional("source"): vol.Any(None, str),
    vol.Optional("source_name"): vol.Any(None, str),
    vol.Optional("servings"): vol.Any(None, vol.Coerce(int)),
    vol.Optional("prep_minutes"): vol.Any(None, vol.Coerce(int)),
    vol.Optional("cook_minutes"): vol.Any(None, vol.Coerce(int)),
    vol.Optional("ingredients"): vol.Any(str, [str]),
    vol.Optional("steps"): vol.Any(str, [str]),
    vol.Optional("tags"): vol.Any(str, [str]),
    vol.Optional("category"): vol.Any(None, str),
    vol.Optional("family"): bool,
    vol.Optional("favourite"): bool,
    vol.Optional("gluten_free"): vol.Any(None, bool),
    vol.Optional("online_id"): vol.Any(None, str),
}, extra=vol.REMOVE_EXTRA)


def get_book(hass: HomeAssistant) -> RecipeBook:
    return hass.data[DATA_BOOK]


def _coordinator(hass: HomeAssistant):
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    if not entries:
        raise HomeAssistantError("Grocery Saver is not set up")
    return entries[0].runtime_data


async def add_to_shopping_list(hass: HomeAssistant, items: list[str], recipe_name: str) -> dict[str, Any]:
    """Put items on the shopping list that Grocery Saver prices."""
    items = [i.strip() for i in items if i and i.strip()]
    if not items:
        return {"added": 0, "merged": 0}
    coord = _coordinator(hass)
    if hasattr(coord, "async_add_items"):
        # Newer list: merges duplicates, files into aisles, notes "for <recipe>".
        # Recipes always go on the main list, whichever list the dashboard is showing.
        if "list_key" in inspect.signature(coord.async_add_items).parameters:
            result = await coord.async_add_items(items, recipe_name, list_key="main")
        else:
            result = await coord.async_add_items(items, recipe_name)
        if isinstance(result, dict):
            def _n(v):
                return len(v) if isinstance(v, (list, tuple)) else int(v or 0)
            return {"added": _n(result.get("added")), "merged": _n(result.get("merged"))}
        return {"added": len(items), "merged": 0}
    for item in items:
        await coord.async_add_item(item)
    return {"added": len(items), "merged": 0}


# ------------------------------------------------------------ websocket


def _ws(hass, connection, msg, fn):
    """Run fn() and reply, turning RecipeError into a readable error."""
    try:
        connection.send_result(msg["id"], fn())
    except RecipeError as err:
        connection.send_error(msg["id"], "recipe_error", str(err))


@websocket_api.websocket_command({vol.Required("type"): "grocery_saver/recipes/list"})
@callback
def ws_list(hass, connection, msg):
    _ws(hass, connection, msg, lambda: {"recipes": get_book(hass).summaries()})


@websocket_api.websocket_command({vol.Required("type"): "grocery_saver/recipes/get", vol.Required("recipe_id"): str})
@callback
def ws_get(hass, connection, msg):
    def _do():
        recipe = get_book(hass).get(msg["recipe_id"])
        return {**recipe, "gluten_check": gluten_check(recipe.get("ingredients"))}
    _ws(hass, connection, msg, _do)


@websocket_api.websocket_command(
    {vol.Required("type"): "grocery_saver/recipes/save", vol.Required("recipe"): RECIPE_SCHEMA})
@callback
def ws_save(hass, connection, msg):
    _ws(hass, connection, msg, lambda: get_book(hass).save(msg["recipe"]))


@websocket_api.websocket_command({vol.Required("type"): "grocery_saver/recipes/delete", vol.Required("recipe_id"): str})
@callback
def ws_delete(hass, connection, msg):
    _ws(hass, connection, msg, lambda: get_book(hass).delete(msg["recipe_id"]) or {"deleted": msg["recipe_id"]})


@websocket_api.websocket_command({vol.Required("type"): "grocery_saver/recipes/favourite",
                                  vol.Required("recipe_id"): str, vol.Required("favourite"): bool})
@callback
def ws_favourite(hass, connection, msg):
    _ws(hass, connection, msg, lambda: get_book(hass).set_favourite(msg["recipe_id"], msg["favourite"]))


@websocket_api.websocket_command({vol.Required("type"): "grocery_saver/recipes/gluten_free",
                                  vol.Required("recipe_id"): str, vol.Required("gluten_free"): bool})
@callback
def ws_gluten_free(hass, connection, msg):
    def _do():
        recipe = get_book(hass).set_gluten_free(msg["recipe_id"], msg["gluten_free"])
        return {**recipe, "gluten_check": gluten_check(recipe.get("ingredients"))}
    _ws(hass, connection, msg, _do)


@websocket_api.websocket_command({vol.Required("type"): "grocery_saver/recipes/search_online",
                                  vol.Required("query"): str})
@websocket_api.async_response
async def ws_search_online(hass, connection, msg):
    try:
        results = await get_book(hass).async_search_online(msg["query"])
        connection.send_result(msg["id"], {"results": results})
    except RecipeError as err:
        connection.send_error(msg["id"], "recipe_error", str(err))


@websocket_api.websocket_command({vol.Required("type"): "grocery_saver/recipes/online_recipe",
                                  vol.Required("online_id"): str})
@websocket_api.async_response
async def ws_online_recipe(hass, connection, msg):
    try:
        connection.send_result(msg["id"], await get_book(hass).async_online_recipe(msg["online_id"]))
    except RecipeError as err:
        connection.send_error(msg["id"], "recipe_error", str(err))


@websocket_api.websocket_command({vol.Required("type"): "grocery_saver/recipes/import_url", vol.Required("url"): str})
@websocket_api.async_response
async def ws_import_url(hass, connection, msg):
    try:
        connection.send_result(msg["id"], await get_book(hass).async_import_url(msg["url"]))
    except RecipeError as err:
        connection.send_error(msg["id"], "recipe_error", str(err))


@websocket_api.websocket_command({vol.Required("type"): "grocery_saver/recipes/shopping_preview",
                                  vol.Required("recipe"): dict, vol.Optional("servings"): vol.Any(None, int),
                                  vol.Optional("have"): [str]})
@callback
def ws_shopping_preview(hass, connection, msg):
    _ws(hass, connection, msg,
        lambda: {"items": get_book(hass).shopping_preview(msg["recipe"], msg.get("servings"), msg.get("have"))})


@websocket_api.websocket_command({vol.Required("type"): "grocery_saver/recipes/what_can_i_make",
                                  vol.Required("have"): [str], vol.Optional("category"): vol.Any(None, str),
                                  vol.Optional("online", default=True): bool,
                                  vol.Optional("basics", default=True): bool,
                                  vol.Optional("gluten_free", default=False): bool})
@websocket_api.async_response
async def ws_what_can_i_make(hass, connection, msg):
    try:
        connection.send_result(msg["id"], await get_book(hass).async_what_can_i_make(
            msg["have"], msg.get("category"), msg["online"], msg["basics"], msg["gluten_free"]))
    except RecipeError as err:
        connection.send_error(msg["id"], "recipe_error", str(err))


@websocket_api.websocket_command({vol.Required("type"): "grocery_saver/recipes/add_to_list",
                                  vol.Required("items"): [str], vol.Optional("recipe_name", default=""): str})
@websocket_api.async_response
async def ws_add_to_list(hass, connection, msg):
    try:
        result = await add_to_shopping_list(hass, msg["items"], msg["recipe_name"])
        connection.send_result(msg["id"], result)
    except HomeAssistantError as err:
        connection.send_error(msg["id"], "add_failed", str(err))


# ------------------------------------------------------------ extras

from . import recipe_extras as X  # noqa: E402


def _coord_or_none(hass: HomeAssistant):
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    return entries[0].runtime_data if entries else None


@websocket_api.websocket_command({vol.Required("type"): "grocery_saver/recipes/plan",
                                  vol.Required("start"): str, vol.Optional("days", default=7): vol.All(int, vol.Range(1, 35))})
@callback
def ws_plan(hass, connection, msg):
    def _do():
        book = get_book(hass)
        coord = _coord_or_none(hass)
        return {"days": X.plan_range(book, msg["start"], msg["days"]), "budget": book.budget,
                "grocery_budget": getattr(coord, "weekly_budget", 0) or 0}
    _ws(hass, connection, msg, _do)


@websocket_api.websocket_command({vol.Required("type"): "grocery_saver/recipes/plan_budget",
                                  vol.Required("start"): str, vol.Required("budget"): vol.Coerce(float),
                                  vol.Required("people"): vol.All(vol.Coerce(int), vol.Range(1, 20)),
                                  vol.Optional("days", default=7): vol.All(int, vol.Range(1, 14)),
                                  vol.Optional("meals", default="dinner"): vol.In(list(X.BUDGET_MEALS)),
                                  vol.Optional("keep", default=True): bool,
                                  vol.Optional("avoid", default=[]): [str],
                                  vol.Optional("gluten_free", default=False): bool})
@websocket_api.async_response
async def ws_plan_budget(hass, connection, msg):
    try:
        res = await X.plan_budget(get_book(hass), _coord_or_none(hass), msg["start"], msg["budget"], msg["people"],
                                  msg["days"], msg["meals"], msg["keep"], avoid=msg["avoid"],
                                  gluten_free=msg["gluten_free"])
        connection.send_result(msg["id"], res)
    except RecipeError as err:
        connection.send_error(msg["id"], "recipe_error", str(err))


@websocket_api.websocket_command({vol.Required("type"): "grocery_saver/recipes/gluten_free_starters"})
@websocket_api.async_response
async def ws_gluten_free_starters(hass, connection, msg):
    try:
        connection.send_result(msg["id"], await X.add_gluten_free_starters(get_book(hass)))
    except RecipeError as err:
        connection.send_error(msg["id"], "recipe_error", str(err))


@websocket_api.websocket_command({vol.Required("type"): "grocery_saver/recipes/plan_set",
                                  vol.Required("date"): str, vol.Required("meal"): str,
                                  vol.Optional("recipe_id"): vol.Any(None, str),
                                  vol.Optional("servings"): vol.Any(None, int), vol.Optional("note"): vol.Any(None, str),
                                  vol.Optional("takeaway_id"): vol.Any(None, str)})
@callback
def ws_plan_set(hass, connection, msg):
    def _do():
        X.plan_set(get_book(hass), msg["date"], msg["meal"], msg.get("recipe_id"), msg.get("servings"), msg.get("note"),
                   msg.get("takeaway_id"))
        return {"ok": True}
    _ws(hass, connection, msg, _do)


@websocket_api.websocket_command({vol.Required("type"): "grocery_saver/recipes/takeaway"})
@callback
def ws_takeaway(hass, connection, msg):
    _ws(hass, connection, msg, lambda: {"places": X.takeaway_places(get_book(hass))})


@websocket_api.websocket_command({vol.Required("type"): "grocery_saver/recipes/takeaway_save",
                                  vol.Required("name"): str, vol.Optional("kind"): vol.Any(None, str),
                                  vol.Optional("url"): vol.Any(None, str), vol.Optional("place_id"): vol.Any(None, str)})
@callback
def ws_takeaway_save(hass, connection, msg):
    def _do():
        book = get_book(hass)
        place = X.takeaway_save(book, msg["name"], msg.get("kind"), msg.get("url"), msg.get("place_id"))
        return {"place": place, "places": X.takeaway_places(book)}
    _ws(hass, connection, msg, _do)


@websocket_api.websocket_command({vol.Required("type"): "grocery_saver/recipes/takeaway_delete",
                                  vol.Required("place_id"): str})
@callback
def ws_takeaway_delete(hass, connection, msg):
    def _do():
        book = get_book(hass)
        X.takeaway_delete(book, msg["place_id"])
        return {"places": X.takeaway_places(book)}
    _ws(hass, connection, msg, _do)


@websocket_api.websocket_command({vol.Required("type"): "grocery_saver/recipes/plan_fill",
                                  vol.Required("start"): str, vol.Optional("days", default=7): int,
                                  vol.Optional("meal", default="Dinner"): str,
                                  vol.Optional("gluten_free", default=False): bool})
@callback
def ws_plan_fill(hass, connection, msg):
    _ws(hass, connection, msg, lambda: {"filled": X.plan_fill(get_book(hass), msg["start"], msg["days"], msg["meal"].title(),
                                                              gluten_free=msg["gluten_free"])})


@websocket_api.websocket_command({vol.Required("type"): "grocery_saver/recipes/plan_shopping",
                                  vol.Required("start"): str, vol.Optional("days", default=7): int})
@callback
def ws_plan_shopping(hass, connection, msg):
    _ws(hass, connection, msg, lambda: {"items": X.plan_shopping(get_book(hass), msg["start"], msg["days"])})


@websocket_api.websocket_command({vol.Required("type"): "grocery_saver/recipes/surprise",
                                  vol.Optional("category"): vol.Any(None, str),
                                  vol.Optional("gluten_free", default=False): bool})
@callback
def ws_surprise(hass, connection, msg):
    from .recipes import _category_filter

    def _do():
        pick = X.surprise(get_book(hass), _category_filter(msg.get("category")), gluten_free=msg["gluten_free"])
        if not pick:
            raise RecipeError("No gluten-free recipes to pick from yet" if msg["gluten_free"]
                              else "No saved recipes to pick from yet")
        return pick
    _ws(hass, connection, msg, _do)


@websocket_api.websocket_command({vol.Required("type"): "grocery_saver/recipes/cooked", vol.Required("recipe_id"): str,
                                  vol.Optional("rating"): vol.Any(None, vol.All(int, vol.Range(1, 5))),
                                  vol.Optional("note"): vol.Any(None, str)})
@callback
def ws_cooked(hass, connection, msg):
    _ws(hass, connection, msg, lambda: X.cooked(get_book(hass), msg["recipe_id"], msg.get("rating"), msg.get("note")))


@websocket_api.websocket_command({vol.Required("type"): "grocery_saver/recipes/rate", vol.Required("recipe_id"): str,
                                  vol.Required("rating"): vol.All(int, vol.Range(0, 5))})
@callback
def ws_rate(hass, connection, msg):
    _ws(hass, connection, msg, lambda: X.rate(get_book(hass), msg["recipe_id"], msg["rating"]))


@websocket_api.websocket_command({vol.Required("type"): "grocery_saver/recipes/recently_bought",
                                  vol.Optional("days", default=14): vol.All(int, vol.Range(1, 90))})
@callback
def ws_recently_bought(hass, connection, msg):
    _ws(hass, connection, msg, lambda: {"items": X.recently_bought(_coord_or_none(hass), msg["days"])})


@websocket_api.websocket_command({vol.Required("type"): "grocery_saver/recipes/cost", vol.Required("recipe"): dict,
                                  vol.Optional("servings"): vol.Any(None, int)})
@websocket_api.async_response
async def ws_cost(hass, connection, msg):
    try:
        connection.send_result(msg["id"], await X.estimate_cost(get_book(hass), _coord_or_none(hass), msg["recipe"],
                                                                msg.get("servings")))
    except RecipeError as err:
        connection.send_error(msg["id"], "recipe_error", str(err))


@websocket_api.websocket_command({vol.Required("type"): "grocery_saver/recipes/scan", vol.Required("image"): str})
@websocket_api.async_response
async def ws_scan(hass, connection, msg):
    try:
        connection.send_result(msg["id"], await X.scan_photo(hass, msg["image"]))
    except RecipeError as err:
        connection.send_error(msg["id"], "recipe_error", str(err))


@websocket_api.websocket_command({vol.Required("type"): "grocery_saver/recipes/parse_text", vol.Required("text"): str})
@callback
def ws_parse_text(hass, connection, msg):
    _ws(hass, connection, msg, lambda: X.parse_pasted_text(msg["text"]))


@websocket_api.websocket_command({vol.Required("type"): "grocery_saver/recipes/photo", vol.Required("image"): str})
@websocket_api.async_response
async def ws_photo(hass, connection, msg):
    try:
        connection.send_result(msg["id"], await X.save_dish_photo(hass, msg["image"]))
    except RecipeError as err:
        connection.send_error(msg["id"], "recipe_error", str(err))


# -------------------------------------------------------------- services


def _register_services(hass: HomeAssistant) -> None:
    book = get_book(hass)

    async def _import(call: ServiceCall) -> ServiceResponse:
        try:
            recipe = await book.async_import_url(call.data["url"])
        except RecipeError as err:
            raise ServiceValidationError(str(err)) from err
        if call.data.get("family"):
            recipe["family"] = True
        if recipe.get("saved_id"):
            return {"recipe": book.get(recipe["saved_id"]), "already_saved": True}
        return {"recipe": book.save(recipe), "already_saved": False}

    async def _to_list(call: ServiceCall) -> ServiceResponse:
        try:
            recipe = book.get(call.data["recipe"])
        except RecipeError as err:
            raise ServiceValidationError(str(err)) from err
        rows = book.shopping_preview(recipe, call.data.get("servings"))
        items = [r["item"] for r in rows if r["include"] or call.data.get("include_pantry")]
        result = await add_to_shopping_list(hass, items, recipe["name"])
        return {**result, "items": items}

    async def _search(call: ServiceCall) -> ServiceResponse:
        try:
            results = await book.async_search_online(call.data["query"])
        except RecipeError as err:
            raise ServiceValidationError(str(err)) from err
        return {"results": [{k: r.get(k) for k in ("online_id", "name", "image", "tags", "saved")} for r in results]}

    async def _save_online(call: ServiceCall) -> ServiceResponse:
        try:
            recipe = await book.async_online_recipe(call.data["online_id"])
        except RecipeError as err:
            raise ServiceValidationError(str(err)) from err
        return {"recipe": book.save(recipe)}

    async def _what(call: ServiceCall) -> ServiceResponse:
        have = call.data["have"]
        if isinstance(have, str):
            have = re.split(r"[,\n]", have)
        try:
            res = await book.async_what_can_i_make(have, call.data.get("category"), call.data["online"],
                                                   gluten_free=call.data["gluten_free"])
        except RecipeError as err:
            raise ServiceValidationError(str(err)) from err
        return res

    async def _plan_to_list(call: ServiceCall) -> ServiceResponse:
        from homeassistant.util import dt as dt_util

        start = call.data.get("start") or dt_util.now().date().isoformat()
        try:
            rows = X.plan_shopping(book, str(start), call.data["days"])
        except RecipeError as err:
            raise ServiceValidationError(str(err)) from err
        items = [r["item"] for r in rows if r["include"]]
        return {**await add_to_shopping_list(hass, items, "Meal plan"), "items": items}

    async def _plan_budget(call: ServiceCall) -> ServiceResponse:
        from homeassistant.util import dt as dt_util

        today = dt_util.now().date()
        start = call.data.get("start") or (today - timedelta(days=today.weekday())).isoformat()
        try:
            return await X.plan_budget(book, _coord_or_none(hass), str(start), call.data["budget"], call.data["people"],
                                       call.data["days"], call.data["meals"], call.data["keep"],
                                       gluten_free=call.data["gluten_free"])
        except RecipeError as err:
            raise ServiceValidationError(str(err)) from err

    hass.services.async_register(
        DOMAIN, "meal_plan_budget", _plan_budget,
        schema=vol.Schema({vol.Required("budget"): vol.All(vol.Coerce(float), vol.Range(min=1)),
                           vol.Required("people"): vol.All(vol.Coerce(int), vol.Range(min=1, max=20)),
                           vol.Optional("start"): cv.string,
                           vol.Optional("days", default=7): vol.All(vol.Coerce(int), vol.Range(min=1, max=14)),
                           vol.Optional("meals", default="dinner"): vol.In(list(X.BUDGET_MEALS)),
                           vol.Optional("keep", default=True): cv.boolean,
                           vol.Optional("gluten_free", default=False): cv.boolean}),
        supports_response=SupportsResponse.OPTIONAL)
    hass.services.async_register(
        DOMAIN, "meal_plan_to_shopping_list", _plan_to_list,
        schema=vol.Schema({vol.Optional("start"): cv.string,
                           vol.Optional("days", default=7): vol.All(vol.Coerce(int), vol.Range(min=1, max=35))}),
        supports_response=SupportsResponse.OPTIONAL)
    hass.services.async_register(
        DOMAIN, "what_can_i_make", _what,
        schema=vol.Schema({vol.Required("have"): vol.Any(cv.string, [cv.string]),
                           vol.Optional("category"): cv.string,
                           vol.Optional("online", default=True): cv.boolean,
                           vol.Optional("gluten_free", default=False): cv.boolean}),
        supports_response=SupportsResponse.ONLY)
    hass.services.async_register(
        DOMAIN, "recipe_import", _import,
        schema=vol.Schema({vol.Required("url"): cv.url, vol.Optional("family", default=False): cv.boolean}),
        supports_response=SupportsResponse.OPTIONAL)
    hass.services.async_register(
        DOMAIN, "recipe_to_shopping_list", _to_list,
        schema=vol.Schema({vol.Required("recipe"): cv.string,
                           vol.Optional("servings"): vol.All(vol.Coerce(int), vol.Range(min=1, max=100)),
                           vol.Optional("include_pantry", default=False): cv.boolean}),
        supports_response=SupportsResponse.OPTIONAL)
    hass.services.async_register(
        DOMAIN, "recipe_search", _search, schema=vol.Schema({vol.Required("query"): cv.string}),
        supports_response=SupportsResponse.ONLY)
    hass.services.async_register(
        DOMAIN, "recipe_save_online", _save_online, schema=vol.Schema({vol.Required("online_id"): cv.string}),
        supports_response=SupportsResponse.OPTIONAL)


async def _register_card(hass: HomeAssistant) -> None:
    """Serve the recipes card and load it on every dashboard."""
    if "frontend" not in hass.config.components or getattr(hass, "http", None) is None:
        return
    from homeassistant.components.frontend import add_extra_js_url
    from homeassistant.components.http import StaticPathConfig

    photos = Path(hass.config.path(X.PHOTO_DIR))
    await hass.async_add_executor_job(lambda: photos.mkdir(parents=True, exist_ok=True))
    await hass.http.async_register_static_paths([StaticPathConfig(CARD_URL, str(CARD_FILE), False),
                                                 StaticPathConfig(X.PHOTO_URL, str(photos), True)])
    version = await hass.async_add_executor_job(lambda: int(CARD_FILE.stat().st_mtime))
    add_extra_js_url(hass, f"{CARD_URL}?v={version}")


async def async_setup_recipes(hass: HomeAssistant) -> None:
    book = RecipeBook(hass)
    await book.async_load()
    hass.data[DATA_BOOK] = book
    for cmd in (ws_list, ws_get, ws_save, ws_delete, ws_favourite, ws_gluten_free, ws_search_online, ws_online_recipe,
                ws_import_url, ws_gluten_free_starters, ws_shopping_preview, ws_add_to_list, ws_what_can_i_make, ws_plan, ws_plan_budget, ws_plan_set, ws_takeaway, ws_takeaway_save, ws_takeaway_delete,
                ws_plan_fill, ws_plan_shopping, ws_surprise, ws_cooked, ws_rate, ws_recently_bought, ws_cost, ws_scan,
                ws_photo, ws_parse_text):
        websocket_api.async_register_command(hass, cmd)
    _register_services(hass)
    try:
        await _register_card(hass)
    except Exception:  # noqa: BLE001 - recipes still work from services without the card
        _LOGGER.exception("Couldn't register the recipes card")
