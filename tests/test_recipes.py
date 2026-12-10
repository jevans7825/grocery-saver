import json
from unittest.mock import patch

from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.grocery_saver.recipes import (
    gluten_check,
    iso_minutes,
    looks_gluten_free,
    normalise,
    parse_recipe_page,
    parse_servings,
    recipe_from_mealdb,
    scale_line,
    shopping_item,
)

PAGE = """<html><head>
<script type="application/ld+json">{"@context":"https://schema.org","@graph":[
 {"@type":"WebPage","name":"x"},
 {"@type":["Recipe"],"name":"Lasagne &amp; Salad","author":[{"@type":"Person","name":"Nagi"}],
  "image":["https://img/1x1.jpg","https://img/16x9.jpg"],"recipeYield":["6","6 serves"],
  "prepTime":"PT20M","cookTime":"PT1H30M","recipeCuisine":["Italian"],"keywords":"pasta, bake",
  "recipeIngredient":["500g beef mince","2 onions, finely diced","1 x 400g can crushed tomatoes","Salt and pepper"],
  "recipeInstructions":[{"@type":"HowToSection","name":"Sauce","itemListElement":[
     {"@type":"HowToStep","text":"Brown the mince."},{"@type":"HowToStep","text":"Add <b>tomatoes</b>."}]},
     {"@type":"HowToStep","text":"Layer\\nand bake."}],
  "publisher":{"@type":"Organization","name":"RecipeTin Eats"}}]}</script>
</head></html>"""


def test_parse_page():
    r = parse_recipe_page(PAGE, "https://www.recipetineats.com/lasagne/")
    assert r["name"] == "Lasagne & Salad"
    assert r["author"] == "Nagi"
    assert r["servings"] == 6
    assert r["prep_minutes"] == 20 and r["cook_minutes"] == 90
    assert r["image"] == "https://img/16x9.jpg"
    assert r["steps"] == ["Sauce:", "Brown the mince.", "Add tomatoes .", "Layer and bake."] or \
        r["steps"][2].startswith("Add tomatoes")
    assert r["tags"] == ["Italian", "pasta", "bake"]
    assert r["source_name"] == "RecipeTin Eats"
    assert r["category"] == "Dinner"


def test_parse_page_without_recipe():
    import pytest
    from custom_components.grocery_saver.recipes import RecipeError

    with pytest.raises(RecipeError):
        parse_recipe_page("<html>nothing</html>")


def test_helpers():
    assert iso_minutes("PT1H5M") == 65
    assert iso_minutes("nonsense") is None
    assert parse_servings("Serves 4-6") == 4
    assert scale_line("1 1/2 tbsp olive oil", 2) == "3 tbsp olive oil"
    assert scale_line("500g beef mince", 1.5) == "750g beef mince"
    assert scale_line("½ cup sugar", 3) == "1 1/2 cup sugar"
    assert shopping_item("2 cups plain flour") == ("Plain flour", True)
    assert shopping_item("500g beef mince") == ("Beef mince 500g", True)
    assert shopping_item("1 x 400g can diced tomatoes") == ("Diced tomatoes 400g", True)
    assert shopping_item("2 onions, finely diced") == ("2 x Onions", True)
    assert shopping_item("6 eggs") == ("Eggs", True)
    assert shopping_item("Salt and pepper, to taste")[1] is False
    assert shopping_item("3 cloves garlic, crushed") == ("Garlic", True)
    assert shopping_item("250 ml milk") == ("Milk 250ml", True)
    assert shopping_item("5½oz (150g) Pudding rice") == ("Pudding rice 150g", True)
    assert shopping_item("1½ pints (900ml) Whole milk") == ("Whole milk 900ml", True)
    # Real lines from RecipeTin Eats
    assert shopping_item("1 onion (, finely chopped (white, yellow or brown))") == ("Onion", True)
    assert shopping_item("1 kg / 2 lb beef mince ((ground beef) (Note 1))") == ("Beef mince 1kg", True)
    assert shopping_item("350g/ 12 oz fresh lasagna sheets ((or 250g/8oz dried) (Note 5))") == \
        ("Fresh lasagna sheets 350g", True)
    assert shopping_item("1/2 tsp EACH dried thyme and oregano") == ("Dried thyme and oregano", True)
    assert shopping_item("1/2 tsp salt and black pepper")[1] is False
    assert scale_line("1 kg / 2 lb beef mince", 2) == "2kg / 4 lb beef mince"
    n = normalise({"name": " Pav ", "ingredients": "4 egg whites\n\n1 cup sugar", "steps": "1. Whip\n2) Bake",
                   "tags": "Dessert, dessert, Xmas", "servings": "8"})
    assert n["ingredients"] == ["4 egg whites", "1 cup sugar"]
    assert n["steps"] == ["Whip", "Bake"]
    assert n["tags"] == ["Dessert", "Xmas"]
    assert n["servings"] == 8
    assert n["category"] == "Dessert"
    assert normalise({"name": "Mum's pikelets", "category": "breakfast"})["category"] == "Breakfast"
    assert normalise({"name": "Banana bread", "category": "nonsense"})["category"] == "Baking"


