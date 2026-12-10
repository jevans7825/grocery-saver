"""Shopping list helpers: aisles, merging quantities, "buy again" suggestions.

Pure logic, no Home Assistant imports, so it can be unit tested on its own.
"""

from __future__ import annotations

import re
from typing import Any

from .compare import parse_item

# (key, label, icon, keywords). Order is the walk order through a typical store.
# Keywords match whole words (plurals allowed); the first aisle with a hit wins,
# so put more specific aisles before broad ones.
AISLES: list[tuple[str, str, str, list[str]]] = [
    ("baby", "Baby", "mdi:baby-bottle-outline",
     ["nappy", "nappies", "baby", "wipes", "formula", "huggies", "babylove"]),
    ("pet", "Pet", "mdi:paw",
     ["dog", "cat", "pet", "kitty", "litter", "whiskas", "pedigree", "schmackos", "dine", "optimum", "supercoat"]),
    ("frozen", "Frozen", "mdi:snowflake",
     ["frozen", "ice cream", "icecream", "gelato", "peas and corn", "fish fingers", "nuggets", "chips frozen",
      "hash brown", "hash browns", "magnum", "drumstick", "paddle pop", "ice", "frozen berries", "dumplings",
      "spring rolls", "pizza"]),
    ("produce", "Fruit & veg", "mdi:food-apple-outline",
     ["apple", "banana", "orange", "mandarin", "lemon", "lime", "grape", "pear", "peach", "nectarine", "plum",
      "mango", "pineapple", "watermelon", "rockmelon", "melon", "kiwi", "kiwifruit", "berry", "berries",
      "strawberry", "strawberries", "blueberry", "blueberries", "raspberry", "raspberries", "avocado",
      "tomato", "tomatoes", "potato", "potatoes", "sweet potato", "onion", "onions", "garlic", "ginger",
      "carrot", "carrots", "broccoli", "cauliflower", "cabbage", "lettuce", "spinach", "kale", "rocket",
      "cucumber", "capsicum", "zucchini", "pumpkin", "corn", "mushroom", "mushrooms", "celery", "beans",
      "peas", "leek", "eggplant", "chilli", "coriander", "parsley", "basil", "mint", "herbs", "salad",
      "spring onion", "shallot", "shallots", "asparagus", "beetroot", "bok choy", "fruit", "veg", "vegetables"]),
    ("meat", "Meat & seafood", "mdi:food-steak",
     ["beef", "steak", "mince", "chicken", "lamb", "pork", "sausage", "sausages", "snags", "bacon", "ham",
      "salami", "turkey", "fish", "salmon", "prawns", "prawn", "tuna steak", "barramundi", "seafood",
      "chops", "cutlets", "rissoles", "schnitzel", "drumsticks", "thigh", "thighs", "breast", "wings",
      "fillet", "roast beef", "roast chicken", "roast lamb", "pork roast", "brisket", "ribs", "kransky", "chorizo", "prosciutto", "deli"]),
    ("dairy", "Dairy, eggs & fridge", "mdi:cheese",
     ["milk", "cheese", "cheddar", "parmesan", "mozzarella", "feta", "butter", "margarine", "yoghurt",
      "yogurt", "cream", "sour cream", "eggs", "egg", "custard", "dip", "dips", "hummus", "tofu",
      "fresh pasta", "juice", "orange juice", "kombucha", "a2", "dairy", "lurpak", "philadelphia"]),
    ("bakery", "Bakery", "mdi:baguette",
     ["bread", "loaf", "rolls", "roll", "wraps", "wrap", "tortilla", "tortillas", "pita", "bagel", "bagels",
      "croissant", "croissants", "muffin", "muffins", "crumpets", "crumpet", "buns", "bun", "sourdough",
      "baguette", "donut", "donuts", "cake", "toast"]),
    ("breakfast", "Breakfast & spreads", "mdi:bowl-mix-outline",
     ["cereal", "weet-bix", "weetbix", "oats", "porridge", "muesli", "granola", "cornflakes", "nutri-grain",
      "nutella", "vegemite", "peanut butter", "jam", "honey", "spread", "maple syrup"]),
    ("pantry", "Pantry", "mdi:pasta",
     ["pasta", "spaghetti", "penne", "fettuccine", "lasagne", "noodles", "rice", "flour", "sugar", "salt",
      "pepper", "oil", "olive oil", "vinegar", "sauce", "passata", "tinned", "canned", "tin", "tuna", "beans",
      "lentils", "chickpeas", "stock", "spice", "spices", "paprika", "cumin", "curry", "taco", "gravy",
      "baking", "yeast", "cocoa", "breadcrumbs", "soup", "mayonnaise", "mayo", "mustard", "ketchup",
      "soy sauce", "honey", "coconut milk", "tomato paste", "diced tomatoes"]),
    ("snacks", "Snacks & sweets", "mdi:cookie-outline",
     ["chips", "crisps", "biscuits", "biscuit", "tim tam", "tim tams", "chocolate", "lollies", "lolly",
      "crackers", "popcorn", "nuts", "almonds", "cashews", "muesli bars", "bars", "pretzels", "shapes",
      "doritos", "smiths", "kettle", "cadbury", "snack", "snacks"]),
    ("drinks", "Drinks", "mdi:cup-outline",
     ["coffee", "tea", "milo", "water", "soft drink", "coke", "pepsi", "sprite", "lemonade", "cordial",
      "soda", "mineral water", "energy drink", "red bull", "beer", "wine", "moccona", "nescafe", "coffee pods",
      "coffee capsules", "drink", "drinks"]),
    ("household", "Household & cleaning", "mdi:spray-bottle",
     ["toilet paper", "paper towel", "tissues", "dishwashing", "dishwasher", "detergent", "laundry", "washing powder",
      "fabric softener", "bleach", "cleaner", "spray", "sponges", "sponge", "bin bags", "garbage bags", "bags",
      "foil", "cling wrap", "baking paper", "glad", "batteries", "light globe", "matches", "finish", "omo",
      "napisan", "glen 20", "domestos", "toilet", "toilet roll", "toilet rolls",
      "dishwasher tablets", "dishwasher pods", "laundry pods"]),
    ("personal", "Health & beauty", "mdi:lotion-outline",
     ["shampoo", "conditioner", "soap", "body wash", "toothpaste", "toothbrush", "deodorant", "razor", "razors",
      "sunscreen", "moisturiser", "lotion", "panadol", "nurofen", "vitamins", "bandaids", "pads", "tampons",
      "floss", "mouthwash", "colgate", "dove", "rexona"]),
]
OTHER = ("other", "Other", "mdi:cart-outline")
AISLE_KEYS = [a[0] for a in AISLES] + [OTHER[0]]
AISLE_LABELS = {a[0]: a[1] for a in AISLES} | {OTHER[0]: OTHER[1]}
AISLE_ICONS = {a[0]: a[2] for a in AISLES} | {OTHER[0]: OTHER[2]}
_LABEL_TO_KEY = {v.lower(): k for k, v in AISLE_LABELS.items()}

