"""Receipts: read a photo of a grocery receipt with AI, save it, and compare
what you paid with the other supermarkets.

The pure helpers at the top have no Home Assistant imports so they can be unit
tested; ReceiptBook at the bottom does the storage, AI call and price checks.
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import re
import time
import uuid
from datetime import date as Date
from pathlib import Path
from typing import Any

from .compare import STORE_NAMES, ListItem, pick_product

_LOGGER = logging.getLogger(__name__)

STORE_KEYS = {"aldi": "aldi", "woolworths": "woolworths", "woolies": "woolworths", "coles": "coles", "iga": "iga"}

PROMPT = """Read this supermarket receipt photo. Reply with JSON only (no prose, no code fences) in exactly this shape:
{"store": "store name, e.g. Aldi, Woolworths, Coles, IGA", "date": "YYYY-MM-DD or null", "total": number,
 "items": [{"text": "the line as printed", "name": "readable product name with brand and size, e.g. Quilton 3 Ply Toilet Paper 18 Pack",
            "brand": "national brand (Quilton, Smith's, Haribo...) or null for the store's own label",
            "search": "short words to find it at an online supermarket, with size, e.g. toilet paper 18 pack",
            "qty": number of units, "price": total paid for this line after any discount,
            "sold_by_weight": true if priced per kg (meat, loose fruit), "weight_kg": weight if printed else null}]}
Rules: expand abbreviations (e.g. "Bf Sctch Fillet CW" = beef scotch fillet, "I/C B/R Van R/F 2L" = reduced fat vanilla ice cream 2L).
Combine identical lines into one item with qty and the summed price. Apply discount lines to the item above them.
Use Australian supermarket wording and spelling in "search" (broccolini not baby broccoli, favourites not favorites, chips not crisps).
Dates on Australian receipts are day/month/year (07/12/26 = 2026-12-07).
Read each price on the same line as its item; prices are right-aligned, so check you haven't shifted a line. The item prices must add up to the subtotal.
Leave out subtotal, total, GST, payment, card, change, rounding and loyalty lines. Prices are in dollars."""


class ReceiptError(Exception):
    """Something the person should be told about."""


def store_key(name: str | None) -> str | None:
    """Map a receipt's store name to one of our store keys (or None)."""
    low = (name or "").lower()
    for word, key in STORE_KEYS.items():
        if re.search(rf"\b{word}\b", low):
            return key
    return None


def _num(v: Any) -> float | None:
    if v is None or v == "":
        return None
    try:
        return round(float(str(v).replace("$", "").replace(",", "").strip()), 2)
    except ValueError:
        return None


_JUNK = re.compile(r"^\s*(sub\s*total|total|gst|tax|eftpos|visa|mastercard|card|cash|change|rounding|balance|"
                   r"amount|payment|savings?|tax invoice)\b", re.I)


def parse_ai_reply(text: str) -> dict[str, Any]:
    """Pull the receipt JSON out of the AI's reply and tidy it."""
    if isinstance(text, dict):
        data = text
    else:
        text = (text or "").strip()
        text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.M).strip()
        start, end = text.find("{"), text.rfind("}")
        if start < 0 or end <= start:
            raise ReceiptError("The AI didn't return a receipt. Try a sharper, flatter photo.")
        try:
            data = json.loads(text[start:end + 1])
        except json.JSONDecodeError as err:
            raise ReceiptError("Couldn't read the AI's answer. Try the photo again.") from err
    items = []
    for it in data.get("items") or []:
        if not isinstance(it, dict):
            continue
        name = str(it.get("name") or it.get("text") or "").strip()
        price = _num(it.get("price"))
        if not name or price is None or _JUNK.match(name):
            continue
        qty = it.get("qty") or 1
        try:
            qty = max(1, int(round(float(qty))))
        except (TypeError, ValueError):
            qty = 1
        weight = _num(it.get("weight_kg"))
        items.append({
            "name": name,
            "text": str(it.get("text") or "").strip(),
            "brand": (str(it["brand"]).strip() or None) if it.get("brand") else None,
            "search": str(it.get("search") or name).strip(),
            "qty": qty,
            "price": price,
            "weight_kg": weight if weight and weight > 0 else None,
            "by_weight": bool(it.get("sold_by_weight")) or bool(weight),
        })
    if not items:
        raise ReceiptError("No items found on that receipt. Try a sharper, flatter photo.")
    date = str(data.get("date") or "").strip()
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", date):
        date = None
    total = _num(data.get("total"))
    return {
        "store": str(data.get("store") or "Unknown store").strip(),
        "date": date,
        "total": total if total is not None else round(sum(i["price"] for i in items), 2),
        "items": items,
    }


