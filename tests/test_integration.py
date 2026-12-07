from unittest.mock import patch

from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.grocery_saver.compare import Product
from custom_components.grocery_saver.stores import StoreError

PRICES = {
    ("woolworths", "tim tam"): [Product("woolworths", "4", "Arnott's Tim Tams Original 200g", 3.0, brand="Arnott's"),
                                Product("woolworths", "9", "Woolworths Tim Tam Style Biscuits 200g", 2.0, brand="Woolworths")],
    ("coles", "tim tam"): [Product("coles", "5", "Arnott's Tim Tam Original 200g", 6.0, brand="Arnott's")],
    ("aldi", "tim tam"): [],
    ("woolworths", "Milk 2L"): [Product("woolworths", "1", "Woolworths Full Cream Milk 2L", 3.4)],
    ("coles", "Milk 2L"): [Product("coles", "2", "Coles Full Cream Milk 2L", 3.4)],
    ("aldi", "Milk 2L"): [Product("aldi", "3", "Farmdale Full Cream Milk 2L", 3.39)],
    ("woolworths", "Tim Tams"): [Product("woolworths", "4", "Arnott's Tim Tams Original 200g", 3.0, was_price=6.0, on_special=True)],
    ("coles", "Tim Tams"): [Product("coles", "5", "Arnott's Tim Tams Original 200g", 6.0)],
    ("aldi", "Tim Tams"): [],
}


async def fake_search(self, query):
    if self.store == "aldi" and query == "boom":
        raise StoreError("aldi: blocked")
    return PRICES.get((self.store, query), [])


async def test_setup_and_sensors(hass):
    sl = MockConfigEntry(domain="shopping_list")
    sl.add_to_hass(hass)
    assert await hass.config_entries.async_setup(sl.entry_id)
    await hass.async_block_till_done()
    await hass.services.async_call("shopping_list", "complete_all", {}, blocking=True)
    await hass.services.async_call("shopping_list", "clear_completed_items", {}, blocking=True)
    for item in ["Milk 2L", "2 x Tim Tams", "Unicorn steaks"]:
        await hass.services.async_call("todo", "add_item", {"entity_id": "todo.shopping_list", "item": item}, blocking=True)

    entry = MockConfigEntry(domain="grocery_saver", data={
        "todo_entity": "todo.shopping_list", "stores": ["woolworths", "coles", "aldi"],
        "cache_hours": 12, "update_minutes": 60})
    entry.add_to_hass(hass)
    with patch("custom_components.grocery_saver.stores.StoreClient.search", fake_search):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done(wait_background_tasks=True)

        split = hass.states.get("sensor.grocery_saver_cheapest_split_total")
        assert split is not None, [s.entity_id for s in hass.states.async_all("sensor")]
        assert float(split.state) == 9.39
        assert split.attributes["items_priced"] == 2
        assert split.attributes["unpriced"] == ["Unicorn steaks"]
        assert float(hass.states.get("sensor.grocery_saver_woolworths_total").state) == 9.4
        assert float(hass.states.get("sensor.grocery_saver_coles_total").state) == 15.4
        assert float(hass.states.get("sensor.grocery_saver_aldi_total").state) == 3.39
        assert hass.states.get("sensor.grocery_saver_best_single_store").state == "Woolworths"
        assert float(hass.states.get("sensor.grocery_saver_savings_from_splitting").state) == 0.01
        rows = hass.states.get("sensor.grocery_saver_items_to_buy").attributes["rows"]
        assert rows[1]["qty"] == 2 and rows[1]["cheapest"] == "woolworths"

        # Adding an item triggers a re-price
        await hass.services.async_call("todo", "add_item", {"entity_id": "todo.shopping_list", "item": "boom"}, blocking=True)
        await hass.services.async_call("grocery_saver", "refresh", {}, blocking=True)
        await hass.async_block_till_done()
        assert hass.states.get("sensor.grocery_saver_items_to_buy").state == "4"
        assert hass.states.get("sensor.grocery_saver_aldi_total").attributes["working"] is False

    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_config_flow(hass):
    sl = MockConfigEntry(domain="shopping_list")
    sl.add_to_hass(hass)
    assert await hass.config_entries.async_setup(sl.entry_id)
    await hass.async_block_till_done()
    with patch("custom_components.grocery_saver.stores.StoreClient.search", fake_search):
        result = await hass.config_entries.flow.async_init("grocery_saver", context={"source": "user"})
        assert result["type"] == "form"
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {
            "todo_entity": "todo.shopping_list", "stores": [], "cache_hours": 12, "update_minutes": 60})
        assert result["errors"] == {"stores": "no_stores"}
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {
            "todo_entity": "todo.shopping_list", "stores": ["coles"], "cache_hours": 12, "update_minutes": 60})
        assert result["type"] == "create_entry"
        await hass.async_block_till_done()


