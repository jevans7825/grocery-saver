"""Recipes extras: meal plan, cost per recipe, scanning a recipe photo, cooking log, pantry guess."""

from __future__ import annotations

import asyncio
import base64
from datetime import date, timedelta
import json
import logging
from pathlib import Path
import random
import re
import time
from typing import Any
import uuid

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .recipes import CATEGORIES, RecipeBook, RecipeError, _drop_qty, normalise

_LOGGER = logging.getLogger(__name__)

MEALS = ["Breakfast", "Lunch", "Dinner"]
MEAL_TIMES = {"Breakfast": (7, 30), "Lunch": (12, 0), "Dinner": (18, 0)}


def _day(value: str) -> str:
    try:
        return date.fromisoformat(str(value)[:10]).isoformat()
    except ValueError as err:
        raise RecipeError(f"Not a date: {value}") from err


# ------------------------------------------------------------------ takeaway

# Starter list: chains with stores around Bankstown, plus the kinds of local shops the area is known for.
# The family can add their own favourites (with the shop's own order link) and delete any of these.
TAKEAWAY_STARTERS = [
    ("El Jannah", "Charcoal chicken", "https://eljannah.com.au/locations/nsw/bankstown"),
    ("Charcoal chicken", "Charcoal chicken", None),
    ("Pho", "Vietnamese", None),
    ("Lebanese", "Lebanese", None),
    ("Pizza", "Pizza", None),
    ("Domino's", "Pizza", "https://www.dominos.com.au/"),
    ("Fish and chips", "Fish and chips", None),
    ("Chinese", "Chinese", None),
    ("Thai", "Thai", None),
    ("Indian", "Indian", None),
    ("Sushi", "Japanese", None),
    ("Burgers", "Burgers", None),
    ("McDonald's", "Burgers", "https://mcdonalds.com.au/order"),
    ("Hungry Jack's", "Burgers", "https://www.hungryjacks.com.au/"),
    ("KFC", "Chicken", "https://www.kfc.com.au/"),
    ("Red Rooster", "Chicken", "https://www.redrooster.com.au/"),
    ("Oporto", "Chicken", "https://www.oporto.com.au/"),
    ("Nando's", "Chicken", "https://www.nandos.com.au/"),
    ("Guzman y Gomez", "Mexican", "https://www.guzmanygomez.com.au/"),
    ("Subway", "Sandwiches", "https://www.subway.com/en-AU"),
]

TAKEAWAY_ICONS = {
    "charcoal chicken": "🍗", "chicken": "🍗", "vietnamese": "🍜", "lebanese": "🥙", "pizza": "🍕",
    "fish and chips": "🐟", "chinese": "🥡", "thai": "🍛", "indian": "🍛", "japanese": "🍣", "burgers": "🍔",
    "mexican": "🌯", "sandwiches": "🥖", "kebab": "🥙", "korean": "🍲", "italian": "🍝", "dessert": "🍨",
}


def _key(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (name or "").lower())


def takeaway_icon(kind: str | None) -> str:
    return TAKEAWAY_ICONS.get((kind or "").strip().lower(), "🥡")


def _place(name: str, kind: str | None, url: str | None, pid: str | None = None) -> dict[str, Any]:
    return {"id": pid or uuid.uuid4().hex[:10], "name": name, "kind": kind or "", "url": url or "",
            "icon": takeaway_icon(kind)}


def takeaway_places(book: RecipeBook) -> list[dict[str, Any]]:
    if book.takeaway is None:
        book.takeaway = [_place(n, k, u, "s" + _key(n)[:12]) for n, k, u in TAKEAWAY_STARTERS]
    return book.takeaway


def _clean_url(url: str | None) -> str:
    url = (url or "").strip()
    if url and not re.match(r"^https?://", url, re.I):
        url = "https://" + url
    if url and not re.match(r"^https?://[\w.-]+\.[a-z]{2,}(?:[/?#]\S*)?$", url, re.I):
        raise RecipeError("That order link doesn't look like a web address")
    return url[:300]


def takeaway_save(book: RecipeBook, name: str, kind: str | None = None, url: str | None = None,
                  place_id: str | None = None) -> dict[str, Any]:
    """Add a takeaway place, or change one (place_id)."""
    name = (name or "").strip()[:60]
    if not name:
        raise RecipeError("Give the takeaway place a name")
    places = takeaway_places(book)
    url = _clean_url(url)
    kind = (kind or "").strip()[:40]
    if place_id:
        for p in places:
            if p["id"] == place_id:
                p.update(name=name, kind=kind, url=url, icon=takeaway_icon(kind))
                book._save()
                return p
        raise RecipeError("That takeaway place is gone")
    if any(_key(p["name"]) == _key(name) for p in places):
        raise RecipeError(f"{name} is already on the list")
    place = _place(name, kind, url)
    places.insert(0, place)
    book._save()
    return place