def fix_date(value: str | None, today: Date) -> str:
    """Receipt date sanity check: day/month mix-ups land in the future, so swap them back."""
    if not value:
        return today.isoformat()
    try:
        d = Date.fromisoformat(value)
    except ValueError:
        return today.isoformat()
    try:
        swapped = Date(d.year, d.day, d.month)
    except ValueError:
        swapped = None
    recent = swapped is not None and 0 <= (today - swapped).days <= 60
    if d > today:
        d = swapped if swapped and swapped <= today else today
    elif recent and ((today - d).days > 60 or ((today - d).days > 14 and (today - swapped).days <= 7)):
        # A months-old receipt is less likely than a month/day mix-up of a recent
        # one, and receipts are mostly scanned within days of shopping
        # (10/12 read as 12 Oct when it's really 10 Dec, scanned the same day).
        d = swapped
    return d.isoformat()


def total_check(receipt: dict[str, Any]) -> str | None:
    """Warn when the items don't add up to the receipt total (a misread price)."""
    total = receipt.get("total")
    got = round(sum(i["price"] for i in receipt.get("items", [])), 2)
    if total is None or abs(got - total) <= 0.05:
        return None
    return (f"The items add up to ${got:.2f} but the receipt total is ${total:.2f}, "
            "so a price or item may be misread. Tap Fix items to check them against the photo.")


def query_for(item: dict[str, Any]) -> str:
    """Search words for an item: brand + search words, unless the search already has the brand."""
    search = item.get("search") or item["name"]
    brand = item.get("brand")
    if brand and brand.lower().split()[0] not in search.lower():
        return f"{brand} {search}"
    return search


def summarise(items: list[dict[str, Any]], stores: list[str]) -> dict[str, Any]:
    """Totals for the items that could be matched everywhere they were checked."""
    out: dict[str, Any] = {"matched": 0, "paid": 0.0, "stores": {}}
    per_store = {s: {"total": 0.0, "count": 0, "paid": 0.0} for s in stores}
    for it in items:
        for s, o in (it.get("others") or {}).items():
            if s in per_store and o:
                per_store[s]["total"] += o["line"]
                per_store[s]["paid"] += it["price"]
                per_store[s]["count"] += 1
    for s, v in per_store.items():
        if v["count"]:
            out["stores"][s] = {"name": STORE_NAMES.get(s, s), "count": v["count"],
                                "would_cost": round(v["total"], 2), "you_paid": round(v["paid"], 2),
                                "difference": round(v["total"] - v["paid"], 2)}
    out["matched"] = sum(1 for it in items if it.get("others"))
    out["unsure"] = sum(1 for it in items if not it.get("others") and it.get("maybe"))
    out["paid"] = round(sum(it["price"] for it in items if it.get("others")), 2)
    cheaper = [it for it in items if it.get("cheaper_at")]
    out["cheaper_elsewhere"] = [{"name": it["name"], "store": it["cheaper_at"], "saving": it["saving"]}
                                for it in sorted(cheaper, key=lambda i: -i["saving"])]
    return out


MAX_SIZE_RATIO = 2.0  # double (or half) the size or more is a different deal: unsure


def confident(p) -> bool:
    """Is this match good enough to count in a receipt comparison?"""
    if p.similar:
        return False  # loose match: not every word matched
    if p.equiv:
        ratio = p.price / p.equiv if p.equiv else 1
        if not (1 / MAX_SIZE_RATIO < ratio < MAX_SIZE_RATIO):
            return False
    return True


