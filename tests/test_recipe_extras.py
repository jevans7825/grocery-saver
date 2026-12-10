import random
from datetime import date, timedelta
from unittest.mock import patch

from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.grocery_saver import recipe_extras as X
from custom_components.grocery_saver.compare import Product
from custom_components.grocery_saver.recipes import RecipeBook


def _book(hass):
    book = RecipeBook(hass)
    a = book.save({"name": "Chicken curry", "servings": 4, "ingredients": ["500g chicken thighs", "2 onions", "Salt"]})
    b = book.save({"name": "Spag bol", "servings": 4, "ingredients": ["500g beef mince", "1 onion"]})
    c = book.save({"name": "Pavlova", "category": "Dessert", "ingredients": ["4 egg whites"]})
    return book, a, b, c


async def test_plan(hass):
    book, a, b, c = _book(hass)
    X.plan_set(book, "2026-12-08", "dinner", a["id"], servings=8)
    X.plan_set(book, "2026-12-09", "Dinner", b["id"])
    X.plan_set(book, "2026-12-09", "Lunch", note="Leftovers")
    week = X.plan_range(book, "2026-12-07")
    assert week[1]["meals"]["Dinner"]["name"] == "Chicken curry"
    assert week[2]["meals"]["Lunch"] == {"note": "Leftovers"}
    rows = X.plan_shopping(book, "2026-12-07")
    assert [r["item"] for r in rows if r["include"]] == ["Chicken thighs 1kg", "4 x Onions", "Beef mince 500g", "Onion"]
    filled = X.plan_fill(book, "2026-12-07", rng=random.Random(1))
    assert filled == 5  # 7 days, 2 already planned; desserts never picked for dinner
    names = {d["meals"]["Dinner"]["name"] for d in X.plan_range(book, "2026-12-07")}
    assert "Pavlova" not in names
    X.plan_set(book, "2026-12-09", "Lunch")  # clear
    assert "Lunch" not in X.plan_range(book, "2026-12-07")[2]["meals"]
    events = X.plan_events(book, date(2026, 12, 8), date(2026, 12, 8))
    assert events[0]["summary"] == "Dinner: Chicken curry" and events[0]["start"].hour == 18
    await hass.async_block_till_done()


async def test_cooked_and_surprise(hass):
    book, a, b, c = _book(hass)
    X.cooked(book, a["id"], rating=5, note="Kids loved it")
    r = book.get(a["id"])
    assert r["cooked_count"] == 1 and r["rating"] == 5 and r["cook_log"][0]["note"] == "Kids loved it"
    X.rate(book, b["id"], 2)
    assert book.get(b["id"])["rating"] == 2
    assert X.surprise(book, {"Dessert"})["name"] == "Pavlova"
    assert X.surprise(book, {"Drinks"}) is None
    await hass.async_block_till_done()


def test_parse_scan():
    r = X.parse_scan_reply('Here you go: {"name": "Nana\'s scones", "author": "Nana", "servings": 12, '
                           '"category": "Baking", "ingredients": ["3 cups SR flour", "300ml cream", "1 cup lemonade"], '
                           '"steps": ["Mix.", "Bake 15 min at 220C."], "notes": ""}')
    assert r["name"] == "Nana's scones" and r["family"] is True and r["category"] == "Baking"
    assert r["ingredients"][1] == "300ml cream" and len(r["steps"]) == 2


async def test_cost_and_recent(hass):
    sl = MockConfigEntry(domain="shopping_list")
    sl.add_to_hass(hass)
    assert await hass.config_entries.async_setup(sl.entry_id)
    entry = MockConfigEntry(domain="grocery_saver", data={
        "todo_entity": "todo.shopping_list", "stores": ["woolworths", "aldi"], "cache_hours": 12, "update_minutes": 60})
    entry.add_to_hass(hass)
    prices = {
        ("woolworths", "Chicken thighs 1kg"): [Product("woolworths", "1", "Chicken Thighs 1kg", 12.0)],
        ("aldi", "Chicken thighs 1kg"): [Product("aldi", "2", "Chicken Thighs 1kg", 10.0)],
        ("woolworths", "Onions"): [Product("woolworths", "3", "Brown Onions Each", 0.5)],
    }

    async def fake(self, query):
        return prices.get((self.store, query), [])

    with patch("custom_components.grocery_saver.stores.StoreClient.search", fake):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done(wait_background_tasks=True)
        from custom_components.grocery_saver.recipe_api import get_book

        book = get_book(hass)
        r = book.save({"name": "Curry", "servings": 4, "ingredients": ["1kg chicken thighs", "2 onions", "Salt"]})
        cost = await X.estimate_cost(book, entry.runtime_data, r, 8)
        assert cost["items"][0] == {"item": "Chicken thighs 2kg", "store": "aldi", "product": "Chicken Thighs 1kg",
                                    "price": 10.0, "image": None} or cost["priced"] >= 1
        assert cost["count"] == 2
        assert book.get(r["id"])["cost"]["total"] == cost["total"]

        entry.runtime_data.bought = {"milk": {"name": "Milk 2L", "count": 3, "last": date.today().isoformat()},
                                     "old": {"name": "Jam", "count": 1, "last": (date.today() - timedelta(days=60)).isoformat()}}
        assert X.recently_bought(entry.runtime_data) == ["Milk"]
        st = hass.states.get("calendar.grocery_saver_meal_plan")
        assert st is not None
        await hass.async_block_till_done(wait_background_tasks=True)


