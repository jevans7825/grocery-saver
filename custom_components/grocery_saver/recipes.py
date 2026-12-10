"""Recipes: your own family recipes plus recipes found online.

Recipes are stored in Home Assistant's own storage (``.storage/grocery_saver.recipes``),
so they are included in HA backups. Online sources:

* TheMealDB (free recipe API) for searching by name or ingredient.
* Any recipe web page: most recipe sites publish the recipe as schema.org
  ``Recipe`` JSON-LD for search engines, which is what the importer reads.
"""

from __future__ import annotations

import asyncio
from fractions import Fraction
import html as html_lib
import ipaddress
import json
import logging
import re
import socket
import time
from typing import Any
from urllib.parse import urlparse
import uuid

import aiohttp

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store

_LOGGER = logging.getLogger(__name__)

STORAGE_KEY = "grocery_saver.recipes"
STORAGE_VERSION = 1
MEALDB = "https://www.themealdb.com/api/json/v1/1"
FETCH_TIMEOUT = aiohttp.ClientTimeout(total=20)
MAX_PAGE_BYTES = 4 * 1024 * 1024
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-AU,en;q=0.9",
}

CATEGORIES = ["Breakfast", "Lunch", "Dinner", "Dessert", "Baking", "Snacks", "Sides", "Drinks"]
# Checked in this order; the first category with a matching word wins.
CATEGORY_WORDS = [
    ("Drinks", r"drinks?|smoothie|cocktail|mocktail|juice|lemonade|milkshake|shake|punch|iced tea|coffee|cordial"),
    ("Breakfast", r"breakfast|brunch|pancakes?|waffles?|porridge|oats|overnight oats|granola|muesli|omelett?e|"
                  r"french toast|scrambled|eggs benedict|crumpets?|bircher"),
    ("Baking", r"baking|bake[ds]? goods|cakes?|cupcakes?|muffins?|bread|loaf|cookies?|biscuits?|scones?|brownies?|"
               r"slices?|banana bread|focaccia|rolls|buns?|pastry|pastries|tarts?|friands?|lamingtons?|anzac"),
    ("Dessert", r"desserts?|puddings?|puds?|crumble|pavlova|trifle|mousse|cheesecake|ice cream|gelato|sorbet|custard|"
                r"brulee|tiramisu|sweets?|panna cotta|sticky date|parfait|fudge"),
    ("Snacks", r"snacks?|starters?|appeti[sz]ers?|dips?|finger food|canap[eé]s?|nachos|chips|popcorn|bliss balls?|"
               r"sausage rolls?|party food"),
    ("Sides", r"sides?|side dish|salads?|slaw|coleslaw|roast potatoes|mash|mashed|vegetables|veggies|gravy|sauces?"),
    ("Lunch", r"lunch|sandwich(?:es)?|wraps?|toasties?|soups?|burgers?|quiche|frittata|lunchbox"),
    ("Dinner", r"dinner|mains?|main course|curry|pasta|lasagne|lasagna|stew|casserole|roast|stir.?fry|risotto|pie|"
               r"chicken|beef|lamb|pork|fish|seafood|steak|mince|sausages?|bolognese|tacos?|pizza"),
]


_MAIN_MEAT = r"chicken|beef|lamb|pork|fish|steak|ribs|mince|sausages?|seafood|salmon|prawns?|schnitzel|chops?"


# ------------------------------------------------------------ gluten-free

_GF_MARK_RE = re.compile(r"\bgluten[\s-]*free\b|\bcoeliac\b|\bceliac\b|\bgf\b", re.I)
# Ingredient words that usually mean gluten, with what to use instead. First match wins.
_GLUTEN_WORDS: list[tuple[str, str]] = [
    (r"self[\s-]*rais(?:ing|ed) flour", "gluten-free self-raising flour"),
    (r"wheaten cornflour", "maize cornflour"),
    (r"\bflour\b", "gluten-free plain flour"),
    (r"bread ?crumbs?|\bpanko\b", "gluten-free breadcrumbs"),
    (r"\bsoy sauce\b|\bsoya sauce\b|\bkecap manis\b", "tamari or gluten-free soy sauce"),
    (r"\boyster sauce\b|\bhoisin\b|\bteriyaki\b", "a gluten-free one (check the label)"),
    (r"\bworcestershire\b", "a gluten-free one (check the label)"),
    (r"\b(?:spaghetti|penne|fettuccine|fettucine|linguine|lasagne|lasagna|macaroni|fusilli|rigatoni|tagliatelle|"
     r"pappardelle|orzo|risoni|ravioli|tortellini|pasta)\b", "gluten-free pasta"),
    (r"\b(?:hokkien|udon|ramen|egg|lo mein|chow mein|soba|instant) noodles?\b|\bnoodles?\b", "rice noodles"),
    (r"\bgnocchi\b", "gluten-free gnocchi"),
    (r"\bcous ?cous\b|\bbulgur\b|\bburghul\b|\bfreekeh\b|\bsemolina\b|\bbarley\b|\bspelt\b|\brye\b",
     "quinoa or rice"),
    (r"\bpuff pastry\b|\bshortcrust\b|\bfilo\b|\bphyllo\b|\bpastry\b", "gluten-free pastry"),
    (r"\btortillas?\b|\bwraps?\b|\bpita\b|\bnaan\b|\blavash\b|\bflatbreads?\b", "corn tortillas or gluten-free wraps"),
    (r"\bbread\b|\bbuns?\b|\brolls?\b|\bbaguette\b|\bsourdough\b|\bbrioche\b|\bcroutons?\b|\bmuffins?\b",
     "gluten-free bread"),
    (r"\bbiscuits?\b|\bcrackers?\b|\bcookies?\b|\bweet-?bix\b|\bcereal\b", "a gluten-free one"),
    (r"\boats\b|\boatmeal\b|\brolled oats\b", "gluten-free oats (oats aren't safe for coeliacs)"),
    (r"\bbeer\b|\bale\b|\bstout\b|\bmalt\b", "gluten-free beer, or stock"),
    (r"\bstock (?:cubes?|powder)\b|\bgravy\b|\bbouillon\b", "a gluten-free stock or gravy (check the label)"),
    (r"\bsausages?\b|\bchorizo\b|\bsalami\b|\bmeatballs?\b|\bschnitzels?\b|\bcrumbed\b",
     "gluten-free ones (check the label)"),
    (r"\bwheat\b|\bseitan\b", "a gluten-free swap"),
]
_GLUTEN_RES = [(re.compile(w, re.I), swap) for w, swap in _GLUTEN_WORDS]
# Safe versions of the words above.
_GLUTEN_SAFE_RE = re.compile(
    r"gluten[\s-]*free|\bgf\b|\btamari\b|\b(?:rice|corn|maize|almond|coconut|tapioca|potato|chickpea|buckwheat|"
    r"besan|sorghum|arrowroot|cassava|lentil|quinoa|millet|banana) (?:flour|noodles?|pasta|tortillas?|wraps?|"
    r"vermicelli|crackers?|bread|starch)\b|\bcornflour\b(?!.*wheat)|\bcornstarch\b|\bglass noodles?\b|"
    r"\bvermicelli\b|\bspring roll wrappers?\b|\brice paper\b|\blettuce (?:cups?|wraps?)\b|\bbread ?and ?butter pickles?\b|"
    r"\bmalt vinegar\b|\bsweet potato\b",
    re.I,
)