def compare_item(item: dict[str, Any], found: dict[str, list]) -> None:
    """Fill item["others"] from search results at each other store.

    Only confident matches go in "others" (and count in the totals). Close-but-unsure
    ones go in "maybe" so the card can show them without skewing the verdict.
    """
    others: dict[str, Any] = {}
    maybe: dict[str, Any] = {}
    excluded = set(item.get("exclude") or [])
    q = query_for(item)
    weight = item.get("weight_kg")
    if item.get("by_weight") and not weight:
        item["others"] = {}
        item["skipped"] = "sold by weight, no weight on the receipt"
        return
    for store, products in found.items():
        products = [p for p in (products or []) if p.price]
        if not products:
            continue
        p = pick_product(ListItem(raw=q, query=q, qty=1), products, store)
        if p is None:
            continue
        if weight:
            # Sold by weight: compare per kilo where the other store shows it.
            m = re.search(r"\$?([\d.]+)\s*/\s*1\s*kg", p.unit_price or "", re.I)
            if not m:
                continue
            line = round(float(m.group(1)) * weight, 2)
        else:
            line = round(p.compare_price * item["qty"], 2)
        entry = {"name": p.name, "price": p.price, "line": line, "unit": p.unit_price,
                 "image": p.image, "url": p.url, "similar": p.similar, "size_note": p.size_note,
                 "special": p.on_special}
        if confident(p) and store not in excluded:
            others[store] = entry
        else:
            maybe[store] = {**entry, "excluded": store in excluded}
    item["others"] = others
    item["maybe"] = maybe
    best = min(others.items(), key=lambda kv: kv[1]["line"], default=None)
    if best and best[1]["line"] < item["price"] - 0.05:
        item["cheaper_at"] = STORE_NAMES.get(best[0], best[0])
        item["saving"] = round(item["price"] - best[1]["line"], 2)
    else:
        item.pop("cheaper_at", None)
        item.pop("saving", None)