async def test_dish_photo(hass, tmp_path):
    import base64

    import pytest

    from custom_components.grocery_saver.recipes import RecipeError

    hass.config.config_dir = str(tmp_path)
    jpeg = b"\xff\xd8\xff\xe0" + b"\0" * 2000
    res = await X.save_dish_photo(hass, "data:image/jpeg;base64," + base64.b64encode(jpeg).decode())
    assert res["url"].startswith("/grocery_saver_photos/dish-") and res["url"].endswith(".jpg")
    assert (tmp_path / "grocery_saver_photos" / res["url"].rsplit("/", 1)[1]).read_bytes() == jpeg
    with pytest.raises(RecipeError):
        await X.save_dish_photo(hass, base64.b64encode(b"<svg>" + b" " * 2000).decode())


def test_parse_pasted_text():
    text = open(__file__.replace("test_recipe_extras.py", "fixtures/google_ai_ribs.txt"), encoding="utf-8").read()
    r = X.parse_pasted_text(text)
    assert r["name"] == "Sticky BBQ pork ribs with corn on the cob and crispy thin hot chips"
    assert r["servings"] == 4 and r["category"] == "Dinner"
    assert "Pork Ribs & Glaze" not in r["ingredients"]
    assert "1 tsp salt flakes" in r["ingredients"] and "½ tsp black pepper" in r["ingredients"]
    assert r["ingredients"][9] == "1 tbsp apple cider vinegar"  # citations removed
    assert len(r["steps"]) == 6 and r["steps"][0].startswith("Prep and slow-bake")
    assert not any("http" in x or "Would you like" in x for x in r["ingredients"] + r["steps"])
    from custom_components.grocery_saver.recipes import shopping_item
    assert shopping_item(r["ingredients"][13])[0] == "Potatoes 1kg"
    assert shopping_item(r["ingredients"][14])[0] == "Vegetable oil"


def test_parse_pasted_text_plain():
    r = X.parse_pasted_text("Pancakes\n\nIngredients:\n- 1 cup flour\n- 1 egg\n\nMethod:\n1. Mix.\n2. Fry.")
    assert r["name"] == "Pancakes" and r["ingredients"] == ["1 cup flour", "1 egg"] and r["steps"] == ["Mix.", "Fry."]
    import pytest

    from custom_components.grocery_saver.recipes import RecipeError
    with pytest.raises(RecipeError):
        X.parse_pasted_text("just some words")


