from unittest.mock import patch

from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.grocery_saver.compare import Product
from custom_components.grocery_saver.stores import StoreError

PRICES = {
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
