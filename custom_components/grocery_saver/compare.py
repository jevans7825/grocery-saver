"""Pure logic for Grocery Saver: item parsing, product matching and basket maths.

No Home Assistant or network imports here, so it can be unit tested on its own.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, replace
import re
from typing import Any

STORE_NAMES = {"woolworths": "Woolworths", "coles": "Coles", "aldi": "Aldi", "iga": "IGA"}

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
    image: str | None = None
    # Set by pick_product when the exact size wasn't available:
    size_note: str | None = None  # e.g. "2L, not 3L"
    similar: bool = False  # loose match: not every word of the list item was found
    equiv: float | None = None  # price scaled to the size asked for

    @property
    def compare_price(self) -> float:
        """Price used to compare stores: the size-adjusted one if sizes differ."""
        return self.equiv if self.equiv is not None else self.price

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
_PIN_RE = re.compile(r"\b(woolworths|woolies|coles|aldi|iga)\s*[:=]\s*(\d+)", re.I)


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
    "baby", "kids", "lollies", "cordial", "ice", "frozen", "puree",
    # different product made from the item: "tomato" isn't "tomato paste"
    "paste", "mix", "kernels", "popping", "shredded", "grated", "diced", "seasoning", "soup",
    "stock", "concentrate", "relish", "chutney", "pickled", "canned", "tinned",
}


# Extra words rejected when the list item is a single word, so "milk" doesn't
# match "milk chocolate" and "nutella" doesn't match "Nutella B-ready biscuits".
SINGLE_WORD_FORM_WORDS = {
    "biscuit", "biscuits", "cookie", "cookies", "chocolate", "cereal", "drink", "drinks",
    "milk", "cream", "crackers", "wafer", "wafers", "ready", "pods", "capsules", "bites",
    "croissant", "croissants", "go",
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


_SIZE_RE = re.compile(
    r"(?:(\d+)\s*[x×]\s*)?(\d+(?:\.\d+)?)\s*(ml|l|litres?|liters?|g|kg|pk|pack|ea|each)\b", re.I
)
_UNIT = {"ml": ("ml", 1), "l": ("ml", 1000), "litre": ("ml", 1000), "litres": ("ml", 1000), "liter": ("ml", 1000),
         "liters": ("ml", 1000), "g": ("g", 1), "kg": ("g", 1000), "pk": ("ea", 1), "pack": ("ea", 1),
         "ea": ("ea", 1), "each": ("ea", 1)}


def parse_sizes(text: str) -> dict[str, float]:
    """Sizes in a name, by family: {"ml": 2000} for "2L", {"g": 2250} for "6 x 375g"."""
    out: dict[str, float] = {}
    for mult, amount, unit in _SIZE_RE.findall(text):
        fam, factor = _UNIT[unit.lower()]
        value = float(amount) * factor * (int(mult) if mult else 1)
        if value > 0:
            out.setdefault(fam, value)
    return out


def _fmt_size(fam: str, value: float) -> str:
    if fam == "ml":
        return f"{value / 1000:g}L" if value >= 1000 else f"{value:g}ml"
    if fam == "g":
        return f"{value / 1000:g}kg" if value >= 1000 else f"{value:g}g"
    return f"{value:g} pack"


def _by_unit_price(item: ListItem, candidates: list[Product], similar: bool) -> Product | None:
    """Pick the best value among candidates, adjusting for size where the list
    item names one. Exact size first; otherwise closest size (0.25x to 4x)
    compared per L / kg / each."""
    if not candidates:
        return None
    want = parse_sizes(item.query)
    if not want:
        return replace(min(candidates, key=lambda p: p.price), similar=similar)
    exact, scaled = [], []
    for p in candidates:
        have = parse_sizes(p.name)
        for fam, amount in want.items():
            if fam in have:
                if abs(have[fam] - amount) < 1e-6:
                    exact.append(p)
                elif 0.25 <= have[fam] / amount <= 4:
                    scaled.append((p.price / have[fam], p, fam, have[fam]))
                break
    if exact:
        return replace(min(exact, key=lambda p: p.price), similar=similar)
    if not scaled:
        return None
    per_unit, p, fam, have_amount = min(scaled, key=lambda t: t[0])
    return replace(
        p,
        similar=similar,
        equiv=round(per_unit * want[fam], 2),
        size_note=f"{_fmt_size(fam, have_amount)}, not {_fmt_size(fam, want[fam])}",
    )


def _closest_size(item: ListItem, priced: list[Product]) -> Product | None:
    """No product in the exact size: products with every other word, closest size."""
    words = " ".join(t for t in query_tokens(item.query) if not _is_size(t))
    if not words or not parse_sizes(item.query):
        return None
    cands = [p for p in priced[:12] if match_score(words, p.name) >= 1.0 - 1e-9]
    return _by_unit_price(item, cands, similar=False)


def loose_match(query: str, product_name: str) -> bool:
    """Looser test for stores with short names ("Ferrero Nutella 900g" for
    "Nutella Hazelnut Chocolate Spread 1kg"). The first word of the item must be
    there, and either half the item's words are in the product or half the
    product's words are in the item. Different product forms are still rejected."""
    tokens = [t for t in query_tokens(query) if not _is_size(t)]
    if len(tokens) < 2:
        return False
    text = _normalise(product_name)
    words = set(text.split())
    if not _token_in(tokens[0], words, text):
        return False
    qwords = set(tokens) | {t[:-1] for t in tokens if t.endswith("s")} | {t + "s" for t in tokens}
    if any(w in (FORM_WORDS | SINGLE_WORD_FORM_WORDS) and w not in qwords for w in words):
        return False
    forward = sum(1 for t in tokens if _token_in(t, words, text)) / len(tokens)
    pwords = [w for w in text.split() if not _is_size(w) and w not in STOPWORDS and len(w) > 1]
    qtext = " ".join(tokens)
    reverse = (sum(1 for w in pwords if _token_in(w, set(tokens), qtext)) / len(pwords)) if pwords else 0
    return forward >= 0.5 or reverse >= 0.5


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
    closest = _closest_size(item, priced)
    if closest:
        return closest
    # Last resort: similar product among the store's most relevant few
    loose = [p for p in priced[:6] if loose_match(item.query, p.name)]
    return _by_unit_price(item, loose, similar=True)