def takeaway_delete(book: RecipeBook, place_id: str) -> None:
    book.takeaway = [p for p in takeaway_places(book) if p["id"] != place_id]
    book._save()


def _takeaway_entry(book: RecipeBook, entry: dict[str, Any]) -> dict[str, Any]:
    """A planned takeaway, using the place's current details (or what was saved if it was deleted)."""
    place = next((p for p in takeaway_places(book) if p["id"] == entry.get("place_id")), None)
    name = place["name"] if place else entry.get("name") or "Takeaway"
    return {"takeaway": True, "place_id": entry.get("place_id"), "name": name,
            "kind": place["kind"] if place else entry.get("kind", ""),
            "url": place["url"] if place else entry.get("url", ""),
            "icon": place["icon"] if place else takeaway_icon(entry.get("kind"))}


# ------------------------------------------------------------------ meal plan


def plan_range(book: RecipeBook, start: str, days: int = 7) -> list[dict[str, Any]]:
    """The plan for `days` days from `start`, with recipe names and pictures."""
    first = date.fromisoformat(_day(start))
    out = []
    for i in range(days):
        d = (first + timedelta(days=i)).isoformat()
        meals = {}
        for meal, entry in (book.plan.get(d) or {}).items():
            r = book.recipes.get(entry.get("recipe_id"))
            if entry.get("takeaway"):
                meals[meal] = _takeaway_entry(book, entry)
            elif r:
                serves = entry.get("servings") or r.get("servings")
                meals[meal] = {"recipe_id": r["id"], "name": r["name"], "image": r.get("image"),
                               "category": r.get("category"), "servings": serves, "cost": _known_cost(r, serves)}
            elif entry.get("note"):
                meals[meal] = {"note": entry["note"]}
        out.append({"date": d, "meals": meals})
    return out


def plan_set(book: RecipeBook, day: str, meal: str, recipe_id: str | None = None,
             servings: int | None = None, note: str | None = None, takeaway_id: str | None = None) -> None:
    day = _day(day)
    meal = meal.title()
    if meal not in MEALS:
        raise RecipeError(f"Meal must be one of {', '.join(MEALS)}")
    slots = book.plan.setdefault(day, {})
    if takeaway_id:
        place = next((p for p in takeaway_places(book) if p["id"] == takeaway_id), None)
        if not place:
            raise RecipeError("That takeaway place is gone")
        slots[meal] = {"takeaway": True, "place_id": place["id"], "name": place["name"], "kind": place["kind"],
                       "url": place["url"]}
    elif recipe_id:
        recipe = book.get(recipe_id)
        slots[meal] = {"recipe_id": recipe["id"], "servings": servings or recipe.get("servings")}
    elif note:
        slots[meal] = {"note": note.strip()[:80]}
    else:
        slots.pop(meal, None)
    if not slots:
        book.plan.pop(day, None)
    # Forget plans older than 8 weeks.
    cutoff = (dt_util.now().date() - timedelta(weeks=8)).isoformat()
    for d in [d for d in book.plan if d < cutoff]:
        del book.plan[d]
    book._save()


def _score(recipe: dict[str, Any], today: date) -> float:
    """Higher = better pick for "Surprise me": well rated, not cooked lately, favourites."""
    score = 1.0 + (recipe.get("rating") or 3) / 2
    if recipe.get("favourite"):
        score += 1
    last = recipe.get("last_cooked")
    if last:
        try:
            ago = (today - date.fromisoformat(last)).days
        except ValueError:
            ago = 99
        score *= min(1.0, max(0.1, ago / 14))
    return score


def surprise(book: RecipeBook, categories: set[str] | None = None, exclude: set[str] | None = None,
             rng: random.Random | None = None, gluten_free: bool = False) -> dict[str, Any] | None:
    rng = rng or random.Random()
    today = dt_util.now().date()
    pool = [r for r in book.recipes.values()
            if (not categories or r.get("category") in categories) and r["id"] not in (exclude or set())
            and (not gluten_free or r.get("gluten_free"))]
    if not pool:
        return None
    return rng.choices(pool, weights=[_score(r, today) for r in pool], k=1)[0]


def plan_fill(book: RecipeBook, start: str, days: int = 7, meal: str = "Dinner",
              rng: random.Random | None = None, gluten_free: bool = False) -> int:
    """Fill the empty `meal` slots of the week with surprise picks (no repeats)."""
    week = plan_range(book, start, days)
    used = {m["recipe_id"] for d in week for m in d["meals"].values() if m.get("recipe_id")}
    cats = {"Lunch", "Dinner"} if meal in ("Lunch", "Dinner") else {meal}
    filled = 0
    for d in week:
        if meal in d["meals"]:
            continue
        pick = surprise(book, cats, used, rng, gluten_free) or surprise(book, cats, None, rng, gluten_free)
        if not pick:
            break
        used.add(pick["id"])
        book.plan.setdefault(d["date"], {})[meal] = {"recipe_id": pick["id"], "servings": pick.get("servings")}
        filled += 1
    if filled:
        book._save()
    return filled