async def test_search_and_add(hass):
    sl = MockConfigEntry(domain="shopping_list"); sl.add_to_hass(hass)
    assert await hass.config_entries.async_setup(sl.entry_id)
    await hass.services.async_call("shopping_list", "complete_all", {}, blocking=True)
    await hass.services.async_call("shopping_list", "clear_completed_items", {}, blocking=True)
    entry = MockConfigEntry(domain="grocery_saver", data={"todo_entity": "todo.shopping_list",
        "stores": ["woolworths", "coles", "aldi"], "cache_hours": 12, "update_minutes": 60})
    entry.add_to_hass(hass)
    with patch("custom_components.grocery_saver.stores.StoreClient.search", fake_search):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done(wait_background_tasks=True)
        await hass.services.async_call("text", "set_value", {"entity_id": "text.grocery_saver_product_search", "value": "tim tam"}, blocking=True)
        await hass.async_block_till_done()
        st = hass.states.get("sensor.grocery_saver_search_results")
        assert st.state == "3", st
        res = st.attributes["results"]
        assert [r["price"] for r in res] == [2.0, 3.0, 6.0]
        assert res[0]["list_name"] == "Tim Tam Style Biscuits 200g"
        assert res[1]["list_name"] == "Arnott's Tim Tams Original 200g"
        out = await hass.services.async_call("grocery_saver", "add_search_result", {"index": 2, "qty": 2}, blocking=True, return_response=True)
        assert out == {"added": "2 x Arnott's Tim Tams Original 200g"}
        await hass.async_block_till_done(wait_background_tasks=True)
        items = await hass.services.async_call("todo", "get_items", {"entity_id": "todo.shopping_list"}, blocking=True, return_response=True)
        it = items["todo.shopping_list"]["items"][0]
        assert it["summary"] == "2 x Arnott's Tim Tams Original 200g"
        await hass.services.async_call("grocery_saver", "refresh", {}, blocking=True)
        coord = entry.runtime_data
        assert coord._pins == {"2 x arnott's tim tams original 200g": {"woolworths": "4"}}
        assert hass.states.get("text.grocery_saver_product_search").state == "tim tam"
    await hass.config_entries.async_unload(entry.entry_id)


async def test_watch_list(hass):
    sl = MockConfigEntry(domain="shopping_list"); sl.add_to_hass(hass)
    assert await hass.config_entries.async_setup(sl.entry_id)
    await hass.services.async_call("shopping_list", "complete_all", {}, blocking=True)
    await hass.services.async_call("shopping_list", "clear_completed_items", {}, blocking=True)
    await hass.services.async_call("todo", "add_item", {"entity_id": "todo.shopping_list", "item": "2 x Tim Tams"}, blocking=True)
    entry = MockConfigEntry(domain="grocery_saver", data={"todo_entity": "todo.shopping_list",
        "stores": ["woolworths", "coles", "aldi"], "cache_hours": 12, "update_minutes": 60})
    entry.add_to_hass(hass)
    with patch("custom_components.grocery_saver.stores.StoreClient.search", fake_search):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done(wait_background_tasks=True)
        assert hass.states.get("todo.grocery_saver_watch_list").state == "0"
        await hass.services.async_call("todo", "add_item", {"entity_id": "todo.grocery_saver_watch_list", "item": "Milk 2L"}, blocking=True)
        out = await hass.services.async_call("grocery_saver", "watch_from_list", {}, blocking=True, return_response=True)
        assert out == {"added": 1}
        await hass.async_block_till_done(wait_background_tasks=True)
        await hass.services.async_call("grocery_saver", "refresh_watch", {}, blocking=True)
        await hass.async_block_till_done()
        assert hass.states.get("todo.grocery_saver_watch_list").state == "2"
        items = await hass.services.async_call("todo", "get_items", {"entity_id": "todo.grocery_saver_watch_list"}, blocking=True, return_response=True)
        got = {i["summary"]: i.get("description") for i in items["todo.grocery_saver_watch_list"]["items"]}
        assert got == {"Milk 2L": "Aldi $3.39", "Tim Tams": "Woolworths $3.00"}, got
        deals = hass.states.get("sensor.grocery_saver_watch_list_deals")
        assert deals.state == "0" and deals.attributes["watching"] == 2 and deals.attributes["last_run"]
        assert deals.attributes["pending"] == ["Tim Tams"]  # on special but no history yet
        # tick = stop watching
        uid = items["todo.grocery_saver_watch_list"]["items"][0]["uid"]
        await hass.services.async_call("todo", "update_item", {"entity_id": "todo.grocery_saver_watch_list", "item": uid, "status": "completed"}, blocking=True)
        assert hass.states.get("todo.grocery_saver_watch_list").state == "1"
        # search result to watch list
        await hass.services.async_call("grocery_saver", "search", {"query": "tim tam"}, blocking=True)
        await hass.services.async_call("grocery_saver", "add_search_result", {"index": 1, "target": "watch"}, blocking=True)
        await hass.async_block_till_done(wait_background_tasks=True)
        assert hass.states.get("todo.grocery_saver_watch_list").state == "2"
        # add_item with pin
        out = await hass.services.async_call("grocery_saver", "add_item", {"item": "Tim Tam Original 200g", "store": "coles", "product_id": "5"}, blocking=True, return_response=True)
        assert out == {"added": "Tim Tam Original 200g"}
    await hass.config_entries.async_unload(entry.entry_id)


