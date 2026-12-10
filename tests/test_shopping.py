from unittest.mock import patch

from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.grocery_saver.shopping import build_view, categorise, plan_add, record_bought, split_items, suggestions

from .test_integration import fake_search


def test_categorise():
    assert categorise("Moccona Instant Coffee Classic Medium Roast 200g") == "drinks"
    assert categorise("2 x Full Cream Milk 3L") == "dairy"
    assert categorise("peanut butter") == "breakfast"
    assert categorise("ice cream") == "frozen"
    assert categorise("frozen peas") == "frozen"
    assert categorise("chocolate milk") == "dairy"
    assert categorise("milk chocolate") == "snacks"
    assert categorise("bananas") == "produce"
    assert categorise("toilet rolls") == "household"
    assert categorise("unicorn food") == "other"


def test_view_at_one_store():
    items = [{"uid": "1", "summary": "Milk 2L"}, {"uid": "2", "summary": "2 x Bread"}, {"uid": "3", "summary": "Saffron"}]
    basket = [
        {"item": "Milk 2L", "cheapest": "aldi", "best_price": 2.0,
         "prices": {"aldi": {"price": 2.0, "line": 2.0}, "woolworths": {"price": 3.1, "line": 3.1}}},
        {"item": "Bread", "cheapest": "aldi", "best_price": 4.0,
         "prices": {"aldi": {"price": 2.0, "line": 4.0}, "woolworths": {"price": 2.1, "line": 4.2}}},
        {"item": "Saffron", "cheapest": "aldi", "best_price": 9.0, "prices": {"aldi": {"price": 9.0, "line": 9.0}}},
    ]
    names = {"aldi": "Aldi", "woolworths": "Woolworths"}
    paid = {"bread": {"price": 2.5, "store": "Aldi", "date": "2026-12-07"}}
    rows = {r["name"]: r for r in build_view(items, {}, basket, "store", names, at_store="woolworths", paid=paid)}
    assert rows["Milk 2L"]["store"] == "Woolworths" and rows["Milk 2L"]["price"] == 3.1
    assert rows["Milk 2L"]["cheaper"] == {"store": "Aldi", "by": 1.1}
    assert rows["Bread"]["price"] == 4.2 and rows["Bread"]["cheaper"] is None  # only 10c a loaf
    assert rows["Bread"]["paid"]["price"] == 2.5
    assert rows["Saffron"]["not_here"] and rows["Saffron"]["price"] is None
    assert rows["Saffron"]["group"] == "Not found at Woolworths"


def test_split_and_merge():
    assert split_items("milk, 2 bread; 500g mince\neggs") == ["Milk", "2 x Bread", "500g mince", "Eggs"]
    existing = [{"uid": "a", "summary": "2 x Milk 2L"}]
    assert plan_add(existing, "milk 2l") == {"action": "update", "uid": "a", "old": "2 x Milk 2L", "summary": "3 x Milk 2L"}
    assert plan_add(existing, "3 x Eggs") == {"action": "add", "summary": "3 x Eggs"}


def test_view_and_suggestions():
    items = [{"uid": "1", "summary": "Bread"}, {"uid": "2", "summary": "2 x Milk 2L"}, {"uid": "3", "summary": "Apples"}]
    rows = build_view(items, {"bread": {"note": "for Toasties"}}, [
        {"item": "Milk 2L", "cheapest": "aldi", "best_price": 6.78, "prices": {"aldi": {"special": True}}}],
        "aisle", {"aldi": "Aldi"})
    assert [r["name"] for r in rows] == ["Apples", "Milk 2L", "Bread"]
    assert [r["header"] for r in rows] == [True, True, True]
    assert rows[1]["store"] == "Aldi" and rows[1]["price"] == 6.78 and rows[1]["special"]
    assert rows[2]["note"] == "for Toasties"
    rows = build_view(items, {}, [{"item": "Milk 2L", "cheapest": "aldi", "best_price": 6.78}], "store", {"aldi": "Aldi"})
    assert [r["group"] for r in rows] == ["Aldi", "Not priced yet", "Not priced yet"]
    bought = {}
    for n in ["Milk", "2 x milk", "Bread"]:
        record_bought(bought, n, "2026-12-07")
    assert [s["name"] for s in suggestions(bought, set())] == ["Milk", "Bread"]
    assert [s["name"] for s in suggestions(bought, {"milk"})] == ["Bread"]