# ------------------------------------------------------------------ gluten-free starter recipes

# RecipeTin Eats recipes with full ingredient lists online that are gluten-free as written, or with one easy swap
# (the recipe page shows it). Checked Dec 2026.
GLUTEN_FREE_STARTERS = [
    "https://www.recipetineats.com/qeema-indian-curried-beef/",
    "https://www.recipetineats.com/one-pot-mexican-chicken-rice/",
    "https://www.recipetineats.com/chicken-sharwama-middle-eastern/",
    "https://www.recipetineats.com/southern-thai-tumeric-chicken-grilled-or-baked/",
    "https://www.recipetineats.com/baked-vegetable-frittata/",
    "https://www.recipetineats.com/moroccan-baked-eggplant-with-beef/",
    "https://www.recipetineats.com/golden-turmeric-fish-indonesian/",
    "https://www.recipetineats.com/puttanesca-fish-tray-bake/",
    "https://www.recipetineats.com/thai-red-lentil-soup/",
    "https://www.recipetineats.com/chicken-beans-casserole-chicken-cassoulet-recipe/",
    "https://www.recipetineats.com/golden-saffron-rice-bake-with-baharat-spiced-meat/",
    "https://www.recipetineats.com/french-chicken-au-poivre-sauce/",
    "https://www.recipetineats.com/sticky-honey-soy-baked-chicken/",
    "https://www.recipetineats.com/brownies-fudgey-easy-gluten-free/",
]


async def add_gluten_free_starters(book: RecipeBook, urls: list[str] | None = None) -> dict[str, Any]:
    """Import the starter gluten-free recipes (skipping ones already saved) and mark them gluten-free."""
    added: list[dict[str, Any]] = []
    already: list[str] = []
    failed: list[str] = []
    saved_sources = {r.get("source") for r in book.recipes.values() if r.get("source")}
    sem = asyncio.Semaphore(3)

    async def _one(url: str) -> dict[str, Any] | None:
        if url in saved_sources:
            return None
        async with sem:
            try:
                return await book.async_import_url(url)
            except RecipeError as err:
                _LOGGER.debug("Gluten-free starter %s failed: %s", url, err)
                failed.append(url)
                return False  # type: ignore[return-value]

    results = await asyncio.gather(*(_one(u) for u in (urls or GLUTEN_FREE_STARTERS)))
    for url, recipe in zip(urls or GLUTEN_FREE_STARTERS, results):
        if recipe is False:
            continue
        if recipe is None or recipe.get("saved_id"):
            existing = book.recipes.get((recipe or {}).get("saved_id")) or next(
                (r for r in book.recipes.values() if r.get("source") == url), None)
            if existing and not existing.get("gluten_free"):
                existing["gluten_free"] = True
                book._save()
            already.append(existing["name"] if existing else url)
            continue
        recipe.pop("saved_id", None)
        tags = [t for t in recipe.get("tags", []) if t.lower() not in ("gluten free", "gluten-free")]
        saved = book.save({**recipe, "tags": ["Gluten free", *tags], "gluten_free": True})
        added.append({"id": saved["id"], "name": saved["name"], "category": saved.get("category")})
    return {"added": added, "already": already, "failed": failed}


# ------------------------------------------------------------------ plan to a budget

BUDGET_MEALS = {"dinner": ["Dinner"], "lunch_dinner": ["Lunch", "Dinner"], "all": list(MEALS)}
COST_FRESH_SECONDS = 12 * 3600


def _meal_cats(meal: str) -> set[str]:
    return {"Lunch", "Dinner"} if meal in ("Lunch", "Dinner") else {meal}


def _known_cost(recipe: dict[str, Any], servings: int | None) -> float | None:
    """The recipe's last worked-out cost, if it was for this many serves."""
    c = recipe.get("cost") or {}
    if c.get("total") is None or not c.get("priced"):
        return None
    if servings and c.get("servings") and int(c["servings"]) != int(servings):
        return None
    return round(float(c["total"]), 2)


def _cheapest_rest(costs: dict[str, float], unused: set[str], skip: str, n: int) -> float:
    """The least the other `n` open meals could cost (repeats allowed once new recipes run out)."""
    if n <= 0:
        return 0.0
    vals = sorted(costs[i] for i in unused if i != skip)[:n]
    floor = min(costs.values())
    return sum(vals) + floor * (n - len(vals))


