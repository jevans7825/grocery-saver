"""Coordinator: reads the shopping list, prices it, keeps a cache."""

from __future__ import annotations

import asyncio
import uuid
from datetime import timedelta
import logging
import time
from typing import Any
from urllib.parse import quote

import aiohttp

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.helpers import entity_registry as er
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
from . import shopping
from .compare import STORE_NAMES
from .const import (
    CONF_CACHE_HOURS,
    CONF_NOTIFY,
    CONF_STORES,
    CONF_TODO_ENTITY,
    CONF_UPDATE_MINUTES,
    DEFAULT_CACHE_HOURS,
    DEFAULT_STORES,
    CONF_IGA_STORE,
    DEFAULT_TODO_ENTITY,
    DEFAULT_UPDATE_MINUTES,
    DOMAIN,
    STORAGE_VERSION,
    WOOLWORTHS_BROWSE_SEARCH,
)
from .lists import MAIN, MAIN_NAME, ListBook, personal_name
from .stores import CLIENTS, StoreClient, StoreError

_LOGGER = logging.getLogger(__name__)

# After this many failures in one run, stop asking that store until next run.
MAX_FAILS_PER_RUN = 3
# When a store refuses us (bot check), leave it alone for this long.
BLOCKED_PAUSE_SECONDS = 6 * 3600
RETRY_MISSING_SECONDS = 15 * 60


class GrocerySaverCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Fetch prices for every item on the shopping list."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        opts = {**entry.data, **entry.options}
        self.main_entity: str = opts.get(CONF_TODO_ENTITY, DEFAULT_TODO_ENTITY)
        self.active_list = MAIN  # MAIN or an extra list's id
        self.book = ListBook(hass, entry.entry_id)
        self.stores: list[str] = [s for s in opts.get(CONF_STORES, DEFAULT_STORES) if s in CLIENTS]
        self.cache_seconds = float(opts.get(CONF_CACHE_HOURS, DEFAULT_CACHE_HOURS)) * 3600
        self.notify_service: str = (opts.get(CONF_NOTIFY) or "").strip()
        self._notified: list[str] = []
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(minutes=int(opts.get(CONF_UPDATE_MINUTES, DEFAULT_UPDATE_MINUTES))),
        )
        session = async_create_clientsession(hass, cookie_jar=aiohttp.CookieJar())
        self.clients: dict[str, StoreClient] = {
            s: (CLIENTS[s](session, opts.get(CONF_IGA_STORE)) if s == "iga" else CLIENTS[s](session)) for s in self.stores
        }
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
        # Watch list: regular items priced quietly overnight
        self.watch: list[dict[str, str]] = []  # {"uid", "summary"}
        self.watch_result: dict[str, Any] = {}
        self.watch_running = False
        self._watch_listeners: list[Any] = []
        # Woolworths prices typed in by hand: query lower -> {"price", "t"}
        self.manual_prices: dict[str, dict[str, float]] = {}
        # (store, query lower) -> when the shop card last tried to price it
        self.price_tried: dict[tuple[str, str], float] = {}
        # "Fix a match"
        self.list_items: list[ListItem] = []
        self.fix_item: str | None = None  # raw summary being fixed
        self.fix_candidates: list[dict[str, Any]] = []
        self.fix_loading = False
        # Product search (separate from the shopping list pricing)
        self.search_query: str = ""
        self.search_results: list[Product] = []
        self.search_state: str = "idle"  # idle | searching | done
        self.search_errors: list[str] = []
        self.search_verdicts: dict[str, dict[str, Any]] = {}
        # Shopping list view (aisles, quantities, buy again)
        self.meta: dict[str, dict[str, Any]] = {}  # query lower -> {"aisle", "note"}
        self.bought: dict[str, Any] = {}  # query lower -> {"name", "count", "last"}
        self._done_seen: set[str] = set()
        self._done_seeded = False
        self.list_order = "aisle"  # aisle | store
        self.list_rows: list[dict[str, Any]] = []
        self.list_done = 0
        self.last_ticked: dict[str, str] | None = None
        self.edit_uid: str | None = None
        self._list_listeners: list[Any] = []
        self._list_lock = asyncio.Lock()
        self.receipts: Any = None  # ReceiptBook, set in async_setup_entry
        self.weekly_budget: float = 0.0
        self.watch_sort = "deals"  # deals | name | price | store
        self.shop_at = ""  # "" = any store, else "Aldi" / "Woolworths" / "Coles"
        self.shop_rows: list[dict[str, Any]] = []
        self.shop_elsewhere: list[dict[str, Any]] = []
        self.budget_alerted: list[str] = []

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
                if "bot check" in str(res) or "HTTP 403" in str(res) or "HTTP 429" in str(res) or "HTTP 503" in str(res):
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

    def _pin(self, summary: str, store: str | None, product_id: str | None) -> None:
        if store and product_id:
            self._pins.setdefault(summary.lower(), {})[store] = str(product_id)

    async def async_add_item(
        self, item: str, qty: int = 1, store: str | None = None, product_id: str | None = None
    ) -> str:
        """Add an item to the shopping list, optionally locked to one store's product."""
        summary = shopping.with_qty(item.strip(), qty)
        # Remember the exact product. Kept here, not in the item's description,
        # because HA's built-in shopping list has no descriptions.
        self._pin(parse_item(summary).query, store, product_id)
        res = await self.async_add_items([summary])
        return (res["added"] or res["merged"] or [summary])[0]

    async def async_add_search_result(self, index: int, qty: int = 1, target: str = "list") -> str:
        """Add search result number `index` (0-based) to the shopping list or watch list."""
        if not 0 <= index < len(self.search_results):
            raise ValueError(f"No search result {index + 1}")
        product = self.search_results[index]
        name = list_name_for(product)
        if target == "watch":
            self.watch_add(name, product.store, product.product_id)
            return name
        return await self.async_add_item(name, qty, product.store, product.product_id)

    # ---------------- watch list ----------------

    def add_watch_listener(self, cb) -> Any:
        self._watch_listeners.append(cb)
        return lambda: self._watch_listeners.remove(cb)

    def _watch_changed(self) -> None:
        for cb in list(self._watch_listeners):
            cb()
        self._save()

    def watch_add(self, summary: str, store: str | None = None, product_id: str | None = None,
                  price_now: bool = True) -> bool:
        summary = parse_item(summary).query  # quantities don't matter on a watch list
        if not summary or any(w["summary"].lower() == summary.lower() for w in self.watch):
            self._pin(summary, store, product_id)
            return False
        self.watch.append({"uid": uuid.uuid4().hex, "summary": summary})
        self._pin(summary, store, product_id)
        self._watch_changed()
        # Price the new item soon, without waiting for the night run.
        if price_now:
            self.hass.async_create_task(self.async_price_watch(only=[summary.lower()]))
        return True

    def watch_remove(self, uids: list[str]) -> None:
        self.watch = [w for w in self.watch if w["uid"] not in uids]
        self.watch_result["rows"] = [
            r for r in self.watch_result.get("rows", []) if r["item"].lower() in {w["summary"].lower() for w in self.watch}
        ]
        self._recount_watch()
        self._watch_changed()

    def watch_rename(self, uid: str, summary: str) -> None:
        for w in self.watch:
            if w["uid"] == uid and summary.strip():
                w["summary"] = summary.strip()
        self._watch_changed()
        self.hass.async_create_task(self.async_price_watch(only=[summary.strip().lower()]))

    async def async_watch_from_list(self) -> int:
        items = await self._read_list()
        added = 0
        for it in items:
            pins = self._pins.get(it.raw.lower(), {})
            store, pid = next(iter(pins.items()), (None, None))
            if self.watch_add(it.query, store, pid):
                added += 1
        return added

    def history_items(self) -> list[str]:
        """Things we can show price history for: the shopping list, then the watch list."""
        names: list[str] = []
        seen: set[str] = set()
        rows = [r["item"] for r in (self.data or {}).get("rows", [])]
        rows += [r["item"] for r in self.watch_result.get("rows", [])]
        for n in rows:
            if n.lower() not in seen:
                seen.add(n.lower())
                names.append(n)
        return names

    def price_history(self, item: str) -> dict[str, Any]:
        """Each store's price over time for one list or watch item, with when-to-buy advice."""
        from .compare import buy_advice

        key = parse_item(item).query.lower()
        ids: dict[str, str] = {}
        for r in (self.data or {}).get("rows", []):
            if r["item"].lower() == key:
                ids.update({s: str(p["id"]) for s, p in r.get("prices", {}).items() if p.get("id")})
        for r in self.watch_result.get("rows", []):
            if r["item"].lower() == key:
                for s, p in r.get("prices", {}).items():
                    if p.get("product_id"):
                        ids.setdefault(s, str(p["product_id"]))
        today = dt_util.now().date().isoformat()
        stores = []
        for s in self.stores:
            h = self._history.get(f"{s}:{ids.get(s)}") if s in ids else None
            if not h:
                continue
            stores.append({"store": STORE_NAMES.get(s, s), "key": s, "name": h.get("name"),
                           "points": h["points"], **buy_advice(h, s, today)})
        best = min(stores, key=lambda x: x["now"]) if stores else None
        return {"item": item, "today": today, "stores": stores,
                "best": {"store": best["store"], "now": best["now"], "advice": best["advice"]} if best else None}

    def watch_view(self) -> list[dict[str, Any]]:
        """Watch list rows for the dashboard: deals first, then by name, not-found last."""
        rows = {r["item"].lower(): r for r in self.watch_result.get("rows", [])}
        paid = self.receipts.last_paid() if self.receipts is not None else {}
        out = []
        for w in self.watch:
            r = rows.get(parse_item(w["summary"]).query.lower())
            best = (r or {}).get("best")
            deal = (r or {}).get("deal")
            show = deal or best
            out.append({
                "uid": w["uid"], "item": w["summary"],
                "status": "checking" if r is None else ("priced" if best else "not_found"),
                "store": STORE_NAMES.get(show["store"], show["store"]) if show else None,
                "store_key": show["store"] if show else None,
                "price": show["price"] if show else None, "unit": show.get("unit") if show else None,
                "name": show["name"] if show else None, "image": show.get("image") if show else None,
                "product_id": show.get("product_id") if show else None,
                "similar": bool(show and (show.get("similar") or show.get("size_note"))),
                "size_note": show.get("size_note") if show else None,
                "verdict": deal["verdict"] if deal else (show or {}).get("verdict"),
                "usual": (deal or {}).get("usual"), "saving": (deal or {}).get("saving"),
                "reason": (deal or {}).get("reason"),
                "prices": {s: round(e["price"], 2) for s, e in ((r or {}).get("prices") or {}).items()},
                "paid": paid.get(parse_item(w["summary"]).query.lower()),
                "saved": self.saved_price(parse_item(w["summary"]).query),
            })
        rank = {"great": 0, "good": 1}
        order = getattr(self, "watch_sort", "deals")
        if order == "name":
            out.sort(key=lambda x: x["item"].lower())
        elif order == "price":
            out.sort(key=lambda x: (x["price"] is None, x["price"] or 0, x["item"].lower()))
        elif order == "store":
            stores = {s: i for i, s in enumerate(self.stores)}
            out.sort(key=lambda x: (stores.get(x["store_key"], 99), x["item"].lower()))
        else:
            out.sort(key=lambda x: (rank.get(x["verdict"] if x.get("saving") is not None else "", 2),
                                    x["status"] != "priced", x["item"].lower()))
        return out

    async def async_set_watch_sort(self, order: str) -> None:
        self.watch_sort = order if order in ("deals", "name", "price", "store") else "deals"
        self._save()
        self._watch_changed()

    def _recount_watch(self) -> None:
        rows = self.watch_result.get("rows", [])
        self.watch_result["deals"] = sorted(
            [r["deal"] for r in rows if r.get("deal")], key=lambda d: (d["verdict"] != "great", -d.get("saving", 0))
        )
        self.watch_result["fake"] = [f for r in rows for f in r.get("fake", [])]
        self.watch_result["pending"] = [r["item"] for r in rows if r.get("pending")]

    async def _announce_deals(self) -> None:
        """Tell the user about deals that weren't there last night."""
        deals = self.watch_result.get("deals", [])
        keys = [f"{d['item']}|{d['store']}|{d['price']}" for d in deals]
        new = [d for d, k in zip(deals, keys) if k not in self._notified]
        self._notified = keys
        if not new:
            return
        self.hass.bus.async_fire(f"{DOMAIN}_new_deals", {"deals": new})
        if not self.notify_service:
            return
        names = STORE_NAMES
        lines = [
            f"{'🔥' if d['verdict'] == 'great' else '✅'} {d['item']}: ${d['price']:.2f} at {names.get(d['store'], d['store'])}"
            + (f" (usually ${d['usual']:.2f})" if d.get("usual") else "")
            for d in new[:8]
        ]
        if len(new) > 8:
            lines.append(f"…and {len(new) - 8} more")
        try:
            await self.hass.services.async_call(
                "notify",
                self.notify_service,
                {"title": f"🛒 {len(new)} grocery deal{'s' if len(new) != 1 else ''} on your regulars",
                 "message": "\n".join(lines),
                 "data": {"clickAction": "/dashboard-groceries/groceries", "url": "/dashboard-groceries/groceries",
                          "tag": "grocery_saver_deals"}},
                blocking=True,
            )
        except Exception as err:  # noqa: BLE001 - a broken notify target must not break pricing
            _LOGGER.warning("Couldn't send deal alert via notify.%s: %s", self.notify_service, err)

    async def async_price_watch(self, only: list[str] | None = None) -> None:
        """Price the watch list (or just `only` items) and work out genuine deals."""
        if self.watch_running and only is None:
            return
        if only is None:
            self.watch_running = True
            self._watch_changed()
        try:
            todo = [w for w in self.watch if only is None or w["summary"].lower() in only]
            fails = {s: 0 for s in self.stores}
            today = dt_util.now().date().isoformat()
            new_rows: dict[str, Any] = {}
            for w in todo:
                item = parse_item(w["summary"])
                for key in (w["summary"].lower(), item.query.lower()):
                    for store, pid in self._pins.get(key, {}).items():
                        item.pins.setdefault(store, pid)
                found = await asyncio.gather(*(self._products(s, item.query, fails) for s in self.stores))
                row: dict[str, Any] = {"item": item.query, "prices": {}, "fake": []}
                best = None
                for store, products in zip(self.stores, found):
                    p = self.match(item, products, store)
                    if p is None:
                        continue
                    record_price(self._history, p, today)
                    v = price_verdict(self._history, p, today)
                    entry = {"store": store, "name": p.name, "price": p.price, "was": p.was_price, "unit": p.unit_price,
                             "size_note": p.size_note, "similar": p.similar, "compare": p.compare_price,
                             "special": p.on_special, "url": p.url, "image": p.image, "product_id": p.product_id,
                             **{k: v[k] for k in ("verdict", "usual", "low", "reason") if k in v}}
                    row["prices"][store] = entry
                    if best is None or p.compare_price < best["compare"]:
                        best = entry
                    if v.get("verdict") == "not_a_deal":
                        row["fake"].append({"item": item.query, **entry})
                    if p.on_special and v.get("verdict") == "new":
                        row["pending"] = True
                good = [e for e in row["prices"].values() if e.get("verdict") in ("great", "good")]
                if good:
                    d = min(good, key=lambda e: e["price"])
                    row["deal"] = {"item": item.query, **d, "saving": round((d.get("usual") or d["price"]) - d["price"], 2)}
                row["best"] = best
                row["checked"] = dt_util.now().isoformat()
                new_rows[item.query.lower()] = row
            # Merge into the rows as they are NOW: several single-item checks can
            # run at once (adding items quickly), so don't overwrite each other.
            rows = {r["item"].lower(): r for r in self.watch_result.get("rows", [])}
            rows.update(new_rows)
            watched = {w["summary"].lower() for w in self.watch}
            self.watch_result["rows"] = [r for k, r in rows.items() if k in watched]
            if only is None:
                self.watch_result["last_run"] = dt_util.now().isoformat()
            self._recount_watch()
            if only is None:
                await self._announce_deals()
        finally:
            if only is None:
                self.watch_running = False
        self._watch_changed()
        self.async_update_listeners()

    def _save(self) -> None:
        self._store.async_delay_save(lambda: {**self._cache, "_pins": self._pins, "_history": self._history,
                     "_manual_prices": self.manual_prices, "_watch": self.watch, "_watch_result": self.watch_result,
                     "_notified": self._notified,
                     "_meta": self.meta, "_bought": self.bought, "_done_seen": sorted(self._done_seen),
                     "_done_seeded": self._done_seeded, "_list_order": self.list_order,
                     "_budget": self.weekly_budget, "_shop_at": self.shop_at, "_watch_sort": self.watch_sort, "_active_list": self.active_list, "_budget_alerted": self.budget_alerted}, 30)

    async def async_load(self) -> None:
        saved = await self._store.async_load() or {}
        for s in self.stores:
            self._cache[s] = saved.get(s, {})
        self._pins = saved.get("_pins", {})
        self._history = saved.get("_history", {})
        self.manual_prices = saved.get("_manual_prices", {})
        self.watch = saved.get("_watch", [])
        self.watch_result = saved.get("_watch_result", {})
        self._notified = saved.get("_notified", [])
        self.meta = saved.get("_meta", {})
        self.bought = saved.get("_bought", {})
        for b in self.bought.values():
            # Before 0.10.2 a restart could count the same tick again.
            if "uids" not in b:
                b["count"], b["uids"] = 1, []
        self._done_seen = set(saved.get("_done_seen", []))
        self._done_seeded = saved.get("_done_seeded", False)
        self.list_order = saved.get("_list_order", "aisle")
        self.weekly_budget = float(saved.get("_budget") or 0)
        self.shop_at = saved.get("_shop_at", "")
        self.watch_sort = saved.get("_watch_sort", "deals")
        await self.book.async_load()
        self.active_list = saved.get("_active_list", MAIN)
        if self.active_list != MAIN and self.book.get(self.active_list) is None:
            self.active_list = MAIN
        self.budget_alerted = saved.get("_budget_alerted", [])

    @callback
    def async_start_listening(self) -> None:
        @callback
        def _list_changed(event: Event) -> None:
            if self.active_list == MAIN:
                self.hass.async_create_task(self.async_update_list_view())
                self.hass.async_create_task(self.async_request_refresh())

        @callback
        def _book_changed(list_id: str | None) -> None:
            if list_id == self.active_list:
                self.hass.async_create_task(self.async_update_list_view())
                self.hass.async_create_task(self.async_request_refresh())
            else:
                self._list_changed_cb()  # list names/counts changed

        unsubs = [async_track_state_change_event(self.hass, [self.main_entity], _list_changed),
                  self.book.add_listener(_book_changed)]
        # Renames and ticks don't always change the todo entity's state (its
        # state is just the count), so also listen to the built-in list's event.
        if self.main_entity == DEFAULT_TODO_ENTITY:
            unsubs.append(self.hass.bus.async_listen("shopping_list_updated", _list_changed))
        self._unsub = lambda: [u() for u in unsubs]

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
            for key in (summary.lower(), item.query.lower()):
                for store, pid in self._pins.get(key, {}).items():
                    item.pins.setdefault(store, pid)
            items.append(item)
        # Forget pins for items no longer on the list
        # (only while showing the main list, so other lists' pins survive)
        if self.active_list == MAIN:
            names = seen | self.book.all_summaries()
            keep = names | {parse_item(s).query.lower() for s in names} | {w["summary"].lower() for w in self.watch}
            self._pins = {k: v for k, v in self._pins.items() if k in keep}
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
            if "bot check" in str(err) or "HTTP 403" in str(err) or "HTTP 429" in str(err) or "HTTP 503" in str(err):
                status["paused_until"] = now + BLOCKED_PAUSE_SECONDS
            _LOGGER.debug("Search failed: %s", err)
            # Fall back to stale prices rather than nothing.
            return [Product(**p) for p in hit["products"]] if hit else None
        self.store_status[store].update(ok=True, error=None, last_ok=now)
        self._cache[store][key] = {"t": now, "products": [p.as_dict() for p in products]}
        return products

    # ---------------- prices typed in by hand ----------------

    def saved_price(self, query: str) -> dict[str, float] | None:
        """The Woolworths price typed in for an item, unless a store lookup since then found it."""
        key = query.lower()
        saved = self.manual_prices.get(key)
        if not saved:
            return None
        hit = self._cache.get("woolworths", {}).get(key)
        if hit and hit["products"] and hit["t"] > saved["t"]:
            return None
        return saved

    def match(self, item: ListItem, products: list[Product] | None, store: str) -> Product | None:
        """pick_product, but a newer price typed in by hand wins."""
        found = pick_product(item, products or [], store)
        saved = self.saved_price(item.query) if store == "woolworths" else None
        if saved is None:
            return found
        day = dt_util.as_local(dt_util.utc_from_timestamp(saved["t"]))
        return Product(
            store=store, product_id=f"saved-{item.query.lower()}",
            name=f"{item.query} (price you saved {day.day} {day:%b})", price=saved["price"],
            url=WOOLWORTHS_BROWSE_SEARCH + quote(item.query), image=found.image if found else None,
        )

    async def async_save_price(self, item: str, price: float | None) -> None:
        """Save the Woolworths price someone typed in for one of an item, or forget it (None)."""
        query = parse_item(item).query
        if "woolworths" not in self.stores:
            raise ValueError("Woolworths is turned off in Grocery Saver")
        if not query:
            raise ValueError("Which item is that price for?")
        if price is None:
            self.manual_prices.pop(query.lower(), None)
        elif not 0 < price < 1000:
            raise ValueError("That price doesn't look right")
        else:
            self.manual_prices[query.lower()] = {"price": round(price, 2), "t": time.time()}
        self._save()
        self._list_changed_cb()
        self.hass.async_create_task(self.async_request_refresh())
        watched = [w["summary"].lower() for w in self.watch if parse_item(w["summary"]).query.lower() == query.lower()]
        if watched:
            self.hass.async_create_task(self.async_price_watch(only=watched))

    def fix_options(self) -> list[str]:
        names = [i.raw for i in self.list_items]
        names += [w["summary"] for w in self.watch if w["summary"].lower() not in {n.lower() for n in names}]
        return names

    async def async_fix_select(self, raw: str | None) -> None:
        """Load the candidate products at every store for one item."""
        self.fix_item = raw or None
        self.fix_candidates = []
        if not raw:
            self.async_update_listeners()
            return
        self.fix_loading = True
        self.async_update_listeners()
        try:
            item = parse_item(raw)
            for store, pid in self._pins.get(raw.lower(), {}).items():
                item.pins.setdefault(store, pid)
            fails = {s: 0 for s in self.stores}
            found = await asyncio.gather(*(self._products(s, item.query, fails) for s in self.stores))
            cands: list[dict[str, Any]] = []
            for store, products in zip(self.stores, found):
                products = [p for p in (products or []) if p.price]
                current = pick_product(item, products, store)
                shown = products[:5]
                if current and all(p.product_id != current.product_id for p in shown):
                    shown = [current, *shown[:4]]
                for p in shown:
                    cands.append({
                        "store": store, "product_id": p.product_id, "name": p.name, "price": p.price,
                        "unit": p.unit_price, "image": p.image, "url": p.url,
                        "current": bool(current and p.product_id == current.product_id),
                        "pinned": item.pins.get(store) == p.product_id,
                    })
            # current picks first, then by store
            cands.sort(key=lambda c: (not c["current"], self.stores.index(c["store"])))
            self.fix_candidates = [{"n": i + 1, **c} for i, c in enumerate(cands[:15])]
        finally:
            self.fix_loading = False
        self.async_update_listeners()

    async def async_fix_pin(self, index: int) -> None:
        if not self.fix_item or not 0 <= index < len(self.fix_candidates):
            raise ValueError("Pick an item and a product first")
        cand = self.fix_candidates[index]
        self._pin(self.fix_item, cand["store"], cand["product_id"])
        await self._after_fix()

    async def async_fix_clear(self) -> None:
        if self.fix_item:
            self._pins.pop(self.fix_item.lower(), None)
        await self._after_fix()

    async def _after_fix(self) -> None:
        self._save()
        raw = self.fix_item
        await self.async_refresh()
        if raw and raw.lower() in {w["summary"].lower() for w in self.watch}:
            await self.async_price_watch(only=[raw.lower()])
        await self.async_fix_select(raw)

    async def _async_update_data(self) -> dict[str, Any]:
        items = await self._read_list()
        self.list_items = items
        fails = {s: 0 for s in self.stores}
        matches: dict[str, dict[str, Product | None]] = {}
        for item in items:
            # Stores are searched in parallel; each store paces its own requests.
            found = await asyncio.gather(*(self._products(s, item.query, fails) for s in self.stores))
            matches[item.raw] = {
                s: self.match(item, products, s) for s, products in zip(self.stores, found)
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
        self.hass.async_create_task(self.async_update_list_view(basket))
        return basket

    # ---------------- shopping list ----------------

    def add_list_listener(self, cb) -> Any:
        self._list_listeners.append(cb)
        return lambda: self._list_listeners.remove(cb)

    def _list_changed_cb(self) -> None:
        for cb in list(self._list_listeners):
            cb()

    async def _todo_items(self, entity: str | None = None) -> list[dict[str, Any]]:
        entity = entity or self.todo_entity
        if self.hass.states.get(entity) is None:
            return []
        resp = await self.hass.services.async_call(
            "todo", "get_items", {"entity_id": entity}, blocking=True, return_response=True
        )
        return (resp or {}).get(entity, {}).get("items", [])

    async def _open_items(self, entity: str | None = None) -> list[dict[str, Any]]:
        return [i for i in await self._todo_items(entity) if i.get("status") == "needs_action" and (i.get("summary") or "").strip()]

    async def async_update_list_view(self, basket: dict[str, Any] | None = None) -> None:
        """Re-read the list (cheap, no pricing) and rebuild the grouped view."""
        async with self._list_lock:
            raw = await self._todo_items()
            today = dt_util.now().date().isoformat()
            open_items, done_uids, seen = [], set(), set()
            new_done = [i for i in raw if i.get("status") == "completed"
                        and (i.get("uid") or i.get("summary")) not in self._done_seen]
            for it in raw:
                summary = (it.get("summary") or "").strip()
                if not summary:
                    continue
                if it.get("status") == "completed":
                    uid = it.get("uid") or summary
                    done_uids.add(uid)
                    if uid not in self._done_seen:
                        # First run: learn from what's already ticked off.
                        counted = shopping.record_bought(self.bought, summary, today, uid)
                        if counted and self._done_seeded and len(new_done) <= 3:
                            self.last_ticked = {"uid": uid, "summary": summary}
                elif summary.lower() not in seen:
                    seen.add(summary.lower())
                    open_items.append({"uid": it.get("uid"), "summary": summary})
            self._done_seen = done_uids
            self._done_seeded = True
            if self.last_ticked and self.last_ticked["uid"] not in done_uids:
                self.last_ticked = None
            self.list_done = len(done_uids)
            basket = basket if basket is not None else (self.data or {})
            paid = self.receipts.last_paid() if self.receipts is not None else {}
            self.list_rows = shopping.build_view(open_items, self.meta, basket.get("rows"), self.list_order, STORE_NAMES,
                                                 at_store=self.list_store_key, paid=paid)
            aisle_rows = (self.list_rows if self.list_order == "aisle" and not self.list_store_key else
                          shopping.build_view(open_items, self.meta, basket.get("rows"), "aisle", STORE_NAMES))
            here = [r for r in aisle_rows if not self.shop_at or r["store"] in (self.shop_at, None)]
            last = None  # re-mark group headers after filtering
            self.shop_rows = []
            for r in here:
                r2 = {**r, "header": r["group"] != last}
                last = r["group"]
                self.shop_rows.append(r2)
            self.shop_elsewhere = [{"name": r["name"], "qty": r["qty"], "store": r["store"], "price": r["price"]}
                                   for r in aisle_rows if self.shop_at and r["store"] not in (self.shop_at, None)]
            if self.edit_uid and all(r["uid"] != self.edit_uid for r in self.list_rows):
                self.edit_uid = None
            # Keep aisle/notes for things on the list or bought before; drop the rest.
            # (only on the main list, so other lists keep their aisles and notes)
            if self.active_list == MAIN:
                on_lists = ({r["name"].lower() for r in self.list_rows}
                            | {parse_item(x).query.lower() for x in self.book.all_summaries()})
                keep = on_lists | set(self.bought)
                self.meta = {k: v for k, v in self.meta.items() if k in keep}
                for k, v in self.meta.items():
                    if k not in on_lists:
                        v.pop("note", None)
            self._save()
        self._list_changed_cb()

    def suggestions(self) -> list[dict[str, Any]]:
        return shopping.suggestions(self.bought, {r["name"].lower() for r in self.list_rows})

    def _move_keys(self, old: str, new: str) -> None:
        if old.lower() != new.lower() and old.lower() in self._pins:
            self._pins[new.lower()] = {**self._pins.pop(old.lower()), **self._pins.get(new.lower(), {})}

    async def async_add_items(self, items: list[str], source: str | None = None, list_key: str | None = None,
                              user_id: str | None = None) -> dict[str, list[str]]:
        """Add several items, merging any already on the list by adding to the quantity.

        list_key picks the list ("main", "mine", a name or id); default is the one being shown.
        """
        list_id = await self.async_resolve_list(list_key, user_id) if list_key else self.active_list
        entity = self.list_entity(list_id)
        current = await self._open_items(entity)
        added, merged = [], []
        for line in items:
            line = shopping.clean_name(line)
            if not line:
                continue
            plan = shopping.plan_add(current, line)
            query = parse_item(plan["summary"]).query.lower()
            m = self.meta.setdefault(query, {})
            m.setdefault("aisle", shopping.categorise(plan["summary"]))
            if source:
                srcs = [x for x in (m.get("note") or "").removeprefix("for ").split(", ") if x]
                if source not in srcs:
                    srcs.append(source)
                m["note"] = "for " + ", ".join(srcs)
            if plan["action"] == "update":
                self._move_keys(plan["old"], plan["summary"])
                await self.hass.services.async_call(
                    "todo", "update_item",
                    {"entity_id": entity, "item": plan["uid"], "rename": plan["summary"]}, blocking=True)
                for it in current:
                    if it["uid"] == plan["uid"]:
                        it["summary"] = plan["summary"]
                merged.append(plan["summary"])
            else:
                await self.hass.services.async_call(
                    "todo", "add_item", {"entity_id": entity, "item": plan["summary"]}, blocking=True)
                current.append({"uid": f"new-{len(current)}", "summary": plan["summary"]})
                added.append(plan["summary"])
        self._save()
        if list_id == self.active_list:
            await self._after_list_edit()
        else:
            self._list_changed_cb()
        return {"added": added, "merged": merged, "list": self.list_name(list_id)}

    async def _after_list_edit(self) -> None:
        await self.async_update_list_view()
        self.hass.async_create_task(self.async_request_refresh())

    def _row(self, uid: str) -> dict[str, Any]:
        for r in self.list_rows:
            if r["uid"] == uid or r["summary"].lower() == str(uid).lower() or r["name"].lower() == str(uid).lower():
                return r
        raise ValueError(f"{uid} isn't on the shopping list")

    async def async_set_qty(self, uid: str, qty: int | None = None, change: int | None = None) -> None:
        r = self._row(uid)
        new_qty = qty if qty is not None else r["qty"] + (change or 0)
        if new_qty <= 0:
            await self.hass.services.async_call(
                "todo", "remove_item", {"entity_id": self.todo_entity, "item": r["uid"]}, blocking=True)
            await self._after_list_edit()
            return
        summary = shopping.with_qty(r["name"], new_qty)
        self._move_keys(r["summary"], summary)
        self._save()
        await self.hass.services.async_call(
            "todo", "update_item", {"entity_id": self.todo_entity, "item": r["uid"], "rename": summary}, blocking=True)
        await self._after_list_edit()

    async def async_tick(self, uid: str) -> None:
        r = self._row(uid)
        await self.hass.services.async_call(
            "todo", "update_item", {"entity_id": self.todo_entity, "item": r["uid"], "status": "completed"}, blocking=True)
        await self.async_update_list_view()

    async def async_undo_tick(self) -> None:
        last = self.last_ticked
        if not last:
            raise ValueError("Nothing to undo")
        b = self.bought.get(parse_item(last["summary"]).query.lower())
        if b and b["count"] > 0 and last["uid"] in b.get("uids", []):
            b["count"] -= 1
            b["uids"].remove(last["uid"])
        self.last_ticked = None
        await self.hass.services.async_call(
            "todo", "update_item", {"entity_id": self.todo_entity, "item": last["uid"], "status": "needs_action"},
            blocking=True)
        await self.async_update_list_view()

    async def async_set_aisle(self, uid: str, aisle: str) -> None:
        key = shopping.aisle_key(aisle)
        if not key:
            raise ValueError(f"Unknown aisle {aisle}. Use one of: {', '.join(shopping.AISLE_LABELS.values())}")
        r = self._row(uid)
        self.meta.setdefault(r["name"].lower(), {})["aisle"] = key
        await self.async_update_list_view()

    async def async_set_note(self, uid: str, note: str) -> None:
        r = self._row(uid)
        self.meta.setdefault(r["name"].lower(), {})["note"] = note.strip()
        await self.async_update_list_view()

    async def async_edit(self, uid: str | None) -> None:
        self.edit_uid = self._row(uid)["uid"] if uid else None
        self._list_changed_cb()

    def editing(self) -> dict[str, Any] | None:
        for r in self.list_rows:
            if r["uid"] == self.edit_uid:
                return r
        return None

    async def async_clear_done(self) -> None:
        if self.list_done:
            await self.hass.services.async_call(
                "todo", "remove_completed_items", {"entity_id": self.todo_entity}, blocking=True)
            await self.async_update_list_view()

    async def async_add_suggestion(self, index: int, qty: int = 1) -> str:
        sugg = self.suggestions()
        if not 0 <= index < len(sugg):
            raise ValueError(f"No suggestion {index + 1}")
        line = shopping.with_qty(sugg[index]["name"], qty)
        await self.async_add_items([line])
        return line

    async def async_set_shop_at(self, store: str) -> None:
        self.shop_at = store if store in STORE_NAMES.values() else ""
        await self.async_update_list_view()

    @property
    def list_store_key(self) -> str | None:
        """Store key ("aldi") the list is priced at, or None for the cheapest mix."""
        return next((k for k, v in STORE_NAMES.items() if v == self.shop_at), None)

    def list_store_summary(self) -> dict[str, Any]:
        """Your whole list at one store versus splitting it across stores."""
        key = self.list_store_key
        d = self.data or {}
        if not key:
            return {"at_store": None}
        rows = self.list_rows
        here = [r for r in rows if r.get("price") is not None]
        split = d.get("split_total")
        at_total = (d.get("store_totals") or {}).get(key)
        return {
            "at_store": self.shop_at,
            "at_total": round(sum(r["price"] for r in here), 2),
            "at_priced": len(here),
            "at_missing": [r["name"] for r in rows if r.get("not_here")],
            "at_cheaper_elsewhere": round(sum(r["cheaper"]["by"] for r in rows if r.get("cheaper")), 2),
            "at_compare_total": at_total,
            "split_total": split,
        }

    async def async_set_order(self, order: str) -> None:
        self.list_order = "store" if order == "store" else "aisle"
        await self.async_update_list_view()

    # ---------------- several lists ----------------

    @property
    def todo_entity(self) -> str:
        try:
            return self.list_entity(self.active_list)
        except ValueError:
            return self.main_entity

    def list_entity(self, list_id: str) -> str:
        if list_id == MAIN:
            return self.main_entity
        ent = er.async_get(self.hass).async_get_entity_id("todo", DOMAIN, f"{self.config_entry.entry_id}_list_{list_id}")
        if ent is None:
            raise ValueError("That list isn't ready yet")
        return ent

    def list_name(self, list_id: str) -> str:
        x = self.book.get(list_id)
        return x["name"] if x else MAIN_NAME

    def _person_name(self, user_id: str) -> str:
        for st in self.hass.states.async_all("person"):
            if st.attributes.get("user_id") == user_id:
                return st.name
        return ""

    async def async_resolve_list(self, key: str | None, user_id: str | None = None) -> str:
        """Turn "main", "mine", a list name or id into a list id."""
        k = (key or "").strip().lower()
        if k in ("", MAIN, MAIN_NAME.lower(), "shopping list", "family"):
            return MAIN
        if k in ("mine", "my list", "personal"):
            if not user_id:
                raise ValueError("Couldn't tell who you are, so I don't know which list is yours")
            own = self.book.owned_by(user_id)
            if own is None:
                user = await self.hass.auth.async_get_user(user_id)
                own = self.book.create(personal_name(self._person_name(user_id) or (user.name if user else "")),
                                       owner=user_id)
            return own["id"]
        x = self.book.find(k)
        if x is None:
            raise ValueError(f"There's no list called {key}")
        return x["id"]

    def lists_view(self) -> list[dict[str, Any]]:
        main_count = (self.hass.states.get(self.main_entity).state
                      if self.hass.states.get(self.main_entity) else None)
        out = [{"key": MAIN, "name": MAIN_NAME, "owner": "", "count": _int(main_count),
                "active": self.active_list == MAIN}]
        for x in self.book.lists:
            out.append({"key": x["id"], "name": x["name"], "owner": x.get("owner", ""),
                        "count": sum(1 for i in x["items"] if i["status"] == "needs_action"),
                        "active": self.active_list == x["id"]})
        return out

    async def async_show_list(self, key: str, user_id: str | None = None) -> str:
        list_id = await self.async_resolve_list(key, user_id)
        if list_id != self.active_list:
            self.active_list = list_id
            # Ticks already on the other list aren't new ticks.
            self._done_seeded = False
            self.last_ticked = None
            self.edit_uid = None
            self._save()
            await self.async_update_list_view()
            self.hass.async_create_task(self.async_request_refresh())
        return self.list_name(list_id)

    async def async_create_list(self, name: str, show: bool = True) -> str:
        x = self.book.create(name)
        for _ in range(40):  # let the to-do entity register
            try:
                self.list_entity(x["id"])
                break
            except ValueError:
                await asyncio.sleep(0.05)
        if show:
            await self.async_show_list(x["id"])
        return x["name"]

    async def async_delete_list(self, key: str) -> str:
        list_id = await self.async_resolve_list(key)
        if list_id == MAIN:
            raise ValueError("The main list can't be deleted")
        if list_id == self.active_list:
            await self.async_show_list(MAIN)
        return self.book.delete(list_id)["name"]

    async def async_add_personal_lists(self) -> None:
        """Give everyone who can log in (a person with a user) their own list."""
        for st in self.hass.states.async_all("person"):
            uid = st.attributes.get("user_id")
            if uid and self.book.owned_by(uid) is None and uid not in self.book.skip_owners:
                self.book.create(personal_name(st.name), owner=uid)


def _int(v: Any) -> int:
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return 0


# ---------------- per-phone shop view (any list, without switching the shown list) ----------------

async def async_shop_view(coord: GrocerySaverCoordinator, list_key: str, user_id: str | None,
                          shop_at: str = "") -> dict[str, Any]:
    """One list, grouped by aisle and priced from the cache, for the shop card."""
    try:
        list_id = await coord.async_resolve_list(list_key, user_id)
    except ValueError:
        list_id = MAIN
    entity = coord.list_entity(list_id)
    raw = await coord._todo_items(entity)
    open_items, seen = [], set()
    done = 0
    for it in raw:
        summary = (it.get("summary") or "").strip()
        if not summary:
            continue
        if it.get("status") == "completed":
            done += 1
        elif summary.lower() not in seen:
            seen.add(summary.lower())
            open_items.append({"uid": it.get("uid"), "summary": summary})
    # Price from what's cached (no store calls here); anything new is priced in the background.
    items: list[ListItem] = []
    matches: dict[str, dict[str, Product | None]] = {}
    missing: list[str] = []
    for it in open_items:
        item = parse_item(it["summary"], None, it["uid"])
        for key in (it["summary"].lower(), item.query.lower()):
            for store, pid in coord._pins.get(key, {}).items():
                item.pins.setdefault(store, pid)
        items.append(item)
        per: dict[str, Product | None] = {}
        for s in coord.stores:
            hit = coord._cache[s].get(item.query.lower())
            if hit is None and time.time() - coord.price_tried.get((s, item.query.lower()), 0) > RETRY_MISSING_SECONDS:
                missing.append(item.query)
            per[s] = coord.match(item, [Product(**p) for p in hit["products"]] if hit else None, s)
        matches[item.raw] = per
    basket = build_basket(items, matches, coord.stores)
    rows = shopping.build_view(open_items, coord.meta, basket.get("rows"), "aisle", STORE_NAMES)
    if "woolworths" in coord.stores:
        queries = {i.uid: i.query for i in items}
        rows = [{**r, "query": queries.get(r["uid"]), "saved": coord.saved_price(queries.get(r["uid"]) or "")}
                for r in rows]
    here = [r for r in rows if not shop_at or r["store"] in (shop_at, None)]
    out_rows, last = [], None
    for r in here:
        out_rows.append({**r, "header": r["group"] != last})
        last = r["group"]
    elsewhere = [{"name": r["name"], "qty": r["qty"], "store": r["store"], "price": r["price"]}
                 for r in rows if shop_at and r["store"] not in (shop_at, None)]
    if missing:
        coord.hass.async_create_task(_price_missing(coord, sorted(set(missing))))
    on_list = {r["name"].lower() for r in rows}
    x = coord.book.get(list_id) or {}
    priced = [r["price"] for r in out_rows if r.get("price") is not None]
    best = None
    totals = {s: t for s, t in (basket.get("store_totals") or {}).items() if t}
    if totals and basket.get("items_priced"):
        best = STORE_NAMES.get(min(totals, key=totals.get))
    return {
        "list": {"key": list_id, "name": coord.list_name(list_id), "owner": x.get("owner", "")},
        "lists": coord.lists_view(), "rows": out_rows, "elsewhere": elsewhere, "shop_at": shop_at or None,
        "count": len(out_rows), "estimate": round(sum(priced), 2), "ticked": done,
        "pricing": bool(missing), "suggestions": shopping.suggestions(coord.bought, on_list, 8),
    }


_PRICING: set[str] = set()


async def _price_missing(coord: GrocerySaverCoordinator, queries: list[str]) -> None:
    todo = [q for q in queries if q.lower() not in _PRICING]
    if not todo:
        return
    _PRICING.update(q.lower() for q in todo)
    try:
        fails = {s: 0 for s in coord.stores}
        for q in todo[:25]:
            await asyncio.gather(*(coord._products(s, q, fails) for s in coord.stores))
            # A store that's down leaves nothing cached. Don't ask again every time the card reloads.
            coord.price_tried.update({(s, q.lower()): time.time() for s in coord.stores})
        coord._save()
    finally:
        _PRICING.difference_update(q.lower() for q in todo)
    coord._list_changed_cb()


async def async_shop_tick(coord: GrocerySaverCoordinator, list_key: str, uid: str, done: bool = True) -> None:
    list_id = await coord.async_resolve_list(list_key)
    entity = coord.list_entity(list_id)
    items = await coord._todo_items(entity)
    it = next((i for i in items if i.get("uid") == uid), None)
    if it is None:
        raise ValueError("That item isn't on the list any more")
    await coord.hass.services.async_call(
        "todo", "update_item", {"entity_id": entity, "item": uid, "status": "completed" if done else "needs_action"},
        blocking=True)
    today = dt_util.now().date().isoformat()
    if done:
        shopping.record_bought(coord.bought, it["summary"], today, uid)
    else:
        b = coord.bought.get(parse_item(it["summary"]).query.lower())
        if b and b["count"] > 0 and uid in b.get("uids", []):
            b["count"] -= 1
            b["uids"].remove(uid)
    coord._save()
    if list_id == coord.active_list:
        await coord.async_update_list_view()
    else:
        coord._list_changed_cb()


async def async_shop_clear(coord: GrocerySaverCoordinator, list_key: str) -> None:
    list_id = await coord.async_resolve_list(list_key)
    await coord.hass.services.async_call(
        "todo", "remove_completed_items", {"entity_id": coord.list_entity(list_id)}, blocking=True)
    if list_id == coord.active_list:
        await coord.async_update_list_view()
    else:
        coord._list_changed_cb()