async def test_deal_alert(hass):
    from pytest_homeassistant_custom_component.common import async_mock_service
    calls = async_mock_service(hass, "notify", "mobile_app_test")
    events = []
    hass.bus.async_listen("grocery_saver_new_deals", lambda e: events.append(e))
    sl = MockConfigEntry(domain="shopping_list"); sl.add_to_hass(hass)
    assert await hass.config_entries.async_setup(sl.entry_id)
    entry = MockConfigEntry(domain="grocery_saver", data={"todo_entity": "todo.shopping_list",
        "stores": ["woolworths", "coles", "aldi"], "cache_hours": 12, "update_minutes": 60},
        options={"todo_entity": "todo.shopping_list", "stores": ["woolworths", "coles", "aldi"],
                 "cache_hours": 12, "update_minutes": 60, "notify_service": "mobile_app_test"})
    entry.add_to_hass(hass)
    with patch("custom_components.grocery_saver.stores.StoreClient.search", fake_search):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done(wait_background_tasks=True)
        coord = entry.runtime_data
        # Tim Tams usually $6 at Woolworths for two months, now $3
        coord._history["woolworths:4"] = {"name": "Tim Tams", "first": "2026-01-01", "last": "2026-01-01",
                                          "points": [["2026-01-01", 6.0, None]]}
        coord.watch_add("Tim Tams")
        await hass.async_block_till_done(wait_background_tasks=True)
        await coord.async_price_watch()
        await hass.async_block_till_done()
        assert hass.states.get("sensor.grocery_saver_watch_list_deals").state == "1"
        assert len(calls) == 1 and "Tim Tams: $3.00 at Woolworths" in calls[0].data["message"], calls
        assert len(events) == 1
        # same deal next night: no repeat alert
        await coord.async_price_watch()
        assert len(calls) == 1
    await hass.config_entries.async_unload(entry.entry_id)


async def test_fix_a_match(hass):
    sl = MockConfigEntry(domain="shopping_list"); sl.add_to_hass(hass)
    assert await hass.config_entries.async_setup(sl.entry_id)
    await hass.services.async_call("shopping_list", "complete_all", {}, blocking=True)
    await hass.services.async_call("shopping_list", "clear_completed_items", {}, blocking=True)
    await hass.services.async_call("todo", "add_item", {"entity_id": "todo.shopping_list", "item": "tim tam"}, blocking=True)
    entry = MockConfigEntry(domain="grocery_saver", data={"todo_entity": "todo.shopping_list",
        "stores": ["woolworths", "coles", "aldi"], "cache_hours": 12, "update_minutes": 60})
    entry.add_to_hass(hass)
    with patch("custom_components.grocery_saver.stores.StoreClient.search", fake_search):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done(wait_background_tasks=True)
        rows = hass.states.get("sensor.grocery_saver_items_to_buy").attributes["rows"]
        assert rows[0]["prices"]["woolworths"]["name"].startswith("Woolworths Tim Tam Style")  # cheapest auto match
        sel = "select.grocery_saver_fix_a_match"
        assert "tim tam" in hass.states.get(sel).attributes["options"]
        await hass.services.async_call("select", "select_option", {"entity_id": sel, "option": "tim tam"}, blocking=True)
        await hass.async_block_till_done()
        cands = hass.states.get(sel).attributes["candidates"]
        assert cands[0]["current"] and cands[0]["store"] == "Woolworths"
        arnotts = next(c for c in cands if c["store"] == "Woolworths" and c["name"].startswith("Arnott's"))
        await hass.services.async_call("grocery_saver", "use_candidate", {"index": arnotts["n"]}, blocking=True)
        await hass.async_block_till_done()
        rows = hass.states.get("sensor.grocery_saver_items_to_buy").attributes["rows"]
        assert rows[0]["prices"]["woolworths"]["name"].startswith("Arnott's"), rows
        await hass.services.async_call("grocery_saver", "auto_match", {}, blocking=True)
        rows = hass.states.get("sensor.grocery_saver_items_to_buy").attributes["rows"]
        assert rows[0]["prices"]["woolworths"]["name"].startswith("Woolworths Tim Tam Style")
    await hass.config_entries.async_unload(entry.entry_id)