async def plan_budget(book: RecipeBook, coordinator, start: str, budget: float, people: int, days: int = 7,
                      meals: str = "dinner", keep: bool = True, rng: random.Random | None = None,
                      cost_fn=None, max_candidates: int = 40, avoid: list[str] | None = None,
                      gluten_free: bool = False) -> dict[str, Any]:
    """Fill the week's meals for `people` so the groceries for them come in under `budget`.

    Takeaway nights and notes are left alone. With keep=True meals the family picked themselves stay and
    their cost counts towards the budget; meals an earlier budget plan picked are always picked again.
    `avoid` (the last picks, for "Try different meals") are only used when nothing else fits.
    With gluten_free only recipes marked gluten-free are picked (meals kept by hand stay as they are). Costs are whole packs at the cheapest store
    (same as "Cost to make"), so shared things like oil are counted for each recipe and the real shop is
    usually a bit less.
    """
    rng = rng or random.Random()
    budget = round(float(budget), 2)
    people = int(people)
    if budget <= 0:
        raise RecipeError("Give a weekly budget above $0")
    if not 1 <= people <= 20:
        raise RecipeError("People must be between 1 and 20")
    days = int(days)
    if not 1 <= days <= 14:
        raise RecipeError("Plan between 1 and 14 days")
    meal_list = BUDGET_MEALS.get(meals, BUDGET_MEALS["dinner"])
    first = date.fromisoformat(_day(start))
    today = dt_util.now().date()

    run_cache: dict[tuple[str, int], dict[str, Any] | None] = {}
    sem = asyncio.Semaphore(4)

    async def _price(recipe: dict[str, Any], serves: int) -> dict[str, Any] | None:
        known = recipe.get("cost") or {}
        if (_known_cost(recipe, serves) is not None and int(known.get("servings") or 0) == serves
                and time.time() - float(known.get("at") or 0) < COST_FRESH_SECONDS):
            return {"total": known["total"], "unpriced": int(known.get("count") or 0) - int(known.get("priced") or 0)}
        if cost_fn is not None:
            return await cost_fn(recipe, serves)
        async with sem:
            try:
                res = await estimate_cost(book, coordinator, recipe, serves)
            except RecipeError:
                raise
            except Exception as err:  # noqa: BLE001 - a store being down shouldn't stop the plan
                _LOGGER.debug("Pricing %s failed: %s", recipe.get("name"), err)
                return None
        if not res.get("priced"):
            return None
        return {"total": res["total"], "unpriced": len(res.get("unpriced") or [])}

    async def cost_of(recipe: dict[str, Any], serves: int) -> dict[str, Any] | None:
        key = (recipe["id"], serves)
        if key not in run_cache:
            run_cache[key] = await _price(recipe, serves)
        return run_cache[key]

    # Which slots are open, which stay.
    open_slots: list[tuple[str, str]] = []
    kept: list[dict[str, Any]] = []
    skipped = 0
    for i in range(days):
        d = (first + timedelta(days=i)).isoformat()
        for meal in meal_list:
            entry = (book.plan.get(d) or {}).get(meal)
            if entry and (entry.get("takeaway") or entry.get("note")):
                skipped += 1
            elif entry and keep and not entry.get("budget") and entry.get("recipe_id") in book.recipes:
                kept.append({"date": d, "meal": meal, "recipe": book.recipes[entry["recipe_id"]],
                             "servings": entry.get("servings") or people})
            else:
                open_slots.append((d, meal))

    kept_rows = []
    for k in kept:
        c = await cost_of(k["recipe"], int(k["servings"]))
        kept_rows.append({"date": k["date"], "meal": k["meal"], "recipe_id": k["recipe"]["id"], "name": k["recipe"]["name"],
                          "cost": c["total"] if c else None, "kept": True})
    kept_total = round(sum(r["cost"] or 0 for r in kept_rows), 2)

    # Price the recipes that could go in the open slots (a weighted sample if there are lots).
    cats: set[str] = set()
    for _, meal in open_slots:
        cats |= _meal_cats(meal)
    pool = [r for r in book.recipes.values() if r.get("category") in cats and (not gluten_free or r.get("gluten_free"))]
    if open_slots and not pool:
        raise RecipeError("No gluten-free recipes for those meals yet. Mark some as gluten-free or save a few first."
                          if gluten_free else "No saved recipes for those meals yet. Save a few dinners first.")
    if len(pool) > max_candidates:
        # Recipes already priced for this many people go first (no lookups), then a weighted sample.
        ready = [r for r in pool if _known_cost(r, people) is not None][:max_candidates]
        rest = [r for r in pool if r not in ready]
        weights = [_score(r, today) for r in rest]
        sample: list[dict[str, Any]] = []
        while rest and len(ready) + len(sample) < max_candidates:
            pick = rng.choices(range(len(rest)), weights=weights, k=1)[0]
            sample.append(rest.pop(pick))
            weights.pop(pick)
        pool = ready + sample
    priced = await asyncio.gather(*(cost_of(r, people) for r in pool))
    costs = {r["id"]: float(c["total"]) for r, c in zip(pool, priced) if c}
    unpriced_items = {r["id"]: c["unpriced"] for r, c in zip(pool, priced) if c}
    if open_slots and not costs:
        raise RecipeError("Couldn't get prices for any recipes right now. Try again in a little while.")

    # Pick: each meal must leave enough for the cheapest possible rest of the week.
    remaining = budget - kept_total
    avoid_set = set(avoid or [])
    used = {k["recipe"]["id"] for k in kept}
    unused = set(costs) - used
    chosen: list[dict[str, Any]] = []
    for n, (d, meal) in enumerate(open_slots):
        left_after = len(open_slots) - n - 1
        ok_cat = [i for i in costs if book.recipes[i].get("category") in _meal_cats(meal)]
        if not ok_cat:
            continue
        fresh = [i for i in ok_cat if i in unused]
        prev = chosen[-1]["recipe_id"] if chosen else None
        choices = fresh or [i for i in ok_cat if i != prev] or ok_cat
        if avoid_set:
            choices = [i for i in choices if i not in avoid_set] or choices
        fits = [i for i in choices if costs[i] + _cheapest_rest(costs, unused, i, left_after) <= remaining + 0.005]
        if fits:
            pick = rng.choices(fits, weights=[_score(book.recipes[i], today) for i in fits], k=1)[0]
        else:
            # Over budget whatever we pick: one of the cheapest few, so "Try different meals" still varies.
            cheap = sorted(choices, key=lambda i: costs[i])[:3]
            pick = rng.choice(cheap)
        unused.discard(pick)
        remaining -= costs[pick]
        r = book.recipes[pick]
        chosen.append({"date": d, "meal": meal, "recipe_id": pick, "name": r["name"], "cost": round(costs[pick], 2),
                       "unpriced": unpriced_items.get(pick, 0)})

    for c in chosen:
        book.plan.setdefault(c["date"], {})[c["meal"]] = {"recipe_id": c["recipe_id"], "servings": people,
                                                          "budget": True}
    total = round(kept_total + sum(c["cost"] for c in chosen), 2)
    result = {
        "start": first.isoformat(), "days": days, "budget": budget, "people": people, "meals": meals, "keep": keep,
        "gluten_free": bool(gluten_free), "total": total, "left": round(budget - total, 2), "over": total > budget + 0.005,
        "picked": chosen, "kept": kept_rows, "skipped": skipped, "open": len(open_slots),
        "unpriced": sum(c["unpriced"] for c in chosen), "at": time.time(),
        # Everything priced, for swapping a meal by hand.
        "options": sorted(({"recipe_id": i, "name": book.recipes[i]["name"], "cost": round(c, 2),
                            "category": book.recipes[i].get("category"), "image": book.recipes[i].get("image")}
                           for i, c in costs.items()), key=lambda o: o["cost"]),
        "recipe_count": len([r for r in book.recipes.values()
                             if r.get("category") in cats and (not gluten_free or r.get("gluten_free"))]),
    }
    book.budget = {k: result[k] for k in ("start", "days", "budget", "people", "meals", "keep", "gluten_free", "total",
                                          "left", "over", "at")}
    book._save()
    return result


