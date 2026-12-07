"""Coordinator: reads the shopping list, prices it, keeps a cache."""

from __future__ import annotations

import asyncio
from datetime import timedelta
import logging
import time
from typing import Any

import aiohttp

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .compare import (
    ListItem,
    Product,
    build_basket,
    list_name_for,
    parse_item,
    pick_product,
    price_verdict,
    prune_history,
    rank_search,
    record_price,
)
from .const import (
    CONF_CACHE_HOURS,
    CONF_STORES,
    CONF_TODO_ENTITY,
    CONF_UPDATE_MINUTES,
    DEFAULT_CACHE_HOURS,
    DEFAULT_STORES,
    DEFAULT_TODO_ENTITY,
    DEFAULT_UPDATE_MINUTES,
    DOMAIN,
    STORAGE_VERSION,
)
from .stores import CLIENTS, StoreClient, StoreError

_LOGGER = logging.getLogger(__name__)

# After this many failures in one run, stop asking that store until next run.
MAX_FAILS_PER_RUN = 3
# When a store refuses us (bot check), leave it alone for this long.
BLOCKED_PAUSE_SECONDS = 6 * 3600


class GrocerySaverCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Fetch prices for every item on the shopping list."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        opts = {**entry.data, **entry.options}
        self.todo_entity: str = opts.get(CONF_TODO_ENTITY, DEFAULT_TODO_ENTITY)
        self.stores: list[str] = [s for s in opts.get(CONF_STORES, DEFAULT_STORES) if s in CLIENTS]
        self.cache_seconds = float(opts.get(CONF_CACHE_HOURS, DEFAULT_CACHE_HOURS)) * 3600
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(minutes=int(opts.get(CONF_UPDATE_MINUTES, DEFAULT_UPDATE_MINUTES))),
        )
        session = async_create_clientsession(hass, cookie_jar=aiohttp.CookieJar())
        self.clients: dict[str, StoreClient] = {s: CLIENTS[s](session) for s in self.stores}
        self._store = Store[dict[str, Any]](hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}.cache")
        # cache[store][query_lower] = {"t": epoch, "products": [dict, ...]}
        self._cache: dict[str, dict[str, dict[str, Any]]] = {s: {} for s in self.stores}
        self.store_status: dict[str, dict[str, Any]] = {
            s: {"ok": None, "error": None, "last_ok": None, "paused_until": 0.0} for s in self.stores
        }
        self._unsub = None
        # pins[list item summary lower] = {store: product_id}
        self._pins: dict[str, dict[str, str]] = {}
        # history["store:id"] = {"name", "first", "last", "points": [[date, price, was], ...]}
        self._history: dict[str, Any] = {}
        # Product search (separate from the shopping list pricing)
        self.search_query: str = ""
        self.search_results: list[Product] = []
        self.search_state: str = "idle"  # idle | searching | done
        self.search_errors: list[str] = []
        self.search_verdicts: dict[str, dict[str, Any]] = {}

    async def async_search(self, query: str) -> list[Product]:
        """Search every store for a product and keep the merged results."""
        query = query.strip()
        self.search_query = query
        self.search_errors = []
        if not query:
            self.search_results = []
            self.search_state = "idle"
            self.async_update_listeners()
            return []
        self.search_state = "searching"
        self.async_update_listeners()
        now = time.time()
        names = [n for n in self.clients if now >= self.store_status[n]["paused_until"]]
        for n in self.clients:
            if n not in names:
                self.search_errors.append(f"{n}: paused after being blocked, trying again later")
        found = await asyncio.gather(*(self.clients[n].search(query) for n in names), return_exceptions=True)
        per_store: dict[str, list[Product]] = {}
        for name, res in zip(names, found):
            if isinstance(res, Exception):
                if str(res) not in self.search_errors:
                    self.search_errors.append(str(res))
                if "bot check" in str(res) or "HTTP 403" in str(res) or "HTTP 429" in str(res):
                    self.store_status[name]["paused_until"] = time.time() + BLOCKED_PAUSE_SECONDS
                continue
            per_store[name] = res
            # Searching also warms the price cache for that exact term.
            self._cache[name][query.lower()] = {"t": time.time(), "products": [p.as_dict() for p in res]}
        if query != self.search_query:  # a newer search started meanwhile
            return self.search_results
        self.search_results = rank_search(query, per_store)
        today = dt_util.now().date().isoformat()
        for p in self.search_results:
            record_price(self._history, p, today)
        self.search_verdicts = {f"{p.store}:{p.product_id}": price_verdict(self._history, p, today)
                                for p in self.search_results}
        self._save()
        self.search_state = "done"
        self.async_update_listeners()
        return self.search_results

    async def async_add_search_result(self, index: int, qty: int = 1) -> str:
        """Add search result number `index` (0-based) to the shopping list."""
        if not 0 <= index < len(self.search_results):
            raise ValueError(f"No search result {index + 1}")
        product = self.search_results[index]
        summary = list_name_for(product)
        if qty > 1:
            summary = f"{qty} x {summary}"
        # Remember the exact product for that store. Kept here, not in the item's
        # description, because HA's built-in shopping list has no descriptions.
        self._pins.setdefault(summary.lower(), {})[product.store] = product.product_id
        self._save()
        await self.hass.services.async_call(
            "todo", "add_item", {"entity_id": self.todo_entity, "item": summary}, blocking=True
        )
        return summary

    def _save(self) -> None:
        self._store.async_delay_save(lambda: {**self._cache, "_pins": self._pins, "_history": self._history}, 30)

    async def async_load(self) -> None:
        saved = await self._store.async_load() or {}
        for s in self.stores:
            self._cache[s] = saved.get(s, {})
        self._pins = saved.get("_pins", {})
        self._history = saved.get("_history", {})

    @callback
    def async_start_listening(self) -> None:
        @callback
        def _list_changed(event: Event) -> None:
            self.hass.async_create_task(self.async_request_refresh())

        self._unsub = async_track_state_change_event(self.hass, [self.todo_entity], _list_changed)

    @callback
    def async_stop_listening(self) -> None:
        if self._unsub:
            self._unsub()
            self._unsub = None

    def clear_cache(self) -> None:
        self._cache = {s: {} for s in self.stores}

    async def _read_list(self) -> list[ListItem]:
        if self.hass.states.get(self.todo_entity) is None:
            raise UpdateFailed(f"{self.todo_entity} not found")
        resp = await self.hass.services.async_call(
            "todo",
            "get_items",
            {"entity_id": self.todo_entity, "status": ["needs_action"]},
            blocking=True,
            return_response=True,
        )
        raw = (resp or {}).get(self.todo_entity, {}).get("items", [])
        items: list[ListItem] = []
        seen: set[str] = set()
        for it in raw:
            summary = (it.get("summary") or "").strip()
            if not summary or summary.lower() in seen:
                continue
            seen.add(summary.lower())
            item = parse_item(summary, it.get("description"), it.get("uid"))
            for store, pid in self._pins.get(summary.lower(), {}).items():
                item.pins.setdefault(store, pid)
            items.append(item)
        # Forget pins for items no longer on the list
        self._pins = {k: v for k, v in self._pins.items() if k in seen}
        return items

    async def _products(self, store: str, query: str, fails: dict[str, int]) -> list[Product] | None:
        key = query.lower()
        hit = self._cache[store].get(key)
        now = time.time()
        if hit and now - hit["t"] < self.cache_seconds:
            return [Product(**p) for p in hit["products"]]
        status = self.store_status[store]
        if fails[store] >= MAX_FAILS_PER_RUN or now < status["paused_until"]:
            return [Product(**p) for p in hit["products"]] if hit else None
        try:
            products = await self.clients[store].search(query)
        except StoreError as err:
            fails[store] += 1
            status.update(ok=False, error=str(err))
            if "bot check" in str(err) or "HTTP 403" in str(err) or "HTTP 429" in str(err):
                status["paused_until"] = now + BLOCKED_PAUSE_SECONDS
            _LOGGER.debug("Search failed: %s", err)
            # Fall back to stale prices rather than nothing.
            return [Product(**p) for p in hit["products"]] if hit else None
        self.store_status[store].update(ok=True, error=None, last_ok=now)
        self._cache[store][key] = {"t": now, "products": [p.as_dict() for p in products]}
        return products

    async def _async_update_data(self) -> dict[str, Any]:
        items = await self._read_list()
        fails = {s: 0 for s in self.stores}
        matches: dict[str, dict[str, Product | None]] = {}
        for item in items:
            # Stores are searched in parallel; each store paces its own requests.
            found = await asyncio.gather(*(self._products(s, item.query, fails) for s in self.stores))
            matches[item.raw] = {
                s: pick_product(item, products or [], s) for s, products in zip(self.stores, found)
            }

        today = dt_util.now().date().isoformat()
        verdicts: dict[str, dict[str, Any]] = {}
        for per in matches.values():
            for p in per.values():
                if p is not None:
                    record_price(self._history, p, today)
                    verdicts[f"{p.store}:{p.product_id}"] = price_verdict(self._history, p, today)
        prune_history(self._history, (dt_util.now().date() - timedelta(days=200)).isoformat())

        # Drop cache entries for things no longer on the list and long expired.
        cutoff = time.time() - max(self.cache_seconds, 86400) * 7
        for store in self.stores:
            self._cache[store] = {k: v for k, v in self._cache[store].items() if v["t"] > cutoff}
        self._save()

        if items and all(s["ok"] is False for s in self.store_status.values()) and not any(
            m for per in matches.values() for m in per.values()
        ):
            raise UpdateFailed(
                "Every store failed: " + "; ".join(f"{s}: {v['error']}" for s, v in self.store_status.items())
            )

        basket = build_basket(items, matches, self.stores, verdicts)
        basket["store_status"] = {
            s: {"ok": v["ok"], "error": v["error"],
                "paused_until": dt_util.utc_from_timestamp(v["paused_until"]).isoformat() if v["paused_until"] > time.time() else None}
            for s, v in self.store_status.items()
        }
        return basket