async def test_takeaway_in_plan(hass):
    import pytest

    from custom_components.grocery_saver.recipes import RecipeError

    book, a, b, c = _book(hass)
    places = X.takeaway_places(book)
    jannah = next(p for p in places if p["name"] == "El Jannah")
    assert jannah["icon"] == "🍗" and jannah["url"].startswith("https://")
    assert len({p["id"] for p in places}) == len(places)
    mine = X.takeaway_save(book, "Pho Corner", "Vietnamese", "phocorner.example.com.au/order")
    assert mine["url"] == "https://phocorner.example.com.au/order" and mine["icon"] == "🍜"
    with pytest.raises(RecipeError):
        X.takeaway_save(book, "pho corner")
    with pytest.raises(RecipeError):
        X.takeaway_save(book, "Bad link", url="javascript:alert(1)")

    X.plan_set(book, "2026-12-11", "Dinner", takeaway_id=jannah["id"])
    X.plan_set(book, "2026-12-12", "Lunch", takeaway_id=mine["id"])
    X.plan_set(book, "2026-12-08", "Dinner", a["id"])
    week = X.plan_range(book, "2026-12-07")
    assert week[4]["meals"]["Dinner"]["takeaway"] and week[4]["meals"]["Dinner"]["name"] == "El Jannah"
    # Takeaway nights aren't filled with recipes and add nothing to the shopping
    assert X.plan_fill(book, "2026-12-07", rng=random.Random(1)) == 5
    assert X.plan_range(book, "2026-12-07")[4]["meals"]["Dinner"]["name"] == "El Jannah"
    assert not [r for r in X.plan_shopping(book, "2026-12-07") if r["date"] == "2026-12-11"]
    events = X.plan_events(book, date(2026, 12, 11), date(2026, 12, 12))
    assert [e["summary"] for e in events][:2] == ["Dinner: Takeaway (El Jannah)", "Lunch: Takeaway (Pho Corner)"]

    # Renaming the place updates the plan; deleting it keeps the planned night
    X.takeaway_save(book, "Pho Corner Bankstown", "Vietnamese", place_id=mine["id"])
    assert X.plan_range(book, "2026-12-07")[5]["meals"]["Lunch"]["name"] == "Pho Corner Bankstown"
    X.takeaway_delete(book, jannah["id"])
    assert all(p["id"] != jannah["id"] for p in X.takeaway_places(book))
    assert X.plan_range(book, "2026-12-07")[4]["meals"]["Dinner"]["name"] == "El Jannah"
    with pytest.raises(RecipeError):
        X.plan_set(book, "2026-12-13", "Dinner", takeaway_id=jannah["id"])
    await hass.async_block_till_done()


async def test_plan_budget(hass):
    import pytest

    from custom_components.grocery_saver.recipes import RecipeError

    book = RecipeBook(hass)
    prices = {}
    for name, cost in [("Steak night", 60.0), ("Roast lamb", 45.0), ("Chicken curry", 18.0), ("Spag bol", 15.0),
                       ("Fried rice", 9.0), ("Tacos", 14.0), ("Soup", 8.0), ("Sausages", 12.0), ("Pasta bake", 11.0)]:
        r = book.save({"name": name, "category": "Dinner", "servings": 4, "ingredients": ["1 thing"]})
        prices[r["id"]] = cost
    dessert = book.save({"name": "Pavlova", "category": "Dessert", "ingredients": ["4 egg whites"]})
    calls = []

    async def cost_fn(recipe, serves):
        calls.append((recipe["name"], serves))
        return {"total": prices[recipe["id"]] * serves / 4, "unpriced": 0}

    places = X.takeaway_places(book)
    X.plan_set(book, "2026-12-18", "Dinner", takeaway_id=places[0]["id"])  # Friday takeaway stays
    res = await X.plan_budget(book, None, "2026-12-14", 100, 4, rng=random.Random(3), cost_fn=cost_fn)
    assert res["skipped"] == 1 and len(res["picked"]) == 6
    assert res["total"] <= 100 and not res["over"]
    assert all(n != "Pavlova" for n, _ in calls) and all(s == 4 for _, s in calls)
    week = X.plan_range(book, "2026-12-14")
    assert week[4]["meals"]["Dinner"]["takeaway"]
    assert {d["meals"]["Dinner"]["servings"] for d in week if not d["meals"]["Dinner"].get("takeaway")} == {4}
    assert len({d["meals"]["Dinner"]["name"] for d in week}) == 7  # no repeats
    assert book.budget["budget"] == 100 and book.budget["people"] == 4

    # Two people: costs halve, kept meals count, and a too-small budget picks the cheapest and says it's over.
    res2 = await X.plan_budget(book, None, "2026-12-14", 20, 2, rng=random.Random(1), cost_fn=cost_fn)
    assert res2["open"] == 6 and not res2["kept"]  # earlier budget picks are picked again, not kept
    res3 = await X.plan_budget(book, None, "2026-12-14", 20, 2, keep=False, rng=random.Random(1), cost_fn=cost_fn)
    assert res3["over"] and len(res3["picked"]) == 6
    assert "Steak night" not in {p["name"] for p in res3["picked"]}  # cheapest few each night
    assert X.plan_range(book, "2026-12-14")[0]["meals"]["Dinner"]["servings"] == 2

    with pytest.raises(RecipeError):
        await X.plan_budget(book, None, "2026-12-14", 0, 4, cost_fn=cost_fn)
    empty = RecipeBook(hass)
    with pytest.raises(RecipeError):
        await X.plan_budget(empty, None, "2026-12-14", 100, 4, cost_fn=cost_fn)
    assert dessert["id"] not in {p["recipe_id"] for p in res["picked"]}
    await hass.async_block_till_done()