def plan_shopping(book: RecipeBook, start: str, days: int = 7) -> list[dict[str, Any]]:
    """Everything the planned meals need, per recipe, scaled to the planned serves."""
    rows = []
    for d in plan_range(book, start, days):
        for meal, m in d["meals"].items():
            if not m.get("recipe_id"):
                continue
            recipe = book.recipes[m["recipe_id"]]
            for row in book.shopping_preview(recipe, m.get("servings")):
                rows.append({**row, "recipe": recipe["name"], "date": d["date"], "meal": meal})
    return rows


def plan_events(book: RecipeBook, start: date, end: date) -> list[dict[str, Any]]:
    """Planned meals as timed events (for the calendar)."""
    tz = dt_util.get_default_time_zone()
    out = []
    d = start
    while d <= end:
        for meal, entry in sorted((book.plan.get(d.isoformat()) or {}).items(),
                                  key=lambda kv: MEALS.index(kv[0]) if kv[0] in MEALS else 9):
            r = book.recipes.get(entry.get("recipe_id"))
            title = r["name"] if r else entry.get("note")
            if entry.get("takeaway"):
                title = f"Takeaway ({_takeaway_entry(book, entry)['name']})"
            if not title:
                continue
            h, mi = MEAL_TIMES.get(meal, (18, 0))
            from datetime import datetime

            begin = datetime(d.year, d.month, d.day, h, mi, tzinfo=tz)
            out.append({"meal": meal, "summary": f"{meal}: {title}", "start": begin, "end": begin + timedelta(hours=1),
                        "recipe_id": r["id"] if r else None, "name": title,
                        "description": ", ".join(r.get("ingredients", [])[:12]) if r else ""})
        d += timedelta(days=1)
    return out


