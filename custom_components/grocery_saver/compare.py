"""Pure logic for Grocery Saver: item parsing, product matching and basket maths.

No Home Assistant or network imports here, so it can be unit tested on its own.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import re
from typing import Any

STORE_NAMES = {"woolworths": "Woolworths", "coles": "Coles", "aldi": "Aldi"}

STOPWORDS = {"the", "a", "an", "of", "and", "for", "with", "pack", "x"}
_UNITS = r"(ml|l|g|kg|pk|pack|ea|each)"


@dataclass
class Product:
    """One product as returned by a store search."""

    store: str
    product_id: str
    name: str
    price: float
    unit_price: str | None = None
    was_price: float | None = None
    on_special: bool = False
    url: str | None = None
    brand: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ListItem:
    """A shopping list line parsed into a search term and quantity."""

    raw: str
    query: str
    qty: int = 1
    uid: str | None = None
    pins: dict[str, str] = field(default_factory=dict)


_QTY_PATTERNS = [
    re.compile(r"^\s*(\d{1,2})\s*[x×]\s+(.+)$", re.I),  # "2 x milk", "2x milk"
    re.compile(r"^(.+?)\s+[x×]\s*(\d{1,2})\s*$", re.I),  # "milk x2", "milk x 2"
    re.compile(r"^(.+?)\s*\((\d{1,2})\)\s*$"),  # "milk (2)"
]
_PIN_RE = re.compile(r"\b(woolworths|woolies|coles|aldi)\s*[:=]\s*(\d+)", re.I)


def parse_item(summary: str, description: str | None = None, uid: str | None = None) -> ListItem:
    """Split "2 x Milk 2L" into query "Milk 2L" and qty 2.

    The item description may pin exact products, e.g. "coles=439693 woolworths=888137".
    """
    text = summary.strip()
    qty = 1
    for idx, pattern in enumerate(_QTY_PATTERNS):
        m = pattern.match(text)
        if m:
            if idx == 0:
                qty, text = int(m.group(1)), m.group(2)
            else:
                text, qty = m.group(1), int(m.group(2))
            break
    pins: dict[str, str] = {}
    if description:
        for store, pid in _PIN_RE.findall(description):
            store = store.lower()
            pins["woolworths" if store == "woolies" else store] = pid
    return ListItem(raw=summary, query=text.strip(), qty=max(qty, 1), uid=uid, pins=pins)


def _normalise(text: str) -> str:
    text = text.lower().replace("&", " and ")
    # "2 l" / "2 L" / "2litre" -> "2l"; "500 g" -> "500g"
    text = re.sub(r"litres?|liters?", "l", text)
    text = re.sub(r"(\d+(?:\.\d+)?)\s*" + _UNITS + r"\b", r"\1\2", text)
    return re.sub(r"[^a-z0-9.]+", " ", text).strip()


def query_tokens(query: str) -> list[str]:
    return [t for t in _normalise(query).split() if t.isdigit() or (t not in STOPWORDS and len(t) > 1)]


def _token_in(token: str, words: set[str], text: str) -> bool:
    if token in words:
        return True
    # tolerate plurals: "bananas" vs "banana", "eggs" vs "egg"
    if token.endswith("s") and token[:-1] in words:
        return True
    if token + "s" in words:
        return True
    return len(token) >= 5 and token in text


# Words that turn a basic item into a different product ("bananas" vs
# "banana yogurt pouch"). A product with one of these is rejected unless the
# list item mentions it too.
FORM_WORDS = {
    "yogurt", "yoghurt", "pouch", "pouches", "smoothie", "juice", "flavoured", "flavour",
    "chips", "bread", "cake", "cakes", "muffin", "muffins", "snack", "snacks", "bar", "bars",
    "pasta", "pappardelle", "fettuccine", "noodles", "sauce", "custard", "powder", "dried",
    "baby", "kids", "lollies", "cordial", "ice", "frozen", "puree", "jam", "spread",
}


# Extra words rejected when the list item is a single word, so "milk" doesn't
# match "milk chocolate" and "nutella" doesn't match "Nutella B-ready biscuits".
SINGLE_WORD_FORM_WORDS = {
    "biscuit", "biscuits", "cookie", "cookies", "chocolate", "cereal", "drink", "drinks",
    "milk", "cream", "crackers", "wafer", "wafers", "ready", "pods", "capsules", "bites",
}


def _is_size(token: str) -> bool:
    return any(ch.isdigit() for ch in token)


def match_score(query: str, product_name: str) -> float:
    """Share of query tokens found in the product name (0..1).

    Returns 0 when a size/number in the query (2l, 1.2kg, 12) is missing from the
    product, or when the product is a different form of the item (see FORM_WORDS).
    """
    tokens = query_tokens(query)
    if not tokens:
        return 0.0
    text = _normalise(product_name)
    words = set(text.split())
    for t in tokens:
        if _is_size(t) and t not in words:
            return 0.0
    qwords = set(tokens) | {t[:-1] for t in tokens if t.endswith("s")} | {t + "s" for t in tokens}
    if any(w in FORM_WORDS and w not in qwords for w in words):
        return 0.0
    if len(tokens) == 1 and any(w in SINGLE_WORD_FORM_WORDS and w not in qwords for w in words):
        return 0.0
    hits = sum(1 for t in tokens if _token_in(t, words, text))
    return hits / len(tokens)


def pick_product(item: ListItem, results: list[Product], store: str) -> Product | None:
    """Choose the product to price an item at one store.

    Pinned id wins. Otherwise: among the store's most relevant results, keep the
    ones that contain every word of the list item and take the cheapest. Items
    of four or more words may miss one word (never a size or number).
    """
    priced = [p for p in results if p.price is not None and p.price > 0]
    pin = item.pins.get(store)
    if pin:
        for p in priced:
            if p.product_id == pin:
                return p
    top = priced[:12]
    n = len(query_tokens(item.query))
    thresholds = (1.0, (n - 1) / n) if n >= 4 else (1.0,)
    for threshold in thresholds:
        good = [p for p in top if match_score(item.query, p.name) >= threshold - 1e-9]
        if good:
            return min(good, key=lambda p: p.price)
    return None


def build_basket(
    items: list[ListItem], matches: dict[str, dict[str, Product | None]], stores: list[str]
) -> dict[str, Any]:
    """Work out per-store totals, the cheapest split and the savings.

    matches[item.raw][store] -> Product or None.
    """
    n = len(items)
    store_totals = {s: 0.0 for s in stores}
    store_priced = {s: 0 for s in stores}
    store_specials = {s: 0 for s in stores}
    split_total = 0.0
    split_by_store: dict[str, list[dict[str, Any]]] = {s: [] for s in stores}
    rows: list[dict[str, Any]] = []
    unpriced: list[str] = []
    specials: list[dict[str, Any]] = []
    priced_everywhere: list[ListItem] = []

    for item in items:
        per_store = matches.get(item.raw, {})
        prices: dict[str, Any] = {}
        best: Product | None = None
        for s in stores:
            p = per_store.get(s)
            if p is None:
                continue
            line = round(p.price * item.qty, 2)
            store_totals[s] += line
            store_priced[s] += 1
            if p.on_special:
                store_specials[s] += 1
            prices[s] = {
                "name": p.name,
                "price": p.price,
                "line": line,
                "unit": p.unit_price,
                "was": p.was_price,
                "special": p.on_special,
                "url": p.url,
            }
            if best is None or p.price < best.price:
                best = p
        row: dict[str, Any] = {
            "item": item.query,
            "qty": item.qty,
            "prices": prices,
            "cheapest": best.store if best else None,
            "best_price": round(best.price * item.qty, 2) if best else None,
        }
        if len(prices) >= 2:
            vals = [v["line"] for v in prices.values()]
            row["save"] = round(max(vals) - min(vals), 2)
        else:
            row["save"] = 0.0
        if best is None:
            unpriced.append(item.query)
        else:
            split_total += best.price * item.qty
            split_by_store[best.store].append(
                {"item": item.query, "qty": item.qty, "name": best.name, "line": row["best_price"],
                 "special": best.on_special, "url": best.url}
            )
            if best.on_special:
                specials.append({"item": item.query, "store": best.store, "name": best.name,
                                 "price": best.price, "was": best.was_price})
        if len(prices) == len(stores):
            priced_everywhere.append(item)
        rows.append(row)

    # Best single store: covers the most items, then cheapest.
    best_single = None
    if stores and any(store_priced.values()):
        best_single = max(stores, key=lambda s: (store_priced[s], -store_totals[s]))

    # Like-for-like: items every store priced, so totals compare fairly.
    like_for_like = {s: 0.0 for s in stores}
    for item in priced_everywhere:
        for s in stores:
            like_for_like[s] += matches[item.raw][s].price * item.qty

    # Saving from splitting, measured on the items the best single store covers.
    savings_vs_single = 0.0
    if best_single:
        for item in items:
            per_store = matches.get(item.raw, {})
            own = per_store.get(best_single)
            if own is None:
                continue
            cheapest = min(p.price for p in per_store.values() if p is not None)
            savings_vs_single += (own.price - cheapest) * item.qty

    stores_used = [s for s in stores if split_by_store[s]]
    return {
        "items_total": n,
        "items_priced": n - len(unpriced),
        "unpriced": unpriced,
        "split_total": round(split_total, 2),
        "split_by_store": split_by_store,
        "stores_used": stores_used,
        "store_totals": {s: round(v, 2) for s, v in store_totals.items()},
        "store_priced": store_priced,
        "store_specials": store_specials,
        "best_single": best_single,
        "savings_vs_single": round(savings_vs_single, 2),
        "like_for_like": {s: round(v, 2) for s, v in like_for_like.items()},
        "like_for_like_count": len(priced_everywhere),
        "specials": specials,
        "rows": rows,
    }


HOUSE_BRAND_WORDS = ("woolworths", "coles", "macro", "essentials", "homebrand", "smart buy")


def list_name_for(product: Product) -> str:
    """Name to put on the shopping list for a product picked from search.

    Store house brands are dropped ("Woolworths Full Cream Milk 2L" becomes
    "Full Cream Milk 2L") so the other stores can match their own equivalent.
    Aldi sells almost only its own brands, so its brand is always dropped.
    Name brands are kept ("Arnott's Tim Tam Original 200g").
    """
    name = product.name.strip()
    brand = (product.brand or "").strip()
    house = product.store == "aldi" or any(w in brand.lower() for w in HOUSE_BRAND_WORDS)
    if not brand:
        first = name.split(" ", 1)[0].lower()
        house = house or first in ("woolworths", "coles")
        brand = name.split(" ", 1)[0] if house else ""
    if house and brand and name.lower().startswith(brand.lower()):
        name = name[len(brand):].strip(" -")
    return name


def rank_search(query: str, per_store: dict[str, list[Product]], limit: int = 12) -> list[Product]:
    """Merge search results from every store: relevant ones first, cheapest first."""
    out: list[Product] = []
    for store, products in per_store.items():
        good = [p for p in products[:15] if p.price and match_score(query, p.name) >= 1.0 - 1e-9]
        if not good:
            good = [p for p in products[:4] if p.price]
        out.extend(good[:6])
    out.sort(key=lambda p: p.price)
    return out[:limit]