_PATTERNS = [
    (key, re.compile(r"\b(" + "|".join(re.escape(w) + r"(?:e?s)?" for w in sorted(words, key=len, reverse=True)) + r")\b", re.I))
    for key, _label, _icon, words in AISLES
]


def aisle_key(value: str | None) -> str | None:
    """Accept an aisle key or label ("pantry", "Fruit & veg") and return the key."""
    if not value:
        return None
    v = value.strip().lower()
    if v in AISLE_LABELS:
        return v
    return _LABEL_TO_KEY.get(v)


def categorise(name: str) -> str:
    """Guess the supermarket aisle for an item name."""
    text = parse_item(name).query.lower().replace("’", "'")
    # The last keyword decides, as the head noun usually comes last:
    # "chocolate milk" is dairy, "milk chocolate" is snacks. On a tie the longer
    # phrase wins ("peanut butter" over "butter").
    best: tuple[int, int, int, str] | None = None
    for order, (key, pattern) in enumerate(_PATTERNS):
        for m in pattern.finditer(text):
            cand = (m.end(), -m.start(), -order, key)
            if best is None or cand > best:
                best = cand
    if re.search(r"\bfrozen\b", text):
        return "frozen"
    return best[3] if best else OTHER[0]


def clean_name(text: str) -> str:
    """Tidy a typed or recipe ingredient line: trim, collapse spaces, capitalise first letter."""
    text = re.sub(r"\s+", " ", text.strip(" ,;.-•*\t"))
    return text[:1].upper() + text[1:] if text else text


def split_items(text: str) -> list[str]:
    """Split a quick-add line like "milk, 2 bread, eggs" into items."""
    parts = re.split(r"\s*(?:,|;|\n)\s*", text)
    out = []
    for p in parts:
        p = clean_name(p)
        # "2 bread" -> "2 x bread" (a bare leading count)
        m = re.match(r"^(\d{1,2})\s+(?!x\b)([^\d].*)$", p, re.I)
        if m and not re.match(r"^(ml|l|g|kg|pk|pack)\b", m.group(2), re.I):
            p = f"{m.group(1)} x {clean_name(m.group(2))}"
        if p:
            out.append(p)
    return out


def with_qty(name: str, qty: int) -> str:
    """Format a list line: "Milk 2L" or "2 x Milk 2L"."""
    return f"{qty} x {name}" if qty > 1 else name


def plan_add(existing: list[dict[str, Any]], line: str) -> dict[str, Any]:
    """Decide how to put `line` on the list.

    existing: [{"uid", "summary"}] of items still to buy.
    Returns {"action": "add", "summary"} or {"action": "update", "uid", "old", "summary"}.
    """
    new = parse_item(line)
    key = new.query.lower()
    for it in existing:
        cur = parse_item(it["summary"])
        if cur.query.lower() == key:
            return {"action": "update", "uid": it["uid"], "old": it["summary"],
                    "summary": with_qty(cur.query, cur.qty + new.qty)}
    return {"action": "add", "summary": with_qty(new.query, new.qty)}