# ------------------------------------------------------------------ cooking log


def cooked(book: RecipeBook, recipe_id: str, rating: int | None = None, note: str | None = None) -> dict[str, Any]:
    recipe = book.get(recipe_id)
    today = dt_util.now().date().isoformat()
    recipe["cooked_count"] = int(recipe.get("cooked_count") or 0) + 1
    recipe["last_cooked"] = today
    if rating:
        recipe["rating"] = max(1, min(5, int(rating)))
    if note and note.strip():
        log = recipe.setdefault("cook_log", [])
        log.insert(0, {"date": today, "note": note.strip()[:300], "rating": recipe.get("rating")})
        del log[20:]
    book._save()
    return recipe


def rate(book: RecipeBook, recipe_id: str, rating: int) -> dict[str, Any]:
    recipe = book.get(recipe_id)
    recipe["rating"] = max(0, min(5, int(rating))) or None
    book._save()
    return recipe


# ------------------------------------------------------------------ pantry guess


def recently_bought(coordinator, days: int = 14) -> list[str]:
    """Things bought in the last `days` days (ticked off the list or on a scanned receipt)."""
    if coordinator is None:
        return []
    cutoff = (dt_util.now().date() - timedelta(days=days)).isoformat()
    rows = [b for b in getattr(coordinator, "bought", {}).values() if (b.get("last") or "") >= cutoff]
    rows.sort(key=lambda b: b.get("last") or "", reverse=True)
    seen, out = set(), []
    for b in rows:
        name = re.sub(r"\s+\d+(?:\.\d+)?\s*(?:g|kg|ml|l|pk|pack)\b", "", b.get("name", ""), flags=re.I).strip()
        if name and name.lower() not in seen:
            seen.add(name.lower())
            out.append(name)
    return out[:60]


# ------------------------------------------------------------------ cost


async def estimate_cost(book: RecipeBook, coordinator, recipe: dict[str, Any],
                        servings: int | None = None) -> dict[str, Any]:
    """Price each ingredient at every store (cached prices first) and add up whole packs."""
    from .compare import parse_item, pick_product

    if coordinator is None:
        raise RecipeError("Grocery Saver is not set up")
    serves = servings or recipe.get("servings")
    rows = [r for r in book.shopping_preview(recipe, servings) if r["include"]]
    stores = list(coordinator.stores)
    fails = {s: 0 for s in stores}
    items, unpriced = [], []
    per_store = {s: {"total": 0.0, "priced": 0} for s in stores}
    for row in rows:
        li = parse_item(row["item"])
        results = await asyncio.gather(*(coordinator._products(s, li.query, fails) for s in stores))
        best = None
        for s, res in zip(stores, results):
            p = pick_product(li, res or [], s)
            if p is None or not p.price:
                continue
            per_store[s]["total"] += p.price * li.qty
            per_store[s]["priced"] += 1
            if best is None or p.price < best.price:
                best = p
        if best is None:
            unpriced.append(row["item"])
            continue
        items.append({"item": row["item"], "store": best.store, "product": best.name,
                      "price": round(best.price * li.qty, 2), "image": best.image})
    total = round(sum(i["price"] for i in items), 2)
    result = {
        "total": total, "servings": serves, "per_serve": round(total / serves, 2) if serves else None,
        "items": items, "unpriced": unpriced, "priced": len(items), "count": len(rows),
        "stores": {s: {"total": round(v["total"], 2), "priced": v["priced"]} for s, v in per_store.items()},
        "at": time.time(),
    }
    coordinator._save()  # price cache
    if recipe.get("id") in book.recipes:
        book.recipes[recipe["id"]]["cost"] = {k: result[k] for k in ("total", "servings", "per_serve", "priced",
                                                                     "count", "at")}
        book._save()
    return result


# ------------------------------------------------------------------ scanning a recipe photo

SCAN_PROMPT = """This photo shows a recipe (a handwritten card, a cookbook page or a printout).
Copy it out exactly. Reply with ONLY a JSON object, no other text:
{"name": "...", "author": "who the recipe is from if written, else empty",
 "servings": number or null, "prep_minutes": number or null, "cook_minutes": number or null,
 "category": one of "Breakfast","Lunch","Dinner","Dessert","Baking","Snacks","Sides","Drinks",
 "ingredients": ["one ingredient per entry, with its amount, as written"],
 "steps": ["one method step per entry, in order"],
 "notes": "any tips or extra notes, else empty"}
If there is more than one recipe, copy the main one. Keep the original wording, fix only obvious spelling."""