async def test_plan_budget_service(hass):
    sl = MockConfigEntry(domain="shopping_list")
    sl.add_to_hass(hass)
    assert await hass.config_entries.async_setup(sl.entry_id)
    entry = MockConfigEntry(domain="grocery_saver", data={
        "todo_entity": "todo.shopping_list", "stores": ["woolworths", "aldi"], "cache_hours": 12, "update_minutes": 60})
    entry.add_to_hass(hass)
    prices = {
        ("woolworths", "Chicken thighs 1kg"): [Product("woolworths", "1", "Chicken Thighs 1kg", 12.0)],
        ("aldi", "Beef mince 500g"): [Product("aldi", "2", "Beef Mince 500g", 7.0)],
        ("woolworths", "Onions"): [Product("woolworths", "3", "Brown Onions Each", 0.5)],
    }

    async def fake(self, query):
        return prices.get((self.store, query), [])

    with patch("custom_components.grocery_saver.stores.StoreClient.search", fake):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done(wait_background_tasks=True)
        from custom_components.grocery_saver.recipe_api import get_book

        book = get_book(hass)
        book.save({"name": "Curry", "category": "Dinner", "servings": 4, "ingredients": ["1kg chicken thighs", "2 onions"]})
        book.save({"name": "Bolognese", "category": "Dinner", "servings": 4, "ingredients": ["500g beef mince", "1 onion"]})
        res = await hass.services.async_call("grocery_saver", "meal_plan_budget", {"budget": 200, "people": 4,
                                             "start": "2026-12-14", "days": 7}, blocking=True, return_response=True)
        assert len(res["picked"]) == 7 and 0 < res["total"] <= 200
        assert {p["name"] for p in res["picked"]} == {"Curry", "Bolognese"}
        week = X.plan_range(book, "2026-12-14")
        assert week[0]["meals"]["Dinner"]["cost"] is not None
        await hass.async_block_till_done(wait_background_tasks=True)


async def test_plan_budget_days(hass):
    import pytest

    from custom_components.grocery_saver.recipes import RecipeError

    book = RecipeBook(hass)
    for name in ["A", "B", "C", "D", "E"]:
        book.save({"name": name, "category": "Dinner", "servings": 4, "ingredients": ["1 thing"]})

    async def cost_fn(recipe, serves):
        return {"total": 10.0, "unpriced": 0}

    res = await X.plan_budget(book, None, "2026-12-16", 50, 3, days=4, rng=random.Random(2), cost_fn=cost_fn)
    assert len(res["picked"]) == 4 and res["days"] == 4 and book.budget["days"] == 4
    assert [p["date"] for p in res["picked"]] == ["2026-12-16", "2026-12-17", "2026-12-18", "2026-12-19"]
    assert "Dinner" not in X.plan_range(book, "2026-12-15", 1)[0]["meals"]
    with pytest.raises(RecipeError):
        await X.plan_budget(book, None, "2026-12-16", 50, 3, days=15, cost_fn=cost_fn)
    await hass.async_block_till_done()


async def test_plan_budget_try_again_and_options(hass):
    book = RecipeBook(hass)
    costs = {}
    for i, name in enumerate(["A", "B", "C", "D", "E", "F", "G", "H"]):
        r = book.save({"name": name, "category": "Dinner", "servings": 4, "ingredients": ["1 thing"]})
        costs[r["id"]] = 10.0 + i

    async def cost_fn(recipe, serves):
        return {"total": costs[recipe["id"]], "unpriced": 0}

    first = await X.plan_budget(book, None, "2026-12-14", 200, 4, days=3, rng=random.Random(1), cost_fn=cost_fn)
    assert len(first["options"]) == 8 and first["options"][0]["cost"] == 10.0 and first["recipe_count"] == 8
    # Budget picks are replaced on a re-run even with keep=True, and the last picks are avoided.
    again = await X.plan_budget(book, None, "2026-12-14", 200, 4, days=3, rng=random.Random(1), cost_fn=cost_fn,
                                avoid=[p["recipe_id"] for p in first["picked"]])
    assert not again["kept"] and len(again["picked"]) == 3
    assert not {p["recipe_id"] for p in again["picked"]} & {p["recipe_id"] for p in first["picked"]}
    # A meal picked by hand is kept.
    X.plan_set(book, "2026-12-14", "Dinner", recipe_id=first["options"][-1]["recipe_id"], servings=4)
    third = await X.plan_budget(book, None, "2026-12-14", 200, 4, days=3, rng=random.Random(1), cost_fn=cost_fn)
    assert [k["name"] for k in third["kept"]] == ["H"] and len(third["picked"]) == 2
    # Over budget: still varies between the cheapest few.
    seen = set()
    for seed in range(8):
        res = await X.plan_budget(book, None, "2026-12-21", 5, 4, days=1, rng=random.Random(seed), cost_fn=cost_fn)
        assert res["over"]
        seen.add(res["picked"][0]["name"])
    assert seen <= {"A", "B", "C"} and len(seen) > 1
    await hass.async_block_till_done()