def record_bought(bought: dict[str, Any], name: str, today: str, uid: str | None = None) -> bool:
    """Count a purchase for "buy again" suggestions. The same uid only counts once."""
    q = clean_name(parse_item(name).query)
    key = q.lower()
    b = bought.setdefault(key, {"name": q, "count": 0, "last": today, "uids": []})
    uids = b.setdefault("uids", [])
    if uid and uid in uids:
        return False
    if uid:
        uids.append(uid)
        del uids[:-30]
    b["count"] += 1
    b["last"] = today
    b["name"] = q
    return True


def suggestions(bought: dict[str, Any], on_list: set[str], limit: int = 12) -> list[dict[str, Any]]:
    """Most often bought items that aren't on the list now."""
    rows = [b for k, b in bought.items() if k not in on_list]
    rows.sort(key=lambda b: (b["count"], b["last"]), reverse=True)
    return [{"name": b["name"], "count": b["count"], "last": b["last"],
             "aisle": categorise(b["name"])} for b in rows[:limit]]


def _cost(info: dict[str, Any]) -> float:
    """Per-pack price used to compare stores (size-adjusted when the pack size differs)."""
    qty_equiv = info.get("equiv")
    if qty_equiv is not None and info.get("line"):
        # equiv is for the whole line; scale back to one pack like "price"
        return qty_equiv * info["price"] / info["line"]
    return info["price"]


def build_view(
    items: list[dict[str, Any]],
    meta: dict[str, dict[str, Any]],
    basket_rows: list[dict[str, Any]] | None,
    order: str = "aisle",
    store_names: dict[str, str] | None = None,
    at_store: str | None = None,
    paid: dict[str, dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Rows for the shopping list card, grouped and sorted.

    items: [{"uid", "summary"}] still to buy. meta[query lower] = {"aisle", "note"}.
    basket_rows: build_basket()["rows"] for best store/price per item.
    order: "aisle" or "store" (cheapest store first, then aisle).
    """
    store_names = store_names or {}
    paid = paid or {}
    by_item = {r["item"].lower(): r for r in (basket_rows or [])}
    rows: list[dict[str, Any]] = []
    for it in items:
        p = parse_item(it["summary"])
        key = p.query.lower()
        m = meta.get(key, {})
        aisle = m.get("aisle") or categorise(p.query)
        b = by_item.get(key)
        cheapest = b.get("cheapest") if b else None
        prices = (b or {}).get("prices", {})
        store = cheapest
        cheaper = None
        not_here = False
        if at_store:
            # Price everything at the one store you're going to; say when it isn't sold there,
            # or when another store is clearly cheaper for this item.
            store = at_store if at_store in prices else None
            not_here = bool(b and prices and store is None)
            if store and cheapest and cheapest != store:
                here_cost = _cost(prices[store])
                best_cost = _cost(prices[cheapest])
                if here_cost - best_cost >= 0.30:
                    cheaper = {"store": store_names.get(cheapest, cheapest), "by": round((here_cost - best_cost) * p.qty, 2)}
        info = prices.get(store or "", {})
        # Use today's quantity even if prices were worked out for an older one.
        if info.get("price") is not None:
            price = round(info["price"] * p.qty, 2)
        elif at_store or not b:
            price = None
        else:
            price = b.get("best_price")
        last = paid.get(key)
        rows.append({
            "uid": it["uid"], "summary": it["summary"], "name": p.query, "qty": p.qty,
            "aisle": aisle, "aisle_name": AISLE_LABELS.get(aisle, aisle), "icon": AISLE_ICONS.get(aisle, OTHER[2]),
            "note": m.get("note") or "",
            "store": store_names.get(store, store) if store else None, "price": price,
            "special": bool(info.get("special")),
            "verdict": info.get("verdict") if at_store else (b or {}).get("verdict"),
            "not_here": not_here, "cheaper": cheaper,
            "paid": {"price": last["price"], "store": last.get("store"), "date": last.get("date")} if last else None,
        })
    aisle_rank = {k: i for i, k in enumerate(AISLE_KEYS)}
    if order == "store":
        missing = f"Not found at {store_names.get(at_store, at_store)}" if at_store else "Not priced yet"

        def group(r):
            return r["store"] or missing
        stores_order = sorted({group(r) for r in rows}, key=lambda s: (s == missing, s))
        rows.sort(key=lambda r: (stores_order.index(group(r)), aisle_rank.get(r["aisle"], 99), r["name"].lower()))
    else:
        def group(r):
            return r["aisle_name"]
        rows.sort(key=lambda r: (aisle_rank.get(r["aisle"], 99), r["name"].lower()))
    last = None
    for r in rows:
        g = group(r)
        r["group"] = g
        r["header"] = g != last
        last = g
    return rows