def build_basket(
    items: list[ListItem],
    matches: dict[str, dict[str, Product | None]],
    stores: list[str],
    verdicts: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Work out per-store totals, the cheapest split and the savings.

    matches[item.raw][store] -> Product or None.
    verdicts["store:id"] -> price_verdict() result.
    """
    verdicts = verdicts or {}
    n = len(items)
    store_totals = {s: 0.0 for s in stores}
    store_priced = {s: 0 for s in stores}
    store_specials = {s: 0 for s in stores}
    # Totals are for the amounts on your list: a smaller pack (e.g. 49g when you
    # want 180g) is scaled up, so a store can't look cheap by selling less.
    store_shelf = {s: 0.0 for s in stores}
    store_adjusted = {s: 0 for s in stores}
    split_total = 0.0
    split_by_store: dict[str, list[dict[str, Any]]] = {s: [] for s in stores}
    rows: list[dict[str, Any]] = []
    unpriced: list[str] = []
    specials: list[dict[str, Any]] = []
    fake_specials: list[dict[str, Any]] = []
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
            store_totals[s] += p.compare_price * item.qty
            store_shelf[s] += line
            if p.equiv is not None:
                store_adjusted[s] += 1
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
                "id": p.product_id,
                "size_note": p.size_note,
                "similar": p.similar,
                "equiv": round(p.equiv * item.qty, 2) if p.equiv is not None else None,
                **{k: v for k, v in verdicts.get(f"{p.store}:{p.product_id}", {}).items()
                   if k in ("verdict", "usual", "low", "reason")},
            }
            if best is None or p.compare_price < best.compare_price:
                best = p
        row: dict[str, Any] = {
            "item": item.query,
            "qty": item.qty,
            "prices": prices,
            "cheapest": best.store if best else None,
            "best_price": round(best.price * item.qty, 2) if best else None,
        }
        if len(prices) >= 2:
            vals = [v["equiv"] if v.get("equiv") is not None else v["line"] for v in prices.values()]
            row["save"] = round(max(vals) - min(vals), 2)
        else:
            row["save"] = 0.0
        if best is None:
            unpriced.append(item.query)
        else:
            split_total += best.compare_price * item.qty
            split_by_store[best.store].append(
                {"item": item.query, "qty": item.qty, "name": best.name, "line": row["best_price"],
                 "special": best.on_special, "url": best.url, "image": best.image, "size_note": best.size_note,
                 "similar": best.similar}
            )
            v = verdicts.get(f"{best.store}:{best.product_id}", {})
            row["verdict"] = v.get("verdict")
            split_by_store[best.store][-1]["verdict"] = v.get("verdict")
            if best.on_special or v.get("verdict") in ("great", "good"):
                specials.append({"item": item.query, "store": best.store, "name": best.name,
                                 "price": best.price, "was": best.was_price,
                                 "verdict": v.get("verdict", "new"), "reason": v.get("reason"),
                                 "usual": v.get("usual")})
        # Specials that aren't real deals, at any store
        for s_, d in prices.items():
            if d.get("verdict") == "not_a_deal":
                fake_specials.append({"item": item.query, "store": s_, "name": d["name"],
                                      "price": d["price"], "was": d["was"], "reason": d.get("reason")})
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
            like_for_like[s] += matches[item.raw][s].compare_price * item.qty

    # Saving from splitting, measured on the items the best single store covers.
    savings_vs_single = 0.0
    if best_single:
        for item in items:
            per_store = matches.get(item.raw, {})
            own = per_store.get(best_single)
            if own is None:
                continue
            cheapest = min(p.compare_price for p in per_store.values() if p is not None)
            savings_vs_single += (own.compare_price - cheapest) * item.qty

    stores_used = [s for s in stores if split_by_store[s]]
    return {
        "items_total": n,
        "items_priced": n - len(unpriced),
        "unpriced": unpriced,
        "split_total": round(split_total, 2),
        "split_by_store": split_by_store,
        "stores_used": stores_used,
        "store_totals": {s: round(v, 2) for s, v in store_totals.items()},
        "store_shelf_totals": {s: round(v, 2) for s, v in store_shelf.items()},
        "store_adjusted": store_adjusted,
        "store_priced": store_priced,
        "store_specials": store_specials,
        "best_single": best_single,
        "savings_vs_single": round(savings_vs_single, 2),
        "like_for_like": {s: round(v, 2) for s, v in like_for_like.items()},
        "like_for_like_count": len(priced_everywhere),
        "specials": specials,
        "fake_specials": fake_specials,
        "rows": rows,
    }


HOUSE_BRAND_WORDS = ("woolworths", "coles", "macro", "essentials", "homebrand", "smart buy",
                     "community co", "black & gold", "black and gold")
HOUSE_BRANDS_EXACT = ("iga", "iga signature", "signature")


def list_name_for(product: Product) -> str:
    """Name to put on the shopping list for a product picked from search.

    Store house brands are dropped ("Woolworths Full Cream Milk 2L" becomes
    "Full Cream Milk 2L") so the other stores can match their own equivalent.
    Aldi sells almost only its own brands, so its brand is always dropped.
    Name brands are kept ("Arnott's Tim Tam Original 200g").
    """
    name = product.name.strip()
    brand = (product.brand or "").strip()
    house = (product.store == "aldi" or any(w in brand.lower() for w in HOUSE_BRAND_WORDS)
             or brand.lower() in HOUSE_BRANDS_EXACT)
    if not brand:
        first = name.split(" ", 1)[0].lower()
        house = house or first in ("woolworths", "coles", "iga")
        brand = name.split(" ", 1)[0] if house else ""
    if house and brand and name.lower().startswith(brand.lower()):
        name = name[len(brand):].strip(" -")
    return name


def rank_search(query: str, per_store: dict[str, list[Product]], limit: int = 60) -> list[Product]:
    """Merge search results from every store: relevant ones first, cheapest first."""
    out: list[Product] = []
    for store, products in per_store.items():
        good = [p for p in products[:30] if p.price and match_score(query, p.name) >= 1.0 - 1e-9]
        if not good:
            # Nothing has every word: show near misses that share the main words
            # (never results that only share a size like "1kg").
            words = [t for t in query_tokens(query) if not _is_size(t)]
            good = [p for p in products[:8] if p.price and words
                    and match_score(" ".join(words), p.name) >= 1.0 - 1e-9][:3]
        out.extend(good[:24])
    out.sort(key=lambda p: p.price)
    return out[:limit]


# ---------------------------------------------------------------------------
# Price history: is a "special" really a good price?
# ---------------------------------------------------------------------------

MIN_DAYS_FOR_VERDICT = 21
WINDOW_DAYS = 90


def record_price(history: dict[str, Any], product: Product, today: str) -> None:
    """Remember a product's price. Stores only change points: [date, price, was]."""
    key = f"{product.store}:{product.product_id}"
    h = history.setdefault(key, {"name": product.name, "first": today, "points": []})
    h["name"] = product.name
    h["last"] = today
    pts = h["points"]
    if not pts or pts[-1][1] != product.price:
        pts.append([today, product.price, product.was_price])


def prune_history(history: dict[str, Any], cutoff: str) -> None:
    """Drop products not seen since cutoff, and change points older than cutoff
    (keeping the last old one so the price at the cutoff is still known)."""
    for key in list(history):
        h = history[key]
        if h.get("last", "") < cutoff:
            del history[key]
            continue
        pts = h["points"]
        old = [p for p in pts if p[0] < cutoff]
        if len(old) > 1:
            h["points"] = old[-1:] + [p for p in pts if p[0] >= cutoff]


def _days_between(a: str, b: str) -> int:
    from datetime import date

    return (date.fromisoformat(b) - date.fromisoformat(a)).days


def price_verdict(history: dict[str, Any], product: Product, today: str) -> dict[str, Any]:
    """Judge the current price against what we've seen over the last 90 days.

    usual  = the price it sat at for the most days in the window
    low    = lowest price in the window
    verdict: great (lowest in 90 days and below usual), good (below usual),
             not_a_deal (marked special but not below usual, or was-price never seen),
             normal, new (not enough history yet)
    """
    key = f"{product.store}:{product.product_id}"
    h = history.get(key)
    if not h or not h["points"]:
        return {"verdict": "new", "tracked_days": 0}
    tracked = _days_between(h["first"], today)
    # Turn change points into (price, days held) within the window
    from datetime import date, timedelta

    start = (date.fromisoformat(today) - timedelta(days=WINDOW_DAYS)).isoformat()
    pts = h["points"]
    durations: dict[float, int] = {}
    seen_prices: list[float] = []
    for i, (d, price, _was) in enumerate(pts):
        end = pts[i + 1][0] if i + 1 < len(pts) else today
        d0 = max(d, start)
        if end < start:
            continue
        held = max(_days_between(d0, end), 0)
        if i + 1 == len(pts):
            held += 1  # count today
        durations[price] = durations.get(price, 0) + held
        seen_prices.append(price)
    if not durations:
        return {"verdict": "new", "tracked_days": tracked}
    usual = max(durations.items(), key=lambda kv: (kv[1], kv[0]))[0]
    low = min(seen_prices)
    high = max(seen_prices)
    out: dict[str, Any] = {"usual": usual, "low": low, "high": high, "tracked_days": tracked}
    cur = product.price
    if tracked < MIN_DAYS_FOR_VERDICT:
        out["verdict"] = "new"
        return out
    if product.was_price and product.was_price > high + 0.005 and cur >= usual - 0.005:
        out["verdict"] = "not_a_deal"
        out["reason"] = f"'was' ${product.was_price:.2f} but it's usually ${usual:.2f}"
    elif cur < usual - 0.005 and cur <= low + 0.005:
        out["verdict"] = "great"
        out["reason"] = f"lowest in {min(tracked, WINDOW_DAYS)} days (usually ${usual:.2f})"
    elif cur < usual - 0.005:
        out["verdict"] = "good"
        out["reason"] = f"below usual ${usual:.2f} (low ${low:.2f})"
    elif product.on_special:
        out["verdict"] = "not_a_deal"
        out["reason"] = f"marked special but usually ${usual:.2f}"
    else:
        out["verdict"] = "normal"
    return out


def _fmt_day(iso: str) -> str:
    from datetime import date

    d = date.fromisoformat(iso)
    return f"{d.day} {d.strftime('%b')}"


def buy_advice(h: dict[str, Any], store: str, today: str) -> dict[str, Any]:
    """When to buy one product, from its price history.

    h = history entry {"name", "first", "points": [[date, price, was], ...]}.
    Returns now/usual/low/high, the dates it dropped below its usual price,
    and advice: {"kind": buy|wait|steady|learning, "text"}.
    """
    from datetime import date, timedelta

    pts = h.get("points") or []
    if not pts:
        return {"advice": {"kind": "learning", "text": "No prices recorded yet."}}
    cur, was = pts[-1][1], pts[-1][2]
    v = price_verdict({f"{store}:x": h}, Product(store, "x", h.get("name", ""), cur, was_price=was,
                                                        on_special=bool(was)), today)
    usual = v.get("usual", cur)
    low = v.get("low", cur)
    tracked = v.get("tracked_days", 0)
    drops: list[str] = []
    prev = None
    for d, price, _was in pts:
        below = price < usual - 0.005
        if below and (prev is None or prev >= usual - 0.005):
            drops.append(d)
        prev = price
    out: dict[str, Any] = {"now": cur, "was": was, "usual": usual, "low": low, "high": v.get("high", cur),
                           "tracked_days": tracked, "first": h.get("first"), "drops": drops,
                           "verdict": v.get("verdict")}
    gap = None
    if len(drops) >= 2:
        days = [_days_between(a, b) for a, b in zip(drops, drops[1:])]
        gap = round(sum(days) / len(days))
        out["every_days"] = gap
    if cur < usual - 0.005:
        text = f"Buy now: ${cur:.2f}, usually ${usual:.2f}"
        if cur <= low + 0.005:
            text += " (lowest seen)"
        out["advice"] = {"kind": "buy", "text": text}
    elif gap:
        nxt = (date.fromisoformat(drops[-1]) + timedelta(days=gap)).isoformat()
        when = "any day now" if nxt <= today else f"around {_fmt_day(nxt)}"
        out["advice"] = {"kind": "wait",
                         "text": f"Drops to about ${low:.2f} every {max(1, round(gap / 7))} week{'s' if round(gap / 7) != 1 else ''} "
                                 f"(last {_fmt_day(drops[-1])}). Next drop likely {when}."}
        out["next_drop"] = nxt
    elif drops:
        out["advice"] = {"kind": "wait", "text": f"Was ${low:.2f} on {_fmt_day(drops[-1])}. Too soon to say how often it drops."}
    elif tracked < MIN_DAYS_FOR_VERDICT:
        ready = (date.fromisoformat(h["first"]) + timedelta(days=MIN_DAYS_FOR_VERDICT)).isoformat()
        out["advice"] = {"kind": "learning",
                         "text": f"Still learning: tracked since {_fmt_day(h['first'])}. Better advice from {_fmt_day(ready)}."}
    else:
        out["advice"] = {"kind": "steady", "text": f"Steady at ${usual:.2f} for {tracked} days. No need to wait."}
    return out