def parse_scan_reply(text: str) -> dict[str, Any]:
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        raise RecipeError("The AI couldn't find a recipe in that photo")
    try:
        data = json.loads(m.group())
    except ValueError as err:
        raise RecipeError("The AI's answer wasn't readable, try again") from err
    if data.get("category") not in CATEGORIES:
        data.pop("category", None)
    recipe = normalise({**data, "family": True})
    if not recipe["ingredients"] and not recipe["steps"]:
        raise RecipeError("No ingredients or method found in that photo")
    return recipe


# ------------------------------------------------------------ pasted text

_CITE = re.compile(r"\s*\[\d+\]\s*(?:\(\s*https?://[^)\s]*\s*\))?\s*,?")
_BULLET = re.compile(r"^\s*(?:[•\-\*·▪◦●–—]|\d+[.)]|step\s*\d+[.:)]?)\s*", re.I)
_SECTIONS = (
    ("ingredients", re.compile(r"^(?:ingredients?|what you(?:'|’)?ll need|you will need|shopping list)\b", re.I)),
    ("steps", re.compile(r"^(?:method|instructions?|directions?|steps|preparation|how to make(?: it)?)\b", re.I)),
    ("notes", re.compile(r"^(?:notes?|tips?|serving suggestions?)\b", re.I)),
)
_CHATTER = re.compile(r"^(?:would you like|do you want|let me know|i can also|want me to|if you(?:'|’)d like|hope you)", re.I)


def _name_from_intro(line: str) -> str:
    m = re.search(r"recipe for (?:a |an |some )?(.+?)(?:\s*\((?:serves|makes|feeds)[^)]*\))?[.:!]?$", line, re.I)
    name = m.group(1) if m else line
    name = re.sub(r"\s*\((?:serves|makes|feeds)[^)]*\)", "", name, flags=re.I).strip(" .:!-")
    return name[:1].upper() + name[1:] if name else ""


def parse_pasted_text(text: str) -> dict[str, Any]:
    """Turn recipe text pasted from anywhere (Google's AI answer, a message, an email) into a recipe draft."""
    text = (text or "").replace("\r", "")
    if len(text) > 30000:
        raise RecipeError("That's too much text for one recipe")
    lines = [_CITE.sub("", ln).strip() for ln in text.split("\n")]
    name, intro, servings = "", [], None
    m = re.search(r"\b(?:serves|feeds|makes)\s*:?\s*(\d+)", text, re.I) or re.search(r"\b(\d+)\s+(?:serves|servings|people|portions)\b", text, re.I)
    if m:
        servings = int(m.group(1))
    prep = re.search(r"prep(?:aration)?(?: time)?\s*:?\s*(\d+)\s*min", text, re.I)
    cook = re.search(r"cook(?:ing)?(?: time)?\s*:?\s*(\d+)\s*min", text, re.I)
    section = None
    ingredients: list[str] = []
    steps: list[str] = []
    notes: list[str] = []
    for ln in lines:
        if not ln:
            continue
        head = ln.strip("#*_ :").strip()
        found = next((k for k, rx in _SECTIONS if rx.match(head) and len(head) < 40), None)
        if found:
            section = found
            continue
        if _CHATTER.match(ln):
            continue
        bulleted = bool(_BULLET.match(ln))
        body = _BULLET.sub("", ln).strip("*_ ").strip() if bulleted else ln.strip("#*_ ").strip()
        if not body:
            continue
        if section is None:
            if bulleted and re.match(r"^\d+[.)]", ln.strip()):
                steps.append(body)
            elif bulleted:
                ingredients.extend(p.strip() for p in re.split(r"\s\+\s(?=[\d½¼¾⅓⅔])", body) if p.strip())
            elif not name:
                name = _name_from_intro(body) if len(body) < 200 else ""
                if not name:
                    intro.append(body)
            else:
                intro.append(body)
        elif section == "ingredients":
            # A short line without a bullet is a sub-heading ("Pork Ribs & Glaze").
            if not bulleted and len(body) < 40 and not re.match(r"^[\d½¼¾⅓⅔]", body):
                continue
            # "1 tsp salt + ½ tsp pepper" is two ingredients
            ingredients.extend(p.strip() for p in re.split(r"\s\+\s(?=[\d½¼¾⅓⅔])", body) if p.strip())
        elif section == "steps":
            if not bulleted and steps and not re.match(r"^[A-Z][^:]{0,40}:", body) and len(body) < 60:
                steps[-1] += " " + body
            else:
                steps.append(body)
        else:
            notes.append(body)
    if not ingredients and not steps:
        raise RecipeError("Couldn't find ingredients or a method in that text. Check it has an Ingredients and a Method part.")
    recipe = normalise({
        "name": name or "Pasted recipe", "servings": servings,
        "prep_minutes": int(prep.group(1)) if prep else None, "cook_minutes": int(cook.group(1)) if cook else None,
        "ingredients": ingredients, "steps": steps,
        "description": " ".join(intro)[:300], "notes": "\n".join(notes),
    })
    return recipe


