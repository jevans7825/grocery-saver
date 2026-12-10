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
                meals[meal] = {"recipe_id": r["id"], "name": r["name"], "image": r.get("image"),
                               "category": r.get("category"), "servings": entry.get("servings") or r.get("servings")}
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
             rng: random.Random | None = None) -> dict[str, Any] | None:
    rng = rng or random.Random()
    today = dt_util.now().date()
    pool = [r for r in book.recipes.values()
            if (not categories or r.get("category") in categories) and r["id"] not in (exclude or set())]
    if not pool:
        return None
    return rng.choices(pool, weights=[_score(r, today) for r in pool], k=1)[0]


def plan_fill(book: RecipeBook, start: str, days: int = 7, meal: str = "Dinner",
              rng: random.Random | None = None) -> int:
    """Fill the empty `meal` slots of the week with surprise picks (no repeats)."""
    week = plan_range(book, start, days)
    used = {m["recipe_id"] for d in week for m in d["meals"].values() if m.get("recipe_id")}
    cats = {"Lunch", "Dinner"} if meal in ("Lunch", "Dinner") else {meal}
    filled = 0
    for d in week:
        if meal in d["meals"]:
            continue
        pick = surprise(book, cats, used, rng) or surprise(book, cats, None, rng)
        if not pick:
            break
        used.add(pick["id"])
        book.plan.setdefault(d["date"], {})[meal] = {"recipe_id": pick["id"], "servings": pick.get("servings")}
        filled += 1
    if filled:
        book._save()
    return filled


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


__all__ = ["MEALS", "parse_pasted_text", "save_dish_photo", "PHOTO_URL", "PHOTO_DIR", "plan_range", "plan_set", "plan_fill", "plan_shopping", "plan_events", "surprise", "cooked",
           "rate", "recently_bought", "estimate_cost", "scan_photo", "parse_scan_reply", "_drop_qty"]