class ReceiptBook:
    """Saved receipts, the AI call that reads them and the price comparison."""

    def __init__(self, hass, coordinator) -> None:
        from homeassistant.helpers.storage import Store

        from .const import DOMAIN

        self.hass = hass
        self.coordinator = coordinator
        self._store = Store[dict[str, Any]](hass, 1, f"{DOMAIN}.receipts")
        self.receipts: list[dict[str, Any]] = []
        self._listeners: list[Any] = []

    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        self.receipts = data.get("receipts", [])
        for r in self.receipts:
            if r.get("status") == "comparing":
                r["status"] = "done"
            if "bought" not in r and r.get("items"):
                r["bought"] = [self._bought_name(it) for it in r["items"]]

    def _save(self) -> None:
        self._store.async_delay_save(lambda: {"receipts": self.receipts}, 5)

    def add_listener(self, cb):
        self._listeners.append(cb)
        return lambda: self._listeners.remove(cb)

    def _changed(self) -> None:
        self._save()
        for cb in list(self._listeners):
            cb()
        self.hass.bus.async_fire("grocery_saver_receipts_updated", {})

    def get(self, rid: str) -> dict[str, Any]:
        for r in self.receipts:
            if r["id"] == rid:
                return r
        raise ReceiptError("Receipt not found")

    def listing(self) -> list[dict[str, Any]]:
        return [{k: r.get(k) for k in ("id", "store", "date", "total", "status", "image", "created", "error")}
                | {"items": len(r.get("items", [])), "summary": r.get("summary")}
                for r in sorted(self.receipts, key=lambda r: (r.get("date") or "", r["created"]), reverse=True)]

    def last_paid(self) -> dict[str, dict[str, Any]]:
        """Latest price paid per item (by search name), from scanned receipts."""
        from .compare import parse_item

        out: dict[str, dict[str, Any]] = {}
        for r in sorted(self.receipts, key=lambda r: (r.get("date") or "", r["created"])):
            if r.get("status") == "failed":
                continue
            for it in r.get("items", []):
                if it.get("by_weight"):
                    continue
                each = round(it["price"] / max(1, it["qty"]), 2)
                for name in {self._bought_name(it), it["name"], query_for(it)}:
                    out[parse_item(name).query.lower()] = {"price": each, "store": r.get("store"), "date": r.get("date")}
        return out

    def month_spend(self, month: str) -> tuple[float, int]:
        rs = [r for r in self.receipts if (r.get("date") or "")[:7] == month and r.get("status") != "failed"]
        return round(sum(r.get("total") or 0 for r in rs), 2), len(rs)

    # ---------- spending insights ----------

    def stats(self, today: Date, budget: float | None = None) -> dict[str, Any]:
        """Spend by week/month/store/aisle and what shopping smart saved."""
        from datetime import timedelta

        from .shopping import AISLE_LABELS, categorise

        ok = [r for r in self.receipts if r.get("status") != "failed" and r.get("date")]
        week_start = (today - timedelta(days=today.weekday())).isoformat()
        month = today.isoformat()[:7]
        week = [r for r in ok if r["date"] >= week_start]
        this_month = [r for r in ok if r["date"][:7] == month]

        def total(rs):
            return round(sum(r.get("total") or 0 for r in rs), 2)

        by_store: dict[str, float] = {}
        by_aisle: dict[str, float] = {}
        saved = 0.0
        for r in this_month:
            by_store[r.get("store") or "Other"] = by_store.get(r.get("store") or "Other", 0) + (r.get("total") or 0)
            for it in r.get("items", []):
                key = it.get("aisle") or categorise(it["name"])
                by_aisle[key] = by_aisle.get(key, 0) + it["price"]
        for r in ok:
            if r["date"][:7] != month:
                continue
            diffs = [v["difference"] for v in ((r.get("summary") or {}).get("stores") or {}).values() if v.get("count", 0) >= 3]
            if diffs:
                saved += min(diffs)  # vs the cheapest other store for the same products
        months = []
        y, m = today.year, today.month
        for _ in range(6):
            key = f"{y:04d}-{m:02d}"
            months.append({"month": key, "total": total([r for r in ok if r["date"][:7] == key])})
            y, m = (y - 1, 12) if m == 1 else (y, m - 1)
        spent_week = total(week)
        return {
            "week": {"start": week_start, "spend": spent_week, "count": len(week), "budget": budget,
                     "left": round(budget - spent_week, 2) if budget else None,
                     "pct": round(100 * spent_week / budget) if budget else None},
            "month": {"month": month, "spend": total(this_month), "count": len(this_month),
                      "saved": round(saved, 2)},
            "by_store": sorted(({"name": k, "total": round(v, 2)} for k, v in by_store.items()), key=lambda x: -x["total"]),
            "by_aisle": sorted(({"name": AISLE_LABELS.get(k, k), "key": k, "total": round(v, 2)} for k, v in by_aisle.items()),
                               key=lambda x: -x["total"]),
            "months": list(reversed(months)),
        }

    async def _check_budget(self) -> None:
        """Phone alert at 80% and 100% of the weekly budget (once each per week)."""
        from homeassistant.util import dt as dt_util

        coord = self.coordinator
        budget = coord.weekly_budget
        if not budget or not coord.notify_service:
            return
        st = self.stats(dt_util.now().date(), budget)["week"]
        for level in (100, 80):
            if st["pct"] >= level:
                key = f"{st['start']}:{level}"
                if key in coord.budget_alerted:
                    return
                coord.budget_alerted = [k for k in coord.budget_alerted if k.startswith(st["start"])] + [key]
                coord._save()
                msg = (f"You've spent ${st['spend']:.2f} of your ${budget:.0f} grocery budget this week"
                       + (" — that's over budget." if level == 100 else f", ${st['left']:.2f} left."))
                try:
                    await self.hass.services.async_call(
                        "notify", coord.notify_service,
                        {"title": "🛒 Grocery budget", "message": msg}, blocking=True)
                except Exception as err:  # noqa: BLE001
                    _LOGGER.warning("Budget alert failed: %s", err)
                return

    # ---------- reading the photo ----------

    def _media_dir(self) -> Path:
        base = self.hass.config.media_dirs.get("local") or self.hass.config.path("media")
        return Path(base) / "grocery_saver_receipts"

    def _ai_backend(self) -> tuple[str, str] | None:
        """("llmvision", provider entry id) or ("ai_task", entity id)."""
        providers = [e for e in self.hass.config_entries.async_entries("llmvision")
                     if e.title != "LLM Vision Settings" and not e.disabled_by]
        providers.sort(key=lambda e: 0 if re.search(r"claude|anthropic|openai|gpt|gemini", e.title, re.I) else 1)
        if providers:
            return ("llmvision", providers[0].entry_id)
        tasks = self.hass.states.async_entity_ids("ai_task")
        if tasks:
            return ("ai_task", tasks[0])
        return None

    async def _ask_ai(self, path: Path, fname: str) -> str:
        backend = self._ai_backend()
        if backend is None:
            raise ReceiptError("No AI found to read receipts. Set up LLM Vision or an AI Task integration in HA.")
        kind, target = backend
        if kind == "llmvision":
            resp = await self.hass.services.async_call(
                "llmvision", "image_analyzer",
                {"provider": target, "message": PROMPT, "image_file": str(path), "max_tokens": 4000,
                 "target_width": 1800, "include_filename": False},
                blocking=True, return_response=True)
            return (resp or {}).get("response_text", "")
        resp = await self.hass.services.async_call(
            "ai_task", "generate_data",
            {"task_name": "Read grocery receipt", "instructions": PROMPT, "entity_id": target,
             "attachments": [{"media_content_id": f"media-source://media_source/local/grocery_saver_receipts/{fname}",
                              "media_content_type": "image/jpeg"}]},
            blocking=True, return_response=True)
        data = (resp or {}).get("data", "")
        return data if isinstance(data, str) else json.dumps(data)

    async def async_scan(self, image_b64: str) -> dict[str, Any]:
        """Save the photo, read it with AI, then compare prices in the background."""
        if "," in image_b64[:100]:
            image_b64 = image_b64.split(",", 1)[1]
        try:
            raw = base64.b64decode(image_b64, validate=False)
        except (ValueError, TypeError) as err:
            raise ReceiptError("That file isn't an image") from err
        if len(raw) < 1000:
            raise ReceiptError("That image is empty")
        from homeassistant.util import dt as dt_util

        rid = uuid.uuid4().hex[:12]
        fname = f"receipt-{time.strftime('%Y%m%d-%H%M%S')}-{rid[:4]}.jpg"
        folder = self._media_dir()

        def _write() -> Path:
            folder.mkdir(parents=True, exist_ok=True)
            p = folder / fname
            p.write_bytes(raw)
            return p

        path = await self.hass.async_add_executor_job(_write)
        receipt = {"id": rid, "created": time.time(), "status": "reading", "image": fname,
                   "store": None, "date": None, "total": None, "items": []}
        self.receipts.append(receipt)
        self._changed()
        try:
            parsed = parse_ai_reply(await self._ask_ai(path, fname))
        except ReceiptError as err:
            receipt.update(status="failed", error=str(err))
            self._changed()
            raise
        except Exception as err:  # noqa: BLE001 - AI integrations raise all sorts
            _LOGGER.warning("Reading receipt failed: %s", err)
            receipt.update(status="failed", error=f"The AI couldn't read it: {err}")
            self._changed()
            raise ReceiptError(receipt["error"]) from err
        parsed["date"] = fix_date(parsed["date"], dt_util.now().date())
        from .shopping import categorise

        for it in parsed["items"]:
            it["aisle"] = categorise(it.get("search") or it["name"])
        receipt.update(parsed, status="comparing")
        receipt["check"] = total_check(parsed)
        self._record_bought(receipt)
        self._changed()
        self.hass.async_create_background_task(self.async_compare(rid), f"grocery_saver compare receipt {rid}")
        return receipt

    @staticmethod
    def _bought_name(it: dict[str, Any]) -> str:
        return it["name"] if it.get("brand") else query_for(it)

    def _record_bought(self, receipt: dict[str, Any]) -> None:
        from .shopping import record_bought

        receipt["bought"] = []
        for i, it in enumerate(receipt["items"]):
            name = self._bought_name(it)
            record_bought(self.coordinator.bought, name, receipt["date"], f"receipt:{receipt['id']}:{i}")
            receipt["bought"].append(name)
        self.coordinator._save()
        self.coordinator._list_changed_cb()
        self.coordinator._watch_changed()

    # ---------- comparing ----------

    async def async_compare(self, rid: str) -> None:
        receipt = self.get(rid)
        receipt["status"] = "comparing"
        self._changed()
        coord = self.coordinator
        own = store_key(receipt.get("store"))
        stores = [s for s in coord.stores if s != own]
        fails = {s: 0 for s in coord.stores}
        try:
            for item in receipt["items"]:
                q = query_for(item)
                results = list(await asyncio.gather(*(coord._products(s, q, fails) for s in stores)))
                # Nothing found with the short search words? Try the full name.
                alt = item["name"]
                if alt.lower() != q.lower():
                    for idx, s in enumerate(stores):
                        if not results[idx]:
                            results[idx] = await coord._products(s, alt, fails)
                compare_item(item, dict(zip(stores, results)))
                self._changed()
            receipt["summary"] = summarise(receipt["items"], stores)
            receipt["status"] = "done"
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Comparing receipt failed: %s", err)
            receipt["summary"] = summarise(receipt["items"], stores)
            receipt["status"] = "done"
            receipt["error"] = f"Some prices couldn't be checked: {err}"
        coord._save()
        self._changed()
        await self._check_budget()

    async def async_update(self, rid: str, changes: dict[str, Any]) -> dict[str, Any]:
        """Edit a receipt (store, date, total, item names/prices), then re-compare."""
        r = self.get(rid)
        for k in ("store", "date", "total"):
            if k in changes:
                r[k] = changes[k]
        if "items" in changes:
            items = []
            for it in changes["items"]:
                name = str(it.get("name") or "").strip()
                price = _num(it.get("price"))
                if not name or price is None:
                    continue
                i = it.get("i")
                old = r["items"][i] if isinstance(i, int) and 0 <= i < len(r["items"]) else {}
                renamed = old.get("name") != name
                items.append({
                    "name": name, "text": old.get("text", ""),
                    "brand": None if renamed else old.get("brand"),
                    "search": name if renamed else old.get("search", name),
                    "qty": max(1, int(it.get("qty") or 1)), "price": price,
                    "weight_kg": old.get("weight_kg"), "by_weight": False if renamed else old.get("by_weight", False),
                    "exclude": [] if renamed else old.get("exclude", []),
                })
            r["items"] = items
        r["check"] = total_check(r)
        self._changed()
        self.hass.async_create_background_task(self.async_compare(rid), f"grocery_saver compare receipt {rid}")
        return r

    async def async_toggle_match(self, rid: str, index: int, store: str) -> dict[str, Any]:
        """Count / don't count one store's match for one item ("not the same product")."""
        r = self.get(rid)
        if not 0 <= index < len(r["items"]):
            raise ReceiptError("No such item")
        it = r["items"][index]
        ex = set(it.get("exclude") or [])
        if store in (it.get("others") or {}):
            ex.add(store)
            it.setdefault("maybe", {})[store] = {**it["others"].pop(store), "excluded": True}
        elif store in (it.get("maybe") or {}):
            ex.discard(store)
            it.setdefault("others", {})[store] = {k: v for k, v in it["maybe"].pop(store).items() if k != "excluded"}
        it["exclude"] = sorted(ex)
        best = min(it["others"].items(), key=lambda kv: kv[1]["line"], default=None)
        if best and best[1]["line"] < it["price"] - 0.05:
            it["cheaper_at"], it["saving"] = STORE_NAMES.get(best[0], best[0]), round(it["price"] - best[1]["line"], 2)
        else:
            it.pop("cheaper_at", None)
            it.pop("saving", None)
        stores = [s for s in self.coordinator.stores if s != store_key(r.get("store"))]
        r["summary"] = summarise(r["items"], stores)
        self._changed()
        return r

    async def async_delete(self, rid: str) -> None:
        from .compare import parse_item

        r = self.get(rid)
        self.receipts.remove(r)
        # Take its items back out of "Buy again".
        for name in r.get("bought", []):
            key = parse_item(name).query.lower()
            b = self.coordinator.bought.get(key)
            if b:
                b["count"] -= 1
                if b["count"] <= 0:
                    self.coordinator.bought.pop(key, None)
        self.coordinator._save()
        self.coordinator._list_changed_cb()
        self.coordinator._watch_changed()
        path = self._media_dir() / (r.get("image") or "")
        if r.get("image"):
            await self.hass.async_add_executor_job(lambda: path.unlink(missing_ok=True))
        self._changed()

    async def async_image(self, rid: str) -> str | None:
        """The receipt photo as a data URL (for the card)."""
        r = self.get(rid)
        if not r.get("image"):
            return None
        path = self._media_dir() / r["image"]

        def _read() -> bytes | None:
            return path.read_bytes() if path.exists() else None

        data = await self.hass.async_add_executor_job(_read)
        return "data:image/jpeg;base64," + base64.b64encode(data).decode() if data else None