PHOTO_URL = "/grocery_saver_photos"
PHOTO_DIR = "grocery_saver_photos"


async def save_dish_photo(hass: HomeAssistant, image_b64: str) -> dict[str, Any]:
    """Keep a photo of a dish (from the phone camera) and return the link to show it."""
    if "," in image_b64[:100]:
        image_b64 = image_b64.split(",", 1)[1]
    try:
        raw = base64.b64decode(image_b64, validate=False)
    except (ValueError, TypeError) as err:
        raise RecipeError("That file isn't an image") from err
    if len(raw) < 1000:
        raise RecipeError("That image is empty")
    if len(raw) > 8_000_000:
        raise RecipeError("That photo is too big")
    if not (raw[:3] == b"\xff\xd8\xff" or raw[:8] == b"\x89PNG\r\n\x1a\n" or raw[8:12] == b"WEBP"):
        raise RecipeError("That file isn't a JPEG, PNG or WebP photo")
    ext = "png" if raw[:4] == b"\x89PNG" else "webp" if raw[8:12] == b"WEBP" else "jpg"
    fname = f"dish-{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:8]}.{ext}"
    folder = Path(hass.config.path(PHOTO_DIR))

    def _write() -> None:
        folder.mkdir(parents=True, exist_ok=True)
        (folder / fname).write_bytes(raw)

    await hass.async_add_executor_job(_write)
    return {"url": f"{PHOTO_URL}/{fname}"}


def _ai_backend(hass: HomeAssistant) -> tuple[str, str] | None:
    providers = [e for e in hass.config_entries.async_entries("llmvision")
                 if e.title != "LLM Vision Settings" and not e.disabled_by]
    providers.sort(key=lambda e: 0 if re.search(r"claude|anthropic|openai|gpt|gemini", e.title, re.I) else 1)
    if providers:
        return ("llmvision", providers[0].entry_id)
    tasks = hass.states.async_entity_ids("ai_task")
    if tasks:
        return ("ai_task", tasks[0])
    return None


async def scan_photo(hass: HomeAssistant, image_b64: str) -> dict[str, Any]:
    """Read a recipe from a photo with the AI already set up in HA (not saved yet)."""
    if "," in image_b64[:100]:
        image_b64 = image_b64.split(",", 1)[1]
    try:
        raw = base64.b64decode(image_b64, validate=False)
    except (ValueError, TypeError) as err:
        raise RecipeError("That file isn't an image") from err
    if len(raw) < 1000:
        raise RecipeError("That image is empty")
    backend = _ai_backend(hass)
    if backend is None:
        raise RecipeError("No AI found to read photos. Set up LLM Vision or an AI Task integration in HA.")
    base = hass.config.media_dirs.get("local") or hass.config.path("media")
    folder = Path(base) / "grocery_saver_recipes"
    fname = f"recipe-{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:4]}.jpg"

    def _write() -> Path:
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / fname
        path.write_bytes(raw)
        return path

    path = await hass.async_add_executor_job(_write)
    kind, target = backend
    try:
        if kind == "llmvision":
            resp = await hass.services.async_call(
                "llmvision", "image_analyzer",
                {"provider": target, "message": SCAN_PROMPT, "image_file": str(path), "max_tokens": 3000,
                 "target_width": 1800, "include_filename": False},
                blocking=True, return_response=True)
            text = (resp or {}).get("response_text", "")
        else:
            resp = await hass.services.async_call(
                "ai_task", "generate_data",
                {"task_name": "Read recipe photo", "instructions": SCAN_PROMPT, "entity_id": target,
                 "attachments": [{"media_content_id": f"media-source://media_source/local/grocery_saver_recipes/{fname}",
                                  "media_content_type": "image/jpeg"}]},
                blocking=True, return_response=True)
            data = (resp or {}).get("data", "")
            text = data if isinstance(data, str) else json.dumps(data)
    except RecipeError:
        raise
    except Exception as err:  # noqa: BLE001 - AI integrations raise all sorts
        _LOGGER.warning("Reading recipe photo failed: %s", err)
        raise RecipeError(f"The AI couldn't read it: {err}") from err
    recipe = parse_scan_reply(text)
    recipe["photo"] = fname
    return recipe


__all__ = ["MEALS", "parse_pasted_text", "save_dish_photo", "PHOTO_URL", "PHOTO_DIR", "plan_range", "plan_set", "plan_fill", "plan_budget", "BUDGET_MEALS", "plan_shopping", "plan_events", "surprise", "cooked",
           "rate", "recently_bought", "estimate_cost", "scan_photo", "parse_scan_reply", "_drop_qty"]