async def _setup(hass):
    sl = MockConfigEntry(domain="shopping_list")
    sl.add_to_hass(hass)
    assert await hass.config_entries.async_setup(sl.entry_id)
    await hass.async_block_till_done()
    await hass.services.async_call("shopping_list", "complete_all", {}, blocking=True)
    await hass.services.async_call("shopping_list", "clear_completed_items", {}, blocking=True)
    entry = MockConfigEntry(domain="grocery_saver", data={
        "todo_entity": "todo.shopping_list", "stores": ["woolworths", "coles", "aldi"],
        "cache_hours": 12, "update_minutes": 60})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    return entry


async def _items(hass):
    r = await hass.services.async_call("todo", "get_items", {"entity_id": "todo.shopping_list"}, blocking=True, return_response=True)
    return [(i["summary"], i["status"]) for i in r["todo.shopping_list"]["items"]]


async def test_shopping_list_services(hass):
    with patch("custom_components.grocery_saver.stores.StoreClient.search", fake_search):
        entry = await _setup(hass)
        gs = "grocery_saver"
        res = await hass.services.async_call(gs, "add_items", {"items": ["Milk 2L", "2 x Tim Tams"], "source": "Lunches"},
                                             blocking=True, return_response=True)
        assert res == {"added": ["Milk 2L", "2 x Tim Tams"], "merged": [], "list": "Main list"}
        res = await hass.services.async_call(gs, "add_items", {"items": "milk 2l, bananas", "source": "Smoothie"},
                                             blocking=True, return_response=True)
        assert res == {"added": ["Bananas"], "merged": ["2 x Milk 2L"], "list": "Main list"}
        await hass.async_block_till_done(wait_background_tasks=True)

        st = hass.states.get("sensor.grocery_saver_shopping_list")
        assert st.state == "3"
        rows = st.attributes["rows"]
        assert [(r["name"], r["aisle"]) for r in rows] == [("Bananas", "produce"), ("Milk 2L", "dairy"), ("Tim Tams", "snacks")]
        milk = rows[1]
        assert milk["qty"] == 2 and milk["note"] == "for Lunches, Smoothie"
        assert milk["store"] == "Aldi" and milk["price"] == 6.78

        await hass.services.async_call(gs, "set_quantity", {"item": milk["uid"], "change": 1}, blocking=True)
        await hass.services.async_call(gs, "set_quantity", {"item": "Bananas", "qty": 0}, blocking=True)
        await hass.services.async_call(gs, "set_aisle", {"item": "Tim Tams", "aisle": "Pantry"}, blocking=True)
        await hass.async_block_till_done(wait_background_tasks=True)
        assert sorted(await _items(hass)) == [("2 x Tim Tams", "needs_action"), ("3 x Milk 2L", "needs_action")]
        rows = hass.states.get("sensor.grocery_saver_shopping_list").attributes["rows"]
        assert [(r["name"], r["aisle"]) for r in rows] == [("Milk 2L", "dairy"), ("Tim Tams", "pantry")]

        # Edit panel
        await hass.services.async_call(gs, "edit_item", {"item": "Tim Tams"}, blocking=True)
        assert hass.states.get("sensor.grocery_saver_editing_item").state == "2 x Tim Tams"
        await hass.services.async_call(gs, "edit_item", {}, blocking=True)
        assert hass.states.get("sensor.grocery_saver_editing_item").state == "none"

        # Tick, undo, tick again, buy again
        await hass.services.async_call(gs, "tick_item", {"item": "Tim Tams"}, blocking=True)
        await hass.async_block_till_done(wait_background_tasks=True)
        st = hass.states.get("sensor.grocery_saver_shopping_list")
        assert st.state == "1" and st.attributes["last_ticked"] == "2 x Tim Tams" and st.attributes["ticked"] == 1
        assert hass.states.get("sensor.grocery_saver_buy_again").attributes["suggestions"][0]["name"] == "Tim Tams"
        await hass.services.async_call(gs, "undo_tick", {}, blocking=True)
        await hass.async_block_till_done(wait_background_tasks=True)
        assert hass.states.get("sensor.grocery_saver_shopping_list").state == "2"
        assert hass.states.get("sensor.grocery_saver_buy_again").state == "0"
        await hass.services.async_call(gs, "tick_item", {"item": "Tim Tams"}, blocking=True)
        await hass.services.async_call(gs, "clear_ticked", {}, blocking=True)
        await hass.async_block_till_done(wait_background_tasks=True)
        assert await _items(hass) == [("3 x Milk 2L", "needs_action")]
        res = await hass.services.async_call(gs, "add_suggestion", {"index": 1}, blocking=True, return_response=True)
        assert res == {"added": "Tim Tams"}

        # Quick add box and list order
        await hass.services.async_call("text", "set_value", {"entity_id": "text.grocery_saver_add_to_list",
                                                             "value": "eggs, 2 bread"}, blocking=True)
        await hass.services.async_call("select", "select_option", {"entity_id": "select.grocery_saver_shopping_list_order",
                                                                    "option": "By cheapest store"}, blocking=True)
        await hass.async_block_till_done(wait_background_tasks=True)
        assert hass.states.get("text.grocery_saver_add_to_list").state == ""
        st = hass.states.get("sensor.grocery_saver_shopping_list")
        assert st.attributes["order"] == "store"
        assert {r["summary"] for r in st.attributes["rows"]} == {"3 x Milk 2L", "Tim Tams", "Eggs", "2 x Bread"}
        assert st.attributes["rows"][0]["group"] == "Aldi"

        # Shop mode: only what's cheapest at the store you're in, by aisle
        await hass.services.async_call("select", "select_option", {"entity_id": "select.grocery_saver_shopping_at",
                                                                    "option": "Woolworths"}, blocking=True)
        await hass.async_block_till_done(wait_background_tasks=True)
        sm = hass.states.get("sensor.grocery_saver_shop_mode")
        assert sm.attributes["shop_at"] == "Woolworths"
        assert all(r["store"] in ("Woolworths", None) for r in sm.attributes["rows"])
        assert [e["name"] for e in sm.attributes["elsewhere"]] == ["Milk 2L"]
        assert sm.attributes["rows"][0]["header"] is True
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_watch_add_many_and_rows(hass):
    with patch("custom_components.grocery_saver.stores.StoreClient.search", fake_search):
        entry = await _setup(hass)
        await hass.services.async_call("grocery_saver", "watch_add", {"items": "Milk 2L, Tim Tams, Unicorn steaks"}, blocking=True)
        await hass.async_block_till_done(wait_background_tasks=True)
        rows = hass.states.get("sensor.grocery_saver_watch_list_deals").attributes["rows"]
        by = {r["item"]: r for r in rows}
        assert by["Milk 2L"]["status"] == "priced" and by["Milk 2L"]["store"] == "Aldi" and by["Milk 2L"]["price"] == 3.39
        assert by["Tim Tams"]["status"] == "priced" and set(by["Tim Tams"]["prices"]) == {"woolworths", "coles"}
        assert by["Unicorn steaks"]["status"] == "not_found"
        assert rows[-1]["item"] == "Unicorn steaks"
        # Sorting
        await hass.services.async_call("select", "select_option", {"entity_id": "select.grocery_saver_watch_list_sort",
                                                                   "option": "Cheapest first"}, blocking=True)
        rows = hass.states.get("sensor.grocery_saver_watch_list_deals").attributes["rows"]
        prices = [r["price"] for r in rows if r["price"] is not None]
        assert prices == sorted(prices) and rows[-1]["item"] == "Unicorn steaks"
        await hass.services.async_call("select", "select_option", {"entity_id": "select.grocery_saver_watch_list_sort",
                                                                   "option": "A to Z"}, blocking=True)
        rows = hass.states.get("sensor.grocery_saver_watch_list_deals").attributes["rows"]
        assert [r["item"] for r in rows] == ["Milk 2L", "Tim Tams", "Unicorn steaks"]
        await hass.services.async_call("select", "select_option", {"entity_id": "select.grocery_saver_watch_list_sort",
                                                                   "option": "Deals first"}, blocking=True)
        await hass.services.async_call("grocery_saver", "watch_remove", {"item": "tim tams"}, blocking=True)
        await hass.async_block_till_done()
        assert [r["item"] for r in hass.states.get("sensor.grocery_saver_watch_list_deals").attributes["rows"]] == ["Milk 2L", "Unicorn steaks"]
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_several_lists(hass):
    from homeassistant.core import Context

    with patch("custom_components.grocery_saver.stores.StoreClient.search", fake_search):
        await _setup(hass)
        gs = "grocery_saver"
        await hass.services.async_call(gs, "add_items", {"items": "milk 2L"}, blocking=True, return_response=True)
        # A named list, shown straight away
        res = await hass.services.async_call(gs, "create_list", {"name": "Movie night"}, blocking=True, return_response=True)
        assert res == {"list": "Movie night"}
        await hass.async_block_till_done()
        assert hass.states.get("todo.movie_night") is not None
        assert hass.states.get("select.grocery_saver_showing_list").state == "Movie night"
        res = await hass.services.async_call(gs, "add_items", {"items": "popcorn, 2 chips"}, blocking=True,
                                             return_response=True)
        assert res["list"] == "Movie night" and res["added"] == ["Popcorn", "2 x Chips"]
        await hass.async_block_till_done(wait_background_tasks=True)
        st = hass.states.get("sensor.grocery_saver_shopping_list")
        assert st.attributes["list"] == "Movie night"
        assert sorted(r["name"] for r in st.attributes["rows"]) == ["Chips", "Popcorn"]
        assert [x["name"] for x in st.attributes["lists"]] == ["Main list", "Movie night"]
        # Tick works on the shown list, and the main list is untouched
        await hass.services.async_call(gs, "tick_item", {"item": "Popcorn"}, blocking=True)
        r = await hass.services.async_call("todo", "get_items", {"entity_id": "todo.movie_night"}, blocking=True,
                                           return_response=True)
        assert {i["summary"]: i["status"] for i in r["todo.movie_night"]["items"]} == {
            "Popcorn": "completed", "2 x Chips": "needs_action"}
        assert await _items(hass) == [("Milk 2L", "needs_action")]
        # Add to another list without switching
        await hass.services.async_call(gs, "add_items", {"items": "bread", "list": "main"}, blocking=True,
                                       return_response=True)
        assert ("Bread", "needs_action") in await _items(hass)
        assert hass.states.get("select.grocery_saver_showing_list").state == "Movie night"
        # "mine" makes a personal list for whoever asks
        user = await hass.auth.async_create_user("Alex Example")
        res = await hass.services.async_call(gs, "show_list", {"list": "mine"}, blocking=True, return_response=True,
                                             context=Context(user_id=user.id))
        assert res == {"list": "Alex's list"}
        await hass.async_block_till_done()
        assert hass.states.get("todo.alex_s_list") is not None
        st = hass.states.get("sensor.grocery_saver_shop_mode")
        assert st.attributes["list_owner"] == user.id
        # Lists can be deleted, and a deleted personal list isn't made again on restart
        await hass.services.async_call(gs, "delete_list", {"list": "Alex's list"}, blocking=True, return_response=True)
        await hass.async_block_till_done()
        assert hass.states.get("todo.alex_s_list") is None
        coord = hass.config_entries.async_entries("grocery_saver")[0].runtime_data
        assert coord.book.skip_owners == [user.id]
        assert hass.states.get("select.grocery_saver_showing_list").state == "Main list"
        assert hass.states.get("todo.movie_night").attributes["friendly_name"] == "Movie night"
        await hass.services.async_call(gs, "show_list", {"list": "Movie night"}, blocking=True, return_response=True)
        await hass.services.async_call(gs, "delete_list", {"list": "movie night"}, blocking=True, return_response=True)
        await hass.async_block_till_done()
        assert hass.states.get("todo.movie_night") is None
        assert hass.states.get("select.grocery_saver_showing_list").state == "Main list"
        # Typing a name in the new-list box makes a list too
        await hass.services.async_call("text", "set_value", {"entity_id": "text.grocery_saver_new_shopping_list",
                                                             "value": "BBQ"}, blocking=True)
        await hass.async_block_till_done()
        assert hass.states.get("todo.bbq") is not None
        assert hass.states.get("select.grocery_saver_showing_list").state == "BBQ"
