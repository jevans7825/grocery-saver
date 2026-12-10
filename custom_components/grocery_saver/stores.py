"""Supermarket search clients (Woolworths, Coles, Aldi, IGA).

These use the same public endpoints the stores' own websites call when you
search. They are unofficial and can change or be blocked without notice, so
every client fails soft: a problem marks that store as unavailable instead of
breaking the whole integration.
"""

from __future__ import annotations

import asyncio
import html as htmllib
import json
import logging
import re
from typing import Any
from urllib.parse import quote

import aiohttp

from .compare import Product
from .const import DEFAULT_IGA_STORE

_LOGGER = logging.getLogger(__name__)

BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-AU,en;q=0.9",
}
TIMEOUT = aiohttp.ClientTimeout(total=25)


class StoreError(Exception):
    """Raised when a store can't be searched (blocked, changed, offline)."""


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _coles_image(p: dict[str, Any]) -> str | None:
    uris = p.get("imageUris") or []
    uri = uris[0].get("uri") if uris and isinstance(uris[0], dict) else None
    if not uri:
        return None
    return uri if uri.startswith("http") else "https://productimages.coles.com.au/productimages" + uri


def _aldi_image(m: re.Match[str] | None) -> str | None:
    if not m:
        return None
    return htmllib.unescape(m.group(1)).replace("{width}", "306").replace("{slug}", "product")


class StoreClient:
    store = ""
    max_parallel = 2
    delay = 0.5  # seconds to wait after each request, to stay polite

    def __init__(self, session: aiohttp.ClientSession) -> None:
        self.session = session
        self._sem = asyncio.Semaphore(self.max_parallel)

    async def search(self, query: str) -> list[Product]:
        async with self._sem:
            try:
                return await self._search(query)
            except StoreError:
                raise
            except (aiohttp.ClientError, asyncio.TimeoutError) as err:
                raise StoreError(f"{self.store}: {type(err).__name__} {err}") from err
            except (KeyError, TypeError, ValueError) as err:
                raise StoreError(f"{self.store}: unexpected response ({err})") from err
            finally:
                await asyncio.sleep(self.delay)

    async def _search(self, query: str) -> list[Product]:  # pragma: no cover
        raise NotImplementedError


class Woolworths(StoreClient):
    store = "woolworths"
    base = "https://www.woolworths.com.au"

    def __init__(self, session: aiohttp.ClientSession) -> None:
        super().__init__(session)
        self._warm = False

    async def _warm_up(self) -> None:
        # The search API wants the cookies the home page sets.
        async with self.session.get(self.base + "/", headers=BROWSER_HEADERS, timeout=TIMEOUT) as r:
            await r.read()
        self._warm = True

    async def _search(self, query: str) -> list[Product]:
        if not self._warm:
            await self._warm_up()
        body = {
            "SearchTerm": query,
            "PageNumber": 1,
            "PageSize": 24,
            "SortType": "TraderRelevance",
            "Location": f"/shop/search/products?searchTerm={quote(query)}",
            "Filters": [],
            "IsSpecial": False,
            "IsRegisteredRewardCardPromotion": None,
        }
        headers = {
            **BROWSER_HEADERS,
            "Accept": "application/json, text/plain, */*",
            "Content-Type": "application/json",
            "Origin": self.base,
            "Referer": f"{self.base}/shop/search/products?searchTerm={quote(query)}",
        }
        for attempt in (1, 2):
            async with self.session.post(
                self.base + "/apis/ui/Search/products", json=body, headers=headers, timeout=TIMEOUT
            ) as r:
                if r.status in (401, 403) and attempt == 1:
                    await self._warm_up()
                    continue
                if r.status != 200:
                    raise StoreError(f"woolworths: HTTP {r.status}")
                data = await r.json(content_type=None)
                break
        out: list[Product] = []
        for group in data.get("Products") or []:
            for p in group.get("Products") or []:
                if p.get("Price") is None or not p.get("IsAvailable", True):
                    continue
                was = p.get("WasPrice")
                out.append(
                    Product(
                        store=self.store,
                        product_id=str(p.get("Stockcode")),
                        name=p.get("DisplayName") or p.get("Name") or "",
                        price=float(p["Price"]),
                        unit_price=p.get("CupString") or None,
                        was_price=float(was) if was and float(was) > float(p["Price"]) else None,
                        on_special=bool(p.get("IsOnSpecial")),
                        url=f"{self.base}/shop/productdetails/{p.get('Stockcode')}/{p.get('UrlFriendlyName') or ''}",
                        brand=p.get("Brand") or None,
                        image=p.get("MediumImageFile") or p.get("SmallImageFile") or None,
                    )
                )
                break  # first product of each group is the one shown
        return out