def looks_gluten_free(name: str, tags: list[str] | None = None) -> bool:
    """Whether the recipe says it's gluten-free (in its name or tags)."""
    return bool(_GF_MARK_RE.search(" | ".join([name or "", *(tags or [])])))


def gluten_check(ingredients: list[str] | None) -> list[dict[str, str]]:
    """Ingredient lines that usually have gluten, with a swap. Lines that say gluten-free are skipped."""
    out: list[dict[str, str]] = []
    for line in ingredients or []:
        text = _clean(line)
        if not text or text.endswith(":"):
            continue
        if _GLUTEN_SAFE_RE.search(text) and not re.search(r"\bwheat|\bbarley\b|\brye\b", text, re.I):
            continue
        for rx, swap in _GLUTEN_RES:
            if rx.search(text):
                out.append({"line": text, "swap": swap})
                break
    return out


def guess_category(name: str, tags: list[str] | None = None) -> str:
    """Best-guess category from the recipe's tags, then its name. Dinner if nothing fits."""
    for text in (" | ".join(tags or []), name or ""):
        text = text.lower()
        for cat, words in CATEGORY_WORDS:
            if re.search(rf"\b(?:{words})\b", text):
                # "Pork ribs with corn and chips" is dinner, not a snack or a side.
                if cat in ("Snacks", "Sides") and re.search(rf"\b(?:{_MAIN_MEAT})\b", text):
                    return "Dinner"
                return cat
    return "Dinner"


TEXT_FIELDS = ("name", "description", "author", "notes", "image", "source", "source_name")
NUM_FIELDS = ("servings", "prep_minutes", "cook_minutes")

# Things nearly every kitchen has; unticked by default when adding to the list.
PANTRY = {
    "salt", "pepper", "black pepper", "salt and pepper", "sea salt", "water", "ice", "boiling water",
    "cold water", "warm water", "hot water", "salt & pepper", "kosher salt", "ground black pepper",
    "cracked black pepper", "cooking spray", "oil spray",
}

# Sold one at a time, so "3 carrots" means buy 3. Anything else ("6 eggs",
# "4 chicken thighs") comes in a pack, and the count is left off.
SOLD_EACH = {
    "onion", "brown onion", "red onion", "white onion", "spanish onion", "carrot", "lemon", "lime", "orange",
    "apple", "banana", "pear", "avocado", "capsicum", "red capsicum", "green capsicum", "zucchini",
    "cucumber", "lebanese cucumber", "eggplant", "tomato", "mango", "sweet potato", "potato", "leek",
    "broccoli", "cauliflower", "cabbage", "lettuce", "iceberg lettuce", "cos lettuce", "corn cob",
    "corn", "pumpkin", "butternut pumpkin", "fennel", "celeriac", "pineapple", "rockmelon", "watermelon",
    "garlic bulb", "chilli", "red chilli", "long red chilli", "shallot", "eschalot", "baguette",
}

# Cooking measures: the amount means nothing at the shops, so it's dropped.
COOK_UNITS = (
    "cups", "cup", "c", "tablespoons", "tablespoon", "tbsps", "tbsp", "tbs", "tbl", "tb", "teaspoons",
    "teaspoon", "tsps", "tsp", "ts", "tblsps", "tblsp", "tbls", "tbsp.", "dessertspoons", "dessertspoon", "pinches", "pinch", "dashes", "dash", "handfuls", "handful",
    "sprigs", "sprig", "cloves", "clove", "slices", "slice", "sticks", "stick", "knobs", "knob",
    "splash", "drizzle", "bunches", "bunch", "heads", "head", "stalks", "stalk", "leaves",
    "sheets", "sheet", "rashers", "rasher", "fillets", "fillet", "pieces", "piece", "lb", "lbs",
    "pounds", "pound", "oz", "ounces", "ounce", "fl oz", "pint", "pints", "quart", "quarts",
    "cans", "can", "tins", "tin", "packets", "packet", "pkt", "jars", "jar",
)
# Metric weights and volumes: worth keeping, they help pick the pack size.
SHOP_UNITS = {"g": "g", "gram": "g", "grams": "g", "gr": "g", "kg": "kg", "kgs": "kg", "kilo": "kg",
              "kilos": "kg", "kilogram": "kg", "kilograms": "kg", "ml": "ml", "millilitres": "ml",
              "milliliters": "ml", "l": "L", "ltr": "L", "ltrs": "L", "litre": "L", "litres": "L", "liter": "L", "liters": "L"}