def test_mealdb():
    meal = {"idMeal": "52772", "strMeal": "Teriyaki Chicken", "strCategory": "Chicken", "strArea": "Japanese",
            "strInstructions": "Preheat oven.\r\nCook chicken.", "strMealThumb": "https://x/y.jpg", "strTags": "Meat,Casserole",
            "strIngredient1": "soy sauce", "strMeasure1": "3/4 cup", "strIngredient2": "", "strMeasure2": " ",
            "strSource": None}
    r = recipe_from_mealdb(meal)
    assert r["online_id"] == "mealdb:52772"
    assert r["ingredients"] == ["3/4 cup soy sauce"]
    assert r["steps"] == ["Preheat oven.", "Cook chicken."]
    assert r["tags"] == ["Chicken", "Japanese", "Meat", "Casserole"]
    assert r["source_name"] == "TheMealDB"
    assert r["category"] == "Dinner"


async def test_recipes_end_to_end(hass, hass_ws_client):
    sl = MockConfigEntry(domain="shopping_list")
    sl.add_to_hass(hass)
    assert await hass.config_entries.async_setup(sl.entry_id)
    await hass.async_block_till_done()
    await hass.services.async_call("shopping_list", "complete_all", {}, blocking=True)
    await hass.services.async_call("shopping_list", "clear_completed_items", {}, blocking=True)

    entry = MockConfigEntry(domain="grocery_saver", data={
        "todo_entity": "todo.shopping_list", "stores": ["woolworths"], "cache_hours": 12, "update_minutes": 60})
    entry.add_to_hass(hass)

    async def no_prices(self, query):
        return []

    with patch("custom_components.grocery_saver.stores.StoreClient.search", no_prices):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done(wait_background_tasks=True)
        ws = await hass_ws_client(hass)

        await ws.send_json_auto_id({"type": "grocery_saver/recipes/save", "recipe": {
            "name": "Nana's crumble", "author": "Nana", "family": True, "servings": 4,
            "ingredients": "6 apples\n1 cup plain flour\n125g butter\npinch of salt", "steps": "Slice\nBake",
            "tags": "Dessert", "saved": True}})
        msg = await ws.receive_json()
        assert msg["success"], msg
        rid = msg["result"]["id"]

        await ws.send_json_auto_id({"type": "grocery_saver/recipes/list"})
        msg = await ws.receive_json()
        assert [r["name"] for r in msg["result"]["recipes"]] == ["Nana's crumble"]
        assert msg["result"]["recipes"][0]["category"] == "Dessert"

        await ws.send_json_auto_id({"type": "grocery_saver/recipes/get", "recipe_id": rid})
        recipe = (await ws.receive_json())["result"]
        await ws.send_json_auto_id({"type": "grocery_saver/recipes/shopping_preview", "recipe": recipe, "servings": 8})
        rows = (await ws.receive_json())["result"]["items"]
        assert rows[0] == {"line": "12 apples", "item": "12 x Apples", "include": True}
        assert rows[2]["item"] == "Butter 250g"
        assert rows[3]["include"] is False

        await ws.send_json_auto_id({"type": "grocery_saver/recipes/add_to_list",
                                    "items": [r["item"] for r in rows if r["include"]], "recipe_name": recipe["name"]})
        msg = await ws.receive_json()
        assert msg["success"], msg
        assert msg["result"]["added"] == 3

        resp = await hass.services.async_call("todo", "get_items", {"entity_id": "todo.shopping_list"},
                                              blocking=True, return_response=True)
        names = " | ".join(i["summary"] for i in resp["todo.shopping_list"]["items"])
        assert "Apples" in names and "Plain flour" in names and "Butter 250g" in names

        # Service by recipe name
        resp = await hass.services.async_call("grocery_saver", "recipe_to_shopping_list",
                                              {"recipe": "nana's crumble"}, blocking=True, return_response=True)
        assert resp["items"] == ["6 x Apples", "Plain flour", "Butter 125g"]

        await ws.send_json_auto_id({"type": "grocery_saver/recipes/import_url", "url": "http://127.0.0.1/x"})
        msg = await ws.receive_json()
        assert not msg["success"] and "public" in msg["error"]["message"]

        await ws.send_json_auto_id({"type": "grocery_saver/recipes/delete", "recipe_id": rid})
        assert (await ws.receive_json())["success"]
        await ws.send_json_auto_id({"type": "grocery_saver/recipes/list"})
        assert (await ws.receive_json())["result"]["recipes"] == []
        await hass.async_block_till_done(wait_background_tasks=True)


async def test_online_search_ranks_words(hass):
    from custom_components.grocery_saver.recipes import RecipeBook

    book = RecipeBook(hass)
    calls = []

    async def fake(url):
        calls.append(url)
        if "search.php" in url:
            return {"meals": None}
        if url.endswith("i=chicken"):
            return {"meals": [{"idMeal": "1", "strMeal": "Chicken Pie"}, {"idMeal": "2", "strMeal": "Chicken Curry"},
                              {"idMeal": "3", "strMeal": "Roast"}]}
        return {"meals": None}

    with patch.object(book, "_get_json", fake):
        res = await book.async_search_online("chicken curry")
    assert [r["name"] for r in res] == ["Chicken Curry", "Chicken Pie"]