async def test_gluten_free_planning(hass):
    import pytest

    from custom_components.grocery_saver.recipes import RecipeError

    book = RecipeBook(hass)
    prices = {}
    gf_ids = set()
    for name, cost, gf in [("Roast chicken", 20.0, True), ("Beef stir fry", 14.0, True), ("Lamb koftas", 16.0, True),
                           ("Spag bol", 10.0, False), ("Pasta bake", 9.0, False), ("Fish tacos", 12.0, True)]:
        r = book.save({"name": name, "category": "Dinner", "servings": 4, "ingredients": ["1 thing"],
                       "gluten_free": gf})
        prices[r["id"]] = cost
        if gf:
            gf_ids.add(r["id"])

    async def cost_fn(recipe, serves):
        return {"total": prices[recipe["id"]], "unpriced": 0}

    res = await X.plan_budget(book, None, "2026-12-14", 200, 4, days=4, rng=random.Random(2), cost_fn=cost_fn,
                              gluten_free=True)
    assert {p["recipe_id"] for p in res["picked"]} == gf_ids
    assert {o["recipe_id"] for o in res["options"]} == gf_ids
    assert res["gluten_free"] and book.budget["gluten_free"] and res["recipe_count"] == 4

    filled_book = RecipeBook(hass)
    filled_book.recipes = book.recipes
    filled = X.plan_fill(filled_book, "2026-12-21", gluten_free=True, rng=random.Random(1))
    assert filled == 7
    week = X.plan_range(filled_book, "2026-12-21")
    assert {d["meals"]["Dinner"]["recipe_id"] for d in week} <= gf_ids
    for _ in range(10):
        assert X.surprise(book, {"Dinner"}, gluten_free=True)["id"] in gf_ids

    none = RecipeBook(hass)
    none.save({"name": "Spag bol", "category": "Dinner", "ingredients": ["500g spaghetti"]})
    with pytest.raises(RecipeError, match="gluten-free"):
        await X.plan_budget(none, None, "2026-12-14", 100, 4, cost_fn=cost_fn, gluten_free=True)
    await hass.async_block_till_done()


async def test_gluten_free_starters(hass):
    from custom_components.grocery_saver.recipes import RecipeError

    book = RecipeBook(hass)
    old = book.save({"name": "Qeema", "source": "https://x/qeema/", "ingredients": ["500g beef mince"]})

    async def fake_import(url):
        if url.endswith("bad/"):
            raise RecipeError("HTTP 404")
        rec = {"name": url.rstrip("/").rsplit("/", 1)[-1].title(), "source": url, "tags": ["Indian"],
               "ingredients": ["3 tbsp soy sauce"]}
        if url == "https://x/qeema/":
            rec["saved_id"] = old["id"]
        return rec

    with patch.object(book, "async_import_url", fake_import):
        res = await X.add_gluten_free_starters(book, ["https://x/qeema/", "https://x/honey-chicken/", "https://x/bad/"])
    assert [a["name"] for a in res["added"]] == ["Honey-Chicken"]
    assert res["already"] == ["Qeema"] and res["failed"] == ["https://x/bad/"]
    new = book.get(res["added"][0]["id"])
    assert new["gluten_free"] and new["tags"] == ["Gluten free", "Indian"]
    assert book.get(old["id"])["gluten_free"]
    assert len(X.GLUTEN_FREE_STARTERS) == len(set(X.GLUTEN_FREE_STARTERS)) == 14
    await hass.async_block_till_done()