UNICODE_FRACTIONS = {"½": "1/2", "⅓": "1/3", "⅔": "2/3", "¼": "1/4", "¾": "3/4", "⅕": "1/5", "⅛": "1/8",
                     "⅜": "3/8", "⅝": "5/8", "⅞": "7/8", "⅙": "1/6", "⅚": "5/6"}
_NUM = r"(?:\d+\s+\d+/\d+|\d+/\d+|\d+(?:[.,]\d+)?)"
_AMOUNT_RE = re.compile(rf"^\s*(?P<a>{_NUM})(?:\s*(?:-|–|to)\s*(?P<b>{_NUM}))?\s*", re.I)
_UNIT_RE = re.compile(
    r"^(?P<u>" + "|".join(sorted({re.escape(u) for u in (*COOK_UNITS, *SHOP_UNITS)}, key=len, reverse=True))
    + r")\.?(?=[\s,(/–-]|$)\s*(?:of\s+)?",
    re.I,
)
_NOISE_RE = re.compile(
    r"\b(?:finely|roughly|thinly|coarsely|freshly|lightly|well)?\s*"
    r"(?:chopped|sliced|minced|peeled|beaten|melted|softened|sifted|trimmed|halved|quartered|"
    r"to taste|optional|for serving|to serve|for garnish|at room temperature|room temperature|"
    r"divided|packed|heaped|level|large|medium|small|extra)\b",
    re.I,
)


class RecipeError(Exception):
    """A recipe couldn't be found, fetched or read."""


# ---------------------------------------------------------------- text helpers