class Coles(StoreClient):
    store = "coles"
    base = "https://www.coles.com.au"
    # Coles' bot check trips on bursts, so go one at a time and slowly.
    max_parallel = 1
    delay = 3.0
    _next_re = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)

    def __init__(self, session: aiohttp.ClientSession) -> None:
        super().__init__(session)
        self._warm = False

    async def _warm_up(self) -> None:
        headers = {**BROWSER_HEADERS, "Accept": "text/html,application/xhtml+xml"}
        async with self.session.get(self.base + "/", headers=headers, timeout=TIMEOUT) as r:
            await r.read()
        self._warm = True

    async def _fetch(self, query: str) -> str | None:
        headers = {
            **BROWSER_HEADERS,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Referer": self.base + "/",
        }
        url = f"{self.base}/search/products?q={quote(query)}"
        async with self.session.get(url, headers=headers, timeout=TIMEOUT) as r:
            text = await r.text()
            if r.status not in (200, 403, 429):
                raise StoreError(f"coles: HTTP {r.status}")
        m = self._next_re.search(text)
        return m.group(1) if m else None

    async def _search(self, query: str) -> list[Product]:
        if not self._warm:
            await self._warm_up()
        raw = await self._fetch(query)
        if raw is None:
            # Coles' bot check refused the request. Don't retry; the coordinator
            # pauses Coles for a few hours and keeps the last prices.
            raise StoreError("coles: blocked by bot check (no page data)")
        data = json.loads(raw)
        results = data["props"]["pageProps"]["searchResults"]["results"]
        out: list[Product] = []
        for p in results:
            if p.get("_type") != "PRODUCT":
                continue
            pricing = p.get("pricing") or {}
            now = pricing.get("now")
            if now is None:
                continue
            full = " ".join(x for x in (p.get("brand"), p.get("name"), p.get("size")) if x)
            was = pricing.get("was")
            out.append(
                Product(
                    store=self.store,
                    product_id=str(p.get("id")),
                    name=full,
                    price=float(now),
                    unit_price=(pricing.get("comparable") or "").replace("/ ", "/") or None,
                    was_price=float(was) if was and float(was) > float(now) else None,
                    on_special=bool(was and float(was) > float(now)) or bool(pricing.get("promotionType")),
                    url=f"{self.base}/product/{_slug(full)}-{p.get('id')}",
                    brand=p.get("brand") or None,
                    image=_coles_image(p),
                )
            )
        return out


class Aldi(StoreClient):
    store = "aldi"
    base = "https://www.aldi.com.au"
    _tile_split = re.compile(r'<div[^>]*class="product-tile[ "]')
    _href = re.compile(r'href="(/product/[^"]+)"')
    _img = re.compile(r'<img[^>]*?\ssrc="(https?://[^"]+)"', re.S)
    _brand = re.compile(r'product-tile__brandname[^>]*>\s*<p[^>]*>(.*?)</p>', re.S)
    _name = re.compile(r'product-tile__name[^>]*>\s*<p[^>]*>(.*?)</p>', re.S)
    _cmp = re.compile(r'product-tile__comparison-price[^>]*>\s*<p[^>]*>(.*?)</p>', re.S)
    _price = re.compile(r'base-price__regular[^>]*>\s*<span[^>]*>\s*\$?([\d.,]+)', re.S)
    _was = re.compile(r'base-price__was[^>]*>.*?\$([\d.,]+)', re.S)

    async def _search(self, query: str) -> list[Product]:
        headers = {**BROWSER_HEADERS, "Accept": "text/html,application/xhtml+xml"}
        url = f"{self.base}/results?q={quote(query)}"
        async with self.session.get(url, headers=headers, timeout=TIMEOUT) as r:
            text = await r.text()
            if r.status != 200:
                raise StoreError(f"aldi: HTTP {r.status}")
        return self.parse(text)

    @classmethod
    def parse(cls, text: str) -> list[Product]:
        out: list[Product] = []
        seen: set[str] = set()
        chunks = cls._tile_split.split(text)[1:]
        if not chunks and "product-tile" not in text and "results" not in text:
            raise StoreError("aldi: page layout changed (no product tiles)")
        for chunk in chunks:
            chunk = chunk[:6000]
            href = cls._href.search(chunk)
            price = cls._price.search(chunk)
            name = cls._name.search(chunk)
            if not (href and price and name):
                continue
            pid = href.group(1).rsplit("-", 1)[-1].lstrip("0") or href.group(1)
            if pid in seen:
                continue
            seen.add(pid)
            brand = cls._brand.search(chunk)
            cmp_ = cls._cmp.search(chunk)
            was = cls._was.search(chunk)
            clean = lambda s: htmllib.unescape(re.sub(r"<[^>]+>", "", s)).strip()  # noqa: E731
            brand_txt = " ".join(w[:1].upper() + w[1:].lower() for w in clean(brand.group(1)).split()) if brand else ""
            full = " ".join(x for x in (brand_txt, clean(name.group(1))) if x)
            value = float(price.group(1).replace(",", ""))
            was_v = float(was.group(1).replace(",", "")) if was else None
            out.append(
                Product(
                    store="aldi",
                    product_id=pid,
                    name=full,
                    price=value,
                    unit_price=clean(cmp_.group(1)).strip("()") if cmp_ else None,
                    was_price=was_v if was_v and was_v > value else None,
                    on_special=bool(was_v and was_v > value),
                    url=cls.base + href.group(1),
                    brand=brand_txt or None,
                    image=_aldi_image(cls._img.search(chunk)),
                )
            )
        return out


