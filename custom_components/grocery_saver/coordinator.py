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

from .compare import ListItem, Product, build_basket, parse_item, pick_product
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
            s: {"ok": None, "error": None, "last_ok": None} for s in self.stores
        }
        self._unsub = None

    async def async_load(self) -> None:
        saved = await self._store.async_load() or {}
        for s in self.stores:
            self._cache[s] = saved.get(s, {})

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
            items.append(parse_item(summary, it.get("description"), it.get("uid")))
        return items

    async def _products(self, store: str, query: str, fails: dict[str, int]) -> list[Product] | None:
        key = query.lower()
        hit = self._cache[store].get(key)
        now = time.time()
        if hit and now - hit["t"] < self.cache_seconds:
            return [Product(**p) for p in hit["products"]]
        if fails[store] >= MAX_FAILS_PER_RUN:
            return [Product(**p) for p in hit["products"]] if hit else None
        try:
            products = await self.clients[store].search(query)
        except StoreError as err:
            fails[store] += 1
            self.store_status[store].update(ok=False, error=str(err))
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

        # Drop cache entries for things no longer on the list and long expired.
        cutoff = time.time() - max(self.cache_seconds, 86400) * 7
        for store in self.stores:
            self._cache[store] = {k: v for k, v in self._cache[store].items() if v["t"] > cutoff}
        self._store.async_delay_save(lambda: self._cache, 30)

        if items and all(s["ok"] is False for s in self.store_status.values()) and not any(
            m for per in matches.values() for m in per.values()
        ):
            raise UpdateFailed(
                "Every store failed: " + "; ".join(f"{s}: {v['error']}" for s, v in self.store_status.items())
            )

        basket = build_basket(items, matches, self.stores)
        basket["store_status"] = {
            s: {"ok": v["ok"], "error": v["error"]} for s, v in self.store_status.items()
        }
        return basket