def _clean(text: Any) -> str:
    """Plain text: unescape entities, drop tags, squash whitespace."""
    if text is None:
        return ""
    if isinstance(text, (int, float)):
        return str(text)
    if isinstance(text, list):
        text = " ".join(_clean(t) for t in text)
    if isinstance(text, dict):
        text = text.get("text") or text.get("name") or ""
    text = re.sub(r"<br\s*/?>", "\n", str(text), flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html_lib.unescape(html_lib.unescape(text))
    text = re.sub(r"[ \t\r\f\v ]+", " ", text)
    return re.sub(r"\s*\n\s*", "\n", text).strip()


def iso_minutes(value: Any) -> int | None:
    """ISO 8601 duration (PT1H30M) -> minutes."""
    if not value or not isinstance(value, str):
        return None
    m = re.fullmatch(r"P(?:(\d+)D)?(?:T(?:(\d+(?:\.\d+)?)H)?(?:(\d+(?:\.\d+)?)M)?(?:(\d+(?:\.\d+)?)S)?)?",
                     value.strip().upper())
    if not m or not any(m.groups()):
        return None
    d, h, mi, s = (float(g) if g else 0.0 for g in m.groups())
    total = round(d * 1440 + h * 60 + mi + s / 60)
    return total or None


def parse_servings(value: Any) -> int | None:
    if isinstance(value, list):
        for v in value:
            n = parse_servings(v)
            if n:
                return n
        return None
    if isinstance(value, (int, float)):
        return int(value) or None
    m = re.search(r"\d+", str(value or ""))
    return int(m.group()) if m and 0 < int(m.group()) < 1000 else None


def _split_lines(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [line.strip(" -•*\t") for line in value.splitlines() if line.strip(" -•*\t")]
    return [line for v in value for line in _split_lines(v)]


def normalise(recipe: dict[str, Any]) -> dict[str, Any]:
    """Tidy a recipe from the card, a service call or an importer."""
    out: dict[str, Any] = {}
    for f in TEXT_FIELDS:
        out[f] = str(recipe.get(f) or "").strip()
    if not out["name"]:
        raise RecipeError("A recipe needs a name")
    for f in NUM_FIELDS:
        try:
            v = int(float(recipe.get(f) or 0))
        except (TypeError, ValueError):
            v = 0
        out[f] = v if v > 0 else None
    out["ingredients"] = _split_lines(recipe.get("ingredients"))
    steps = recipe.get("steps")
    if isinstance(steps, str):
        # One step per line; a numbered "1." prefix is dropped.
        steps = steps.splitlines()
    out["steps"] = [re.sub(r"^\s*(?:step\s*)?\d+[.)]\s*", "", _clean(s), flags=re.I)
                    for s in (steps or []) if _clean(s)]
    tags = recipe.get("tags") or []
    if isinstance(tags, str):
        tags = tags.split(",")
    seen: list[str] = []
    for t in tags:
        t = str(t).strip().strip("#")
        if t and t.lower() not in [s.lower() for s in seen]:
            seen.append(t[:30])
    out["tags"] = seen[:12]
    cat = str(recipe.get("category") or "").strip().title()
    out["category"] = cat if cat in CATEGORIES else guess_category(out["name"], out["tags"])
    out["family"] = bool(recipe.get("family"))
    out["favourite"] = bool(recipe.get("favourite"))
    gf = recipe.get("gluten_free")
    out["gluten_free"] = bool(gf) if gf is not None else looks_gluten_free(out["name"], out["tags"])
    return out


# ------------------------------------------------------------ JSON-LD importer


def _find_recipe_nodes(data: Any) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    if isinstance(data, list):
        for d in data:
            found += _find_recipe_nodes(d)
    elif isinstance(data, dict):
        t = data.get("@type")
        types = t if isinstance(t, list) else [t]
        if any(str(x).lower() == "recipe" for x in types):
            found.append(data)
        for key in ("@graph", "mainEntity", "mainEntityOfPage", "itemListElement"):
            if key in data and isinstance(data[key], (list, dict)):
                found += _find_recipe_nodes(data[key])
    return found


def _image(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, list) and value:
        return _image(value[-1] if isinstance(value[0], str) and len(value) > 1 else value[0])
    if isinstance(value, dict):
        return str(value.get("url") or value.get("contentUrl") or "")
    return ""


def _instructions(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        text = _clean(value)
        parts = [p for p in re.split(r"\n+", text) if p.strip()]
        return parts
    if isinstance(value, dict):
        t = str(value.get("@type", "")).lower()
        if t == "howtosection" or "itemListElement" in value:
            steps = _instructions(value.get("itemListElement"))
            name = _clean(value.get("name"))
            return ([f"{name}:"] if name and steps else []) + steps
        # One step, even if the site broke its text over several lines.
        text = re.sub(r"\s*\n\s*", " ", _clean(value.get("text") or value.get("name") or value.get("description")))
        return [text] if text else []
    out: list[str] = []
    for v in value:
        out += _instructions(v)
    return out


def _author(value: Any) -> str:
    if isinstance(value, list) and value:
        return _author(value[0])
    if isinstance(value, dict):
        return _clean(value.get("name"))
    return _clean(value)


def recipe_from_jsonld(node: dict[str, Any], url: str = "") -> dict[str, Any]:
    tags: list[str] = []
    for key in ("recipeCategory", "recipeCuisine", "keywords"):
        v = node.get(key)
        if isinstance(v, str):
            v = v.split(",")
        for t in v or []:
            t = _clean(t)
            if t and len(t) <= 30:
                tags.append(t)
    diets = node.get("suitableForDiet")
    for diet in diets if isinstance(diets, list) else [diets]:
        if isinstance(diet, str) and "glutenfree" in diet.lower().replace(" ", "").replace("-", ""):
            tags.insert(0, "Gluten free")
    host = urlparse(url).hostname or ""
    publisher = node.get("publisher")
    source_name = _clean(publisher.get("name")) if isinstance(publisher, dict) else ""
    return normalise({
        "name": _clean(node.get("name")),
        "description": _clean(node.get("description"))[:600],
        "author": _author(node.get("author")),
        "image": _image(node.get("image")),
        "source": url,
        "source_name": source_name or host.removeprefix("www."),
        "servings": parse_servings(node.get("recipeYield")),
        "prep_minutes": iso_minutes(node.get("prepTime")),
        "cook_minutes": iso_minutes(node.get("cookTime")) or iso_minutes(node.get("totalTime")),
        "ingredients": [_clean(i) for i in (node.get("recipeIngredient") or node.get("ingredients") or [])
                        if _clean(i)],
        "steps": _instructions(node.get("recipeInstructions")),
        "tags": tags,
    })


def parse_recipe_page(page: str, url: str = "") -> dict[str, Any]:
    """Find the schema.org Recipe in a web page."""
    for m in re.finditer(
        r"<script[^>]+type\s*=\s*[\"']application/ld\+json[\"'][^>]*>(.*?)</script>", page, re.S | re.I
    ):
        raw = m.group(1).strip()
        try:
            data = json.loads(raw)
        except ValueError:
            try:  # Some sites leave raw control characters inside strings.
                data = json.loads(re.sub(r"[\x00-\x1f]", " ", raw))
            except ValueError:
                continue
        for node in _find_recipe_nodes(data):
            try:
                recipe = recipe_from_jsonld(node, url)
            except RecipeError:
                continue
            if recipe["ingredients"]:
                return recipe
    raise RecipeError("No recipe found on that page. Try the recipe's own page rather than a list or search page.")


# --------------------------------------------------------------- TheMealDB


def recipe_from_mealdb(meal: dict[str, Any]) -> dict[str, Any]:
    ingredients = []
    for i in range(1, 21):
        name = (meal.get(f"strIngredient{i}") or "").strip()
        if not name:
            continue
        measure = (meal.get(f"strMeasure{i}") or "").strip()
        ingredients.append(f"{measure} {name}".strip())
    tags = [meal.get("strCategory"), meal.get("strArea"), *(meal.get("strTags") or "").split(",")]
    source = meal.get("strSource") or f"https://www.themealdb.com/meal/{meal.get('idMeal')}"
    return {
        **normalise({
            "name": meal.get("strMeal"),
            "image": meal.get("strMealThumb"),
            "source": source,
            "source_name": urlparse(source).hostname.removeprefix("www.") if meal.get("strSource") else "TheMealDB",
            "ingredients": ingredients,
            "steps": _instructions(meal.get("strInstructions")),
            "tags": [t for t in tags if t and t.strip() and t.strip().lower() != "unknown"],
        }),
        "online_id": f"mealdb:{meal.get('idMeal')}",
    }


# ------------------------------------------------- ingredients -> shopping list


def _to_number(text: str) -> float:
    text = text.replace(",", ".").strip()
    if " " in text:
        whole, frac = text.split(None, 1)
        return float(whole) + float(Fraction(frac))
    return float(Fraction(text)) if "/" in text else float(text)


def _fmt_number(n: float) -> str:
    if abs(n - round(n)) < 0.05:
        return str(int(round(n)))
    for den in (2, 3, 4, 8):
        if abs(n * den - round(n * den)) < 0.05:
            whole, rest = divmod(round(n * den), den)
            frac = str(Fraction(rest, den))
            return f"{whole} {frac}" if whole else frac
    return f"{n:.1f}".rstrip("0").rstrip(".")


def _size(n: float, unit: str) -> str:
    """"1000g" -> "1kg", "1500ml" -> "1.5L"."""
    if unit in ("g", "ml") and n >= 1000:
        n, unit = n / 1000, "kg" if unit == "g" else "L"
    return f"{round(n, 2):g}{unit}"


def _fix_fractions(line: str) -> str:
    for ch, rep in UNICODE_FRACTIONS.items():
        line = re.sub(rf"(\d)\s*{ch}", rf"\1 {rep}", line).replace(ch, rep)
    return line


def scale_line(line: str, factor: float) -> str:
    """Scale the leading amount of an ingredient line ("2 cups flour" x1.5 -> "3 cups flour")."""
    if abs(factor - 1) < 1e-6:
        return line
    fixed = _fix_fractions(line)
    m = _AMOUNT_RE.match(fixed)
    if not m:
        return line
    try:
        a = _fmt_number(_to_number(m.group("a")) * factor)
        b = _fmt_number(_to_number(m.group("b")) * factor) if m.group("b") else None
    except (ValueError, ZeroDivisionError):
        return line
    amount = f"{a}-{b}" if b else a
    rest = fixed[m.end():]
    alt = re.match(rf"^(\S+\s*/\s*)({_NUM})", rest)  # "1 kg / 2 lb"
    if alt:
        try:
            rest = alt.group(1) + _fmt_number(_to_number(alt.group(2)) * factor) + rest[alt.end():]
        except (ValueError, ZeroDivisionError):
            pass
    sep = "" if re.match(r"^(g|kg|ml|l)\b", rest, re.I) else " "
    return f"{amount}{sep}{rest}".strip()


def shopping_item(line: str) -> tuple[str, bool]:
    """Turn an ingredient line into a shopping list item.

    Returns (item, include). ``include`` is False for pantry basics like salt and water.
    """
    text = _fix_fractions(_clean(line))
    paren_size = re.search(rf"\(\s*({_NUM})\s*(g|kg|ml|l|ltr)\b[^)]*\)", text, re.I)
    while True:  # "(about 2 cups)", nested "((ground beef) (Note 1))"
        stripped = re.sub(r"\([^()]*\)", " ", text)
        if stripped == text:
            break
        text = stripped
    text = text.replace("(", " ").replace(")", " ")
    qty: float | None = None
    size = ""
    m = _AMOUNT_RE.match(text)
    if m:
        try:
            qty = _to_number(m.group("b") or m.group("a"))
        except (ValueError, ZeroDivisionError):
            qty = None
        text = text[m.end():]
    u = _UNIT_RE.match(text)
    if u:
        unit = u.group("u").lower()
        text = text[u.end():]
        # "800g–1 kg potatoes": buy the bigger amount
        rng = re.match(rf"^\s*(?:–|-|to)\s*({_NUM})\s*", text)
        if rng:
            u_rng = _UNIT_RE.match(text[rng.end():])
            try:
                qty = _to_number(rng.group(1))
                if u_rng:
                    unit = u_rng.group("u").lower()
            except (ValueError, ZeroDivisionError):
                pass
            text = text[rng.end() + (u_rng.end() if u_rng else 0):]
        # "1 kg / 2 lb beef": drop the other measurement
        alt = re.match(rf"^/\s*{_NUM}\s*", text)
        if alt:
            u_alt = _UNIT_RE.match(text[alt.end():])
            text = text[alt.end() + (u_alt.end() if u_alt else 0):]
        if unit in SHOP_UNITS and qty:
            size = _size(qty, SHOP_UNITS[unit])
        qty = None  # "2 cups" or "500 g": don't buy 2 or 500 of them
    else:
        # "1 x 400g can tomatoes" / "2 (400g) tins"
        text = re.sub(r"^x\s+", "", text, flags=re.I)
        m2 = re.match(rf"^({_NUM})\s*(g|kg|ml|l|ltr)\b\.?\s*", text, re.I)
        if m2:
            size = _size(_to_number(m2.group(1)), SHOP_UNITS[m2.group(2).lower()])
            text = text[m2.end():]
            u2 = _UNIT_RE.match(text)
            if u2:
                text = text[u2.end():]
    # "vegetable or canola oil" -> "vegetable oil"
    alt_or = re.match(r"^\s*([a-z]+)\s+or\s+[a-z]+\s+(oil|sugar|flour|vinegar|milk|cream|rice|stock|sauce|cheese|mince)\b(.*)$",
                      text, re.I)
    if alt_or:
        text = f"{alt_or.group(1)} {alt_or.group(2)}{alt_or.group(3)}"
    # "onion, finely diced" -> "onion"; "or ..." alternatives dropped
    text = re.split(r",|;|\bor\b|\bplus\b|\s\+\s|\bfor the\b|\bfor frying\b", text, maxsplit=1, flags=re.I)[0]
    text = _NOISE_RE.sub(" ", text)
    text = re.sub(r"^\s*(?:of|a|an|the|each|garnish|to garnish)\s+", "", text, flags=re.I)
    text = re.sub(r"\s+", " ", text).strip(" .-*:")
    if not text:
        text = _clean(line)
    name = text[:1].upper() + text[1:]
    if not size and paren_size:
        size = _size(_to_number(paren_size.group(1)), SHOP_UNITS[paren_size.group(2).lower()])
    if size:
        name = f"{name} {size}"
    seasoning = set(re.findall(r"[a-z]+", text.lower())) <= {
        "salt", "pepper", "black", "white", "and", "sea", "ground", "cracked", "kosher", "fresh", "flaky"}
    include = not seasoning and text.lower() not in PANTRY and not re.fullmatch(r"(?:sea |kosher )?salt.*|.*\bto taste\b.*",
                                                               _clean(line).lower())
    singular = re.sub(r"(?:es|s)$", "", text.lower()) if text.lower().endswith(("oes", "ches", "shes")) \
        else re.sub(r"s$", "", text.lower())
    sold_each = text.lower() in SOLD_EACH or singular in SOLD_EACH
    if qty and qty >= 2 and not size and sold_each and abs(qty - round(qty)) < 0.01:
        name = f"{int(round(qty))} x {name}"
    return name, include


# ------------------------------------------------------------ what can I make

# Assumed to be in the cupboard when "I have the basics" is on.
BASICS = {
    "oil", "olive oil", "vegetable oil", "canola oil", "cooking oil", "extra virgin olive oil", "sugar",
    "white sugar", "caster sugar", "brown sugar", "flour", "plain flour", "all purpose flour", "self raising flour",
    "butter", "unsalted butter", "salted butter", "garlic", "garlic clove", "black pepper", "pepper", "salt",
    "baking powder", "baking soda", "bicarbonate of soda", "vanilla", "vanilla extract", "soy sauce", "honey",
    "vinegar", "white vinegar", "tomato paste", "stock cube", "chicken stock", "beef stock", "vegetable stock",
    "cornflour", "cornstarch", "milk", "eggs", "egg", "dried oregano", "dried thyme", "paprika", "cumin",
    "ground cumin", "cinnamon", "ground cinnamon", "chilli flakes", "mixed herbs", "ketchup", "tomato sauce",
}
_SKIP_WORDS = {"fresh", "dried", "ground", "chopped", "large", "small", "medium", "free", "range", "organic",
               "whole", "raw", "cooked", "frozen", "boneless", "skinless", "of", "and", "the", "a", "x"}
_CATEGORY_GROUPS = {"meal": {"Lunch", "Dinner"}, "meals": {"Lunch", "Dinner"}, "main": {"Lunch", "Dinner"},
                    "dessert": {"Dessert", "Baking"}, "sweet": {"Dessert", "Baking"}}


def _stem(word: str) -> str:
    if len(word) > 4 and word.endswith("oes"):
        return word[:-2]
    if len(word) > 4 and word.endswith(("ches", "shes", "sses")):
        return word[:-2]
    if len(word) > 3 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def _words(text: str) -> set[str]:
    text = re.sub(r"\b\d+(?:\.\d+)?\s*(?:g|kg|ml|l)\b", " ", text.lower())
    return {_stem(w) for w in re.findall(r"[a-z]+", text) if w not in _SKIP_WORDS and len(w) > 1}


def _have_it(item: str, have_words: list[set[str]]) -> bool:
    """True when every word of something you have is in the ingredient ("chicken" ⊂ "chicken thigh fillets")."""
    words = _words(item)
    return any(h and h <= words for h in have_words)


def _drop_qty(item: str) -> str:
    return re.sub(r"^\d+ x ", "", item)


def _is_basic(item: str) -> bool:
    name = re.sub(r"\s+\d+(?:\.\d+)?(?:g|kg|ml|L)$", "", _drop_qty(item)).lower().strip()
    name = re.sub(r"^(?:crushed|minced|chopped|garnish|fresh|freshly|dried|ground|grated)\s+", "", name)
    return name in BASICS or _stem(name) in BASICS


def _category_filter(category: str | None) -> set[str]:
    c = (category or "").strip().lower()
    if not c or c in ("any", "all"):
        return set()
    if c in _CATEGORY_GROUPS:
        return _CATEGORY_GROUPS[c]
    return {c.title()} if c.title() in CATEGORIES else set()


# ------------------------------------------------------------------ the book


class RecipeBook:
    """All saved recipes, plus online search and import."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self._store = Store[dict[str, Any]](hass, STORAGE_VERSION, STORAGE_KEY)
        self.recipes: dict[str, dict[str, Any]] = {}
        self._listeners: list[Any] = []
        self._online_cache: dict[str, dict[str, Any]] = {}
        # Meal plan: {"YYYY-MM-DD": {"Breakfast"|"Lunch"|"Dinner": {"recipe_id", "servings"}}}
        self.plan: dict[str, dict[str, dict[str, Any]]] = {}
        # Takeaway places the family picks from in the plan (None = not set up yet, use the starter list).
        self.takeaway: list[dict[str, Any]] | None = None
        # Last "plan to a budget" settings and result: {"budget", "people", "meals", "keep", "start", "total", ...}
        self.budget: dict[str, Any] = {}

    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        self.plan = data.get("plan", {})
        self.takeaway = data.get("takeaway")
        self.budget = data.get("budget") or {}
        self.recipes = {r["id"]: r for r in data.get("recipes", []) if r.get("id")}
        missing = [r for r in self.recipes.values() if r.get("category") not in CATEGORIES]
        for r in missing:  # saved before categories existed
            r["category"] = guess_category(r.get("name", ""), r.get("tags"))
        no_gf = [r for r in self.recipes.values() if "gluten_free" not in r]
        for r in no_gf:  # saved before the gluten-free flag existed
            r["gluten_free"] = looks_gluten_free(r.get("name", ""), r.get("tags"))
        if missing or no_gf:
            self._save()

    def _save(self) -> None:
        self._store.async_delay_save(lambda: {"recipes": list(self.recipes.values()), "plan": self.plan,
                                                 "takeaway": self.takeaway, "budget": self.budget}, 5)
        for cb in list(self._listeners):
            cb()

    def add_listener(self, cb) -> Any:
        self._listeners.append(cb)
        return lambda: self._listeners.remove(cb)

    # -- saved recipes
    def summaries(self) -> list[dict[str, Any]]:
        out = []
        for r in self.recipes.values():
            out.append({k: r.get(k) for k in (
                "id", "name", "image", "family", "favourite", "author", "tags", "servings", "category",
                "rating", "cooked_count", "last_cooked", "gluten_free",
                "prep_minutes", "cook_minutes", "source_name", "updated")}
                | {"ingredient_count": len(r.get("ingredients", [])),
                   "gluten_flags": len(gluten_check(r.get("ingredients")))})
        out.sort(key=lambda r: (not r["favourite"], r["name"].lower()))
        return out

    def get(self, recipe_id: str) -> dict[str, Any]:
        recipe = self.recipes.get(recipe_id)
        if recipe is None:
            # Allow automations to use the name instead of the id.
            matches = [r for r in self.recipes.values() if r["name"].lower() == str(recipe_id).lower().strip()]
            if not matches:
                raise RecipeError(f"No recipe called {recipe_id!r}")
            recipe = matches[0]
        return recipe

    def save(self, data: dict[str, Any]) -> dict[str, Any]:
        recipe = normalise(data)
        now = time.time()
        rid = data.get("id")
        if rid and rid in self.recipes:
            recipe = {**self.recipes[rid], **recipe, "id": rid, "updated": now}
        else:
            recipe |= {"id": uuid.uuid4().hex[:12], "created": now, "updated": now}
            if data.get("online_id"):
                recipe["online_id"] = data["online_id"]
        self.recipes[recipe["id"]] = recipe
        self._save()
        return recipe

    def delete(self, recipe_id: str) -> None:
        recipe = self.get(recipe_id)
        del self.recipes[recipe["id"]]
        self._save()

    def set_gluten_free(self, recipe_id: str, gluten_free: bool) -> dict[str, Any]:
        recipe = self.get(recipe_id)
        recipe["gluten_free"] = bool(gluten_free)
        recipe["updated"] = time.time()
        self._save()
        return recipe

    def set_favourite(self, recipe_id: str, favourite: bool) -> dict[str, Any]:
        recipe = self.get(recipe_id)
        recipe["favourite"] = bool(favourite)
        self._save()
        return recipe

    # -- online
    async def _get_json(self, url: str) -> Any:
        session = async_get_clientsession(self.hass)
        try:
            async with session.get(url, headers=HEADERS, timeout=FETCH_TIMEOUT) as r:
                if r.status != 200:
                    raise RecipeError(f"Recipe search failed (HTTP {r.status})")
                return await r.json(content_type=None)
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as err:
            raise RecipeError(f"Recipe search failed: {err}") from err

    async def async_search_online(self, query: str) -> list[dict[str, Any]]:
        """Search TheMealDB by recipe name, then by main ingredient."""
        query = query.strip()
        if not query:
            return []
        from urllib.parse import quote

        data = await self._get_json(f"{MEALDB}/search.php?s={quote(query)}")
        meals = (data or {}).get("meals") or []
        results = [recipe_from_mealdb(m) for m in meals]
        if len(results) < 8:
            # "chicken" or "chicken curry": also look the words up as main ingredients,
            # best name matches first.
            words = [w for w in re.findall(r"[a-z]+", query.lower()) if len(w) > 2]
            have = {r["online_id"] for r in results}
            extra: dict[str, tuple[int, dict[str, Any]]] = {}
            for ing in dict.fromkeys([query.lower().replace(" ", "_"), *words]):
                data = await self._get_json(f"{MEALDB}/filter.php?i={quote(ing)}")
                for m in (data or {}).get("meals") or []:
                    oid = f"mealdb:{m.get('idMeal')}"
                    name = (m.get("strMeal") or "").lower()
                    score = sum(w in name for w in words)
                    if oid in have or (len(words) > 1 and score == 0):
                        continue
                    if oid not in extra or extra[oid][0] < score:
                        extra[oid] = (score, m)
            for oid, (_score, m) in sorted(extra.items(), key=lambda kv: -kv[1][0])[:24]:
                results.append({"online_id": oid, "name": m.get("strMeal", ""), "image": m.get("strMealThumb", ""),
                                "partial": True, "source_name": "TheMealDB", "ingredients": [], "steps": [],
                                "tags": []})
        saved = {r.get("online_id") for r in self.recipes.values()}
        for r in results:
            r["saved"] = r["online_id"] in saved
            if not r.get("partial"):
                self._online_cache[r["online_id"]] = r
        return results[:30]

    async def async_online_recipe(self, online_id: str) -> dict[str, Any]:
        """Full details of one search result."""
        if online_id in self._online_cache:
            return self._online_cache[online_id]
        if not online_id.startswith("mealdb:"):
            raise RecipeError("Unknown recipe")
        data = await self._get_json(f"{MEALDB}/lookup.php?i={online_id.split(':', 1)[1]}")
        meals = (data or {}).get("meals") or []
        if not meals:
            raise RecipeError("That recipe is no longer online")
        recipe = recipe_from_mealdb(meals[0])
        self._online_cache[online_id] = recipe
        return recipe

    async def _check_public(self, url: str) -> None:
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            raise RecipeError("Paste a full web link starting with https://")
        try:
            infos = await asyncio.get_running_loop().getaddrinfo(parsed.hostname, None, type=socket.SOCK_STREAM)
        except OSError as err:
            raise RecipeError(f"Can't find {parsed.hostname}") from err
        for info in infos:
            ip = ipaddress.ip_address(info[4][0])
            if not ip.is_global:
                raise RecipeError("Only public recipe websites can be imported")

    async def async_import_url(self, url: str) -> dict[str, Any]:
        """Read the recipe from a web page (not saved yet)."""
        url = url.strip()
        await self._check_public(url)
        session = async_get_clientsession(self.hass)
        try:
            async with session.get(url, headers=HEADERS, timeout=FETCH_TIMEOUT, max_redirects=5) as r:
                if r.status in (401, 403, 429):
                    raise RecipeError("That website refused the request. Copy the recipe in by hand instead.")
                if r.status != 200:
                    raise RecipeError(f"Couldn't open that page (HTTP {r.status})")
                await self._check_public(str(r.url))
                body = await r.content.read(MAX_PAGE_BYTES)
                page = body.decode(r.charset or "utf-8", errors="replace")
                final = str(r.url)
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise RecipeError(f"Couldn't open that page: {err}") from err
        recipe = parse_recipe_page(page, final)
        existing = [x for x in self.recipes.values() if x.get("source") and x.get("source") == recipe["source"]]
        if existing:
            recipe["saved_id"] = existing[0]["id"]
        return recipe

    # -- shopping list
    def shopping_preview(self, recipe: dict[str, Any], servings: int | None = None,
                         have: list[str] | None = None) -> list[dict[str, Any]]:
        base = recipe.get("servings") or 0
        factor = (servings / base) if servings and base else 1.0
        have_words = [w for w in (_words(h) for h in have or []) if w]
        rows = []
        for line in recipe.get("ingredients", []):
            if line.endswith(":"):  # section heading like "For the sauce:"
                continue
            scaled = scale_line(line, factor)
            item, include = shopping_item(scaled)
            row = {"line": scaled, "item": item, "include": include}
            if have_words and _have_it(item, have_words):
                row["include"] = False
                row["have"] = True
            rows.append(row)
        return rows

    # -- what can I make
    def _match(self, recipe: dict[str, Any], have_words: list[set[str]], basics: bool) -> dict[str, Any] | None:
        needed, got, missing = 0, [], []
        for line in recipe.get("ingredients", []):
            if line.endswith(":"):
                continue
            item, include = shopping_item(line)
            if not include:  # salt, water…
                continue
            if basics and _is_basic(item):
                continue
            needed += 1
            (got if _have_it(item, have_words) else missing).append(_drop_qty(item))
        if not needed or not got:
            return None
        return {"have_count": len(got), "need_count": needed, "have": got, "missing": missing}

    async def async_what_can_i_make(self, have: list[str], category: str | None = None, online: bool = True,
                                    basics: bool = True, gluten_free: bool = False) -> dict[str, Any]:
        """Recipes that use what you have, fewest missing ingredients first."""
        have = [h.strip() for h in have if h and h.strip()]
        have_words = [w for w in (_words(h) for h in have) if w]
        if not have_words:
            raise RecipeError("Tell me at least one ingredient you have")
        cats = _category_filter(category)

        def keep(recipe: dict[str, Any]) -> bool:
            # Saved recipes must be marked gluten-free; online ones (no mark) must have no gluten-y ingredients.
            if gluten_free and not (recipe.get("gluten_free") if "id" in recipe
                                    else not gluten_check(recipe.get("ingredients"))):
                return False
            return not cats or recipe.get("category") in cats

        saved = []
        for r in self.recipes.values():
            if not keep(r):
                continue
            m = self._match(r, have_words, basics)
            if m:
                saved.append({**{k: r.get(k) for k in ("id", "name", "image", "family", "favourite", "author", "gluten_free",
                                                          "category", "source_name", "prep_minutes", "cook_minutes")},
                              **m})
        found: list[dict[str, Any]] = []
        errors: list[str] = []
        if online:
            from urllib.parse import quote

            hits: dict[str, int] = {}
            for h in have[:8]:
                try:
                    data = await self._get_json(f"{MEALDB}/filter.php?i={quote(h.lower().replace(' ', '_'))}")
                except RecipeError as err:
                    errors.append(str(err))
                    continue
                for meal in (data or {}).get("meals") or []:
                    oid = f"mealdb:{meal.get('idMeal')}"
                    hits[oid] = hits.get(oid, 0) + 1
            saved_online = {r.get("online_id") for r in self.recipes.values()}
            top = sorted(hits, key=lambda k: -hits[k])[:16]
            for oid in top:
                if oid in saved_online:
                    continue
                try:
                    recipe = await self.async_online_recipe(oid)
                except RecipeError:
                    continue
                if not keep(recipe):
                    continue
                m = self._match(recipe, have_words, basics)
                if m:
                    found.append({**{k: recipe.get(k) for k in ("online_id", "name", "image", "category",
                                                                   "source_name")}, **m})
        order = lambda r: (len(r["missing"]), -r["have_count"], r["name"].lower())  # noqa: E731
        return {"saved": sorted(saved, key=order), "online": sorted(found, key=order)[:12], "errors": errors}