def _iga_unit(text: str | None) -> str | None:
    """"$3.50/l" -> "$3.50 / 1L", "$0.60/100ml" -> "$0.60 / 100ml", "$1.13 each" -> "$1.13 / 1EA"."""
    text = (text or "").strip()
    if not text:
        return None
    m = re.match(r"^\$?([\d.,]+)\s*(?:/\s*(\d*)\s*([a-z]+)|(each|ea))$", text, re.I)
    if not m:
        return text
    if m.group(4):
        return f"${m.group(1)} / 1EA"
    unit = m.group(3)
    unit = "L" if unit.lower() == "l" else unit.lower()
    return f"${m.group(1)} / {m.group(2) or 1}{unit}"


IGA_PRODUCE_PACK = re.compile(r"\b(?:punnet|bunch|loose|each)\b", re.I)
IGA_PRODUCE_MAX = 20.0
IGA_IMAGES = "https://cdn.metcash.media/image/upload/f_auto,c_limit,w_320,q_auto/igashop/images"


class IGA(StoreClient):
    """IGA Shop Online. Prices are set per store, so this searches one store.

    Only items on the list or watch list are looked up, same as the others.
    """

    store = "iga"
    base = "https://www.igashop.com.au"

    def __init__(self, session: aiohttp.ClientSession, store_id: str | None = None) -> None:
        super().__init__(session)
        self.store_id = str(store_id or DEFAULT_IGA_STORE).strip()

    async def _search(self, query: str) -> list[Product]:
        headers = {**BROWSER_HEADERS, "Accept": "application/json"}
        url = f"{self.base}/api/storefront/stores/{quote(self.store_id)}/search"
        params = {"q": query[:50], "take": "24", "misspelling": "true"}
        async with self.session.get(url, params=params, headers=headers, timeout=TIMEOUT) as r:
            if r.status == 404:
                raise StoreError(f"iga: store {self.store_id} not found")
            if r.status != 200:
                raise StoreError(f"iga: HTTP {r.status}")
            data = await r.json(content_type=None)
        return self.parse(data)

    @classmethod
    def parse(cls, data: dict[str, Any]) -> list[Product]:
        if not isinstance(data, dict) or "items" not in data:
            raise StoreError("iga: unexpected response (no items)")
        out: list[Product] = []
        for p in data.get("items") or []:
            if not p.get("available", True):
                continue
            price = p.get("priceNumeric")
            if price is None:
                continue
            price = float(price)
            if price <= 0:
                continue
            name = (p.get("name") or "").strip()
            brand = (p.get("brand") or "").strip()
            if price >= IGA_PRODUCE_MAX and not p.get("pricePerUnit") and IGA_PRODUCE_PACK.search(name):
                # Some stores list loose produce at a nonsense price (a $40 punnet of chillies). Skip it so
                # the other stores' price is used instead of wrecking a recipe's cost.
                continue
            size = p.get("unitOfSize") or {}
            amount, abbr = size.get("size"), (size.get("abbreviation") or "").strip()
            if amount and abbr and not re.search(r"\d\s*" + re.escape(abbr) + r"\b", name, re.I):
                num = f"{float(amount):g}"
                name = f"{name} {num}{'L' if abbr.lower() == 'l' else abbr}"
            elif amount and (size.get("type") == "each") and float(amount) > 1 and not re.search(r"\d", name):
                name = f"{name} {float(amount):g} pack"
            if brand and not name.lower().startswith(brand.lower()):
                name = f"{brand} {name}"
            tpr = p.get("tprPrice") or []
            label = (p.get("priceLabel") or "").strip()
            was = p.get("wasPriceNumeric") or p.get("wasPrice")
            try:
                was_v = float(str(was).replace("$", "").replace(",", "")) if was else None
            except ValueError:
                was_v = None
            on_special = p.get("priceSource") == "tpr" and bool(label or any(t.get("effectiveUntil") for t in tpr if isinstance(t, dict)))
            pid = str(p.get("productId") or p.get("sku") or "")
            unit = _iga_unit(p.get("pricePerUnit"))
            out.append(
                Product(
                    store="iga",
                    product_id=pid,
                    name=name,
                    price=price,
                    unit_price=unit,
                    was_price=was_v if was_v and was_v > price else None,
                    on_special=on_special or bool(was_v and was_v > price),
                    url=f"{cls.base}/product/{_slug(p.get('name') or name)}-{pid}",
                    brand=brand or None,
                    image=f"{IGA_IMAGES}/{pid}" if pid else None,
                )
            )
        return out


CLIENTS: dict[str, type[StoreClient]] = {"woolworths": Woolworths, "coles": Coles, "aldi": Aldi, "iga": IGA}


async def search_all(clients: dict[str, StoreClient], query: str) -> dict[str, Any]:
    """Search every store for one query. Returns {store: [Product] | StoreError}."""
    names = list(clients)
    res = await asyncio.gather(*(clients[n].search(query) for n in names), return_exceptions=True)
    return dict(zip(names, res))
