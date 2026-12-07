import pathlib
from unittest.mock import patch

import yaml
from homeassistant.helpers.template import Template
from pytest_homeassistant_custom_component.common import MockConfigEntry

from .test_integration import fake_search


def _contents(node, out):
    if isinstance(node, dict):
        for k, v in node.items():
            if k in ("content", "primary", "secondary") and isinstance(v, str):
                out.append(v)
            else:
                _contents(v, out)
    elif isinstance(node, list):
        for v in node:
            _contents(v, out)
    return out


async def test_templates_render(hass):
    sl = MockConfigEntry(domain="shopping_list"); sl.add_to_hass(hass)
    assert await hass.config_entries.async_setup(sl.entry_id)
    await hass.services.async_call("shopping_list", "complete_all", {}, blocking=True)
    await hass.services.async_call("shopping_list", "clear_completed_items", {}, blocking=True)
    for item in ["Milk 2L", "2 x Tim Tams", "Unicorn steaks"]:
        await hass.services.async_call("todo", "add_item", {"entity_id": "todo.shopping_list", "item": item}, blocking=True)
    entry = MockConfigEntry(domain="grocery_saver", data={"todo_entity": "todo.shopping_list",
        "stores": ["woolworths", "coles", "aldi"], "cache_hours": 12, "update_minutes": 60})
    entry.add_to_hass(hass)
    with patch("custom_components.grocery_saver.stores.StoreClient.search", fake_search):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done(wait_background_tasks=True)
    view = yaml.safe_load(open(pathlib.Path(__file__).parents[1] / "dashboard" / "grocery-view.yaml"))
    for src in _contents(view, []):
        if "{{" not in src and "{%" not in src:
            continue
        src = src.replace("entity", "'sensor.grocery_saver_woolworths_total'") if "state_attr(entity" in src or "states(entity" in src else src
        out = Template(src, hass).async_render(parse_result=False)
        print("-----\n" + out)
    await hass.config_entries.async_unload(entry.entry_id)