async def test_what_can_i_make(hass):
    from custom_components.grocery_saver.recipes import RecipeBook

    book = RecipeBook(hass)
    book.save({"name": "Chicken curry", "ingredients": ["500g chicken thighs", "2 potatoes", "1 onion", "1 tbsp curry powder",
                                                       "1 tbsp oil", "Salt"]})
    book.save({"name": "Pancakes", "category": "Breakfast", "ingredients": ["1 cup flour", "1 cup milk", "2 eggs", "Banana"]})
    book.save({"name": "Beef stew", "ingredients": ["1kg beef", "2 carrots"]})

    async def fake(url):
        if "filter.php" in url and url.endswith("i=chicken"):
            return {"meals": [{"idMeal": "9"}]}
        if "lookup.php" in url:
            return {"meals": [{"idMeal": "9", "strMeal": "Chicken pie", "strCategory": "Chicken",
                               "strIngredient1": "chicken", "strMeasure1": "500g", "strIngredient2": "puff pastry",
                               "strMeasure2": "1 sheet", "strInstructions": "Bake."}]}
        return {"meals": None}

    with patch.object(book, "_get_json", fake):
        res = await book.async_what_can_i_make(["Chicken", "potatoes", "onions"], None, True)
    assert [r["name"] for r in res["saved"]] == ["Chicken curry"]
    assert res["saved"][0]["missing"] == ["Curry powder"]  # oil is a basic, salt is pantry
    assert res["online"][0]["name"] == "Chicken pie" and res["online"][0]["missing"] == ["Puff pastry"]

    res = await book.async_what_can_i_make(["banana"], "breakfast", False)
    assert [r["name"] for r in res["saved"]] == ["Pancakes"] and res["saved"][0]["missing"] == []
    res = await book.async_what_can_i_make(["banana"], "meal", False)
    assert res["saved"] == []

    # Gluten-free: saved recipes must be marked, online ones must have nothing gluten-y (puff pastry).
    book.save({"name": "GF chicken tray bake", "ingredients": ["500g chicken thighs", "2 potatoes"]})
    with patch.object(book, "_get_json", fake):
        res = await book.async_what_can_i_make(["Chicken", "potatoes"], None, True, gluten_free=True)
    assert [r["name"] for r in res["saved"]] == ["GF chicken tray bake"] and res["online"] == []

    rows = book.shopping_preview(book.get("Chicken curry"), have=["chicken", "onion"])
    assert [r["include"] for r in rows] == [False, True, False, True, True, False]
    assert rows[0]["have"] is True
    await hass.async_block_till_done()


def test_gluten_free():
    assert looks_gluten_free("Gluten-free brownies") and looks_gluten_free("Brownies", ["GF", "Dessert"])
    assert looks_gluten_free("Roast", ["Coeliac friendly"]) and not looks_gluten_free("Spag bol", ["Italian"])
    assert normalise({"name": "Gluten Free Lasagne"})["gluten_free"] is True
    assert normalise({"name": "Gluten Free Lasagne", "gluten_free": False})["gluten_free"] is False
    assert normalise({"name": "Roast chicken", "gluten_free": True})["gluten_free"] is True
    assert normalise({"name": "Roast chicken"})["gluten_free"] is False

    flags = gluten_check([
        "1 cup plain flour", "1 cup gluten-free plain flour", "2 tbsp soy sauce", "2 tbsp tamari",
        "300g spaghetti", "200g rice noodles", "1 cup breadcrumbs", "2 tbsp cornflour", "1 cup rice flour",
        "500g chicken thighs", "1 tbsp oyster sauce", "4 sausages", "1 cup rolled oats", "Sauce:",
        "1 sheet puff pastry", "4 corn tortillas", "4 flour tortillas", "1 cup couscous", "2 tbsp wheaten cornflour",
    ])
    lines = {f["line"]: f["swap"] for f in flags}
    assert set(lines) == {"1 cup plain flour", "2 tbsp soy sauce", "300g spaghetti", "1 cup breadcrumbs",
                          "1 tbsp oyster sauce", "4 sausages", "1 cup rolled oats", "1 sheet puff pastry",
                          "4 flour tortillas", "1 cup couscous", "2 tbsp wheaten cornflour"}
    assert lines["2 tbsp soy sauce"].startswith("tamari") and lines["300g spaghetti"] == "gluten-free pasta"
    assert lines["2 tbsp wheaten cornflour"] == "maize cornflour"


def test_parse_page_gluten_free_diet():
    page = PAGE.replace('"keywords":"pasta, bake",', '"keywords":"pasta, bake","suitableForDiet":"https://schema.org/GlutenFreeDiet",')
    r = parse_recipe_page(page, "https://example.com/x")
    assert r["gluten_free"] is True and r["tags"][0] == "Gluten free"
    assert parse_recipe_page(PAGE, "https://example.com/x")["gluten_free"] is False
