"""IGA Shop Online client, store choice and the 1.1 -> 1.2 migration."""

from unittest.mock import patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.grocery_saver.compare import Product, list_name_for
from custom_components.grocery_saver.receipts import store_key
from custom_components.grocery_saver.stores import IGA, StoreError, _iga_unit

from .test_integration import fake_search

# Trimmed from a real /api/storefront/stores/<id>/search response.
RESPONSE = {
    "total": 3,
    "items": [
        {"name": "A2 Milk Full Cream Milk", "brand": "A2 Milk", "productId": "726347", "sku": "726347",
         "priceNumeric": 10.5, "price": "$10.50", "priceLabel": "", "priceSource": "regular", "tprPrice": [],
         "pricePerUnit": "$3.50/l", "available": True, "sellBy": "Each",
         "unitOfSize": {"abbreviation": "l", "label": "Litre", "size": 3, "type": "litre"}},
        {"name": "Coca-Cola Classic Soft Drink Multipack Cans", "brand": "Coca-Cola", "productId": "111",
         "priceNumeric": 27, "priceLabel": "40% Off", "priceSource": "tpr",
         "tprPrice": [{"effectiveFrom": "2026-12-08T13:00:00Z", "effectiveUntil": "2026-12-15T13:00:00Z",
                       "label": "40% Off", "markdown": 27, "wholePrice": 27}],
         "pricePerUnit": "$1.13 each", "available": True,
         "unitOfSize": {"abbreviation": "", "label": "Each", "size": 24, "type": "each"}},
        {"name": "Coca-Cola No Sugar Bottle 600mL", "brand": "Coca-Cola", "productId": "222",
         "priceNumeric": 3.61, "priceLabel": "", "priceSource": "tpr", "tprPrice": [{"label": "", "markdown": 3.61}],
         "pricePerUnit": "$0.60/100ml", "available": True,
         "unitOfSize": {"abbreviation": "ml", "label": "Millilitre", "size": 600, "type": "millilitre"}},
        {"name": "Green Chilli Punnet", "brand": "", "productId": "444", "priceNumeric": 40, "sellBy": "Each",
         "available": True, "unitOfSize": {"abbreviation": "", "label": "Each", "size": 1, "type": "each"}},
        {"name": "Out Of Stock Thing", "brand": "X", "productId": "333", "priceNumeric": 1.0, "available": False},
    ],
}


def test_iga_parse():
    out = IGA.parse(RESPONSE)
    assert [p.product_id for p in out] == ["726347", "111", "222"]
    milk, coke, bottle = out
    assert milk.store == "iga" and milk.name == "A2 Milk Full Cream Milk 3L" and milk.price == 10.5
    assert milk.unit_price == "$3.50 / 1L" and not milk.on_special
    assert milk.url == "https://www.igashop.com.au/product/a2-milk-full-cream-milk-726347"
    assert milk.image.endswith("/igashop/images/726347")
    assert coke.on_special and coke.name == "Coca-Cola Classic Soft Drink Multipack Cans 24 pack"
    assert coke.unit_price == "$1.13 / 1EA"
    # the $40 chilli punnet (IGA's own listing error) is skipped
    assert "444" not in [p.product_id for p in out]
    # "tpr" with no label or end date is just IGA's everyday price, not a special
    assert not bottle.on_special and bottle.name == "Coca-Cola No Sugar Bottle 600mL"


def test_iga_parse_bad_response():
    with pytest.raises(StoreError):
        IGA.parse({"error": "nope"})


def test_iga_unit():
    assert _iga_unit("$12.00/kg") == "$12.00 / 1kg"
    assert _iga_unit("$0.60/100g") == "$0.60 / 100g"
    assert _iga_unit("") is None
    assert _iga_unit("weird") == "weird"


def test_iga_store_id_default():
    assert IGA(None).store_id == "21776"
    assert IGA(None, "52511").store_id == "52511"


def test_iga_house_brands_dropped():
    p = Product("iga", "1", "Community Co Full Cream Milk 2L", 3.1, brand="Community Co")
    assert list_name_for(p) == "Full Cream Milk 2L"
    p = Product("iga", "2", "Black & Gold Baked Beans 420g", 0.9, brand="Black & Gold")
    assert list_name_for(p) == "Baked Beans 420g"
    p = Product("iga", "3", "Bega Tasty Cheese 500g", 7.0, brand="Bega")
    assert list_name_for(p) == "Bega Tasty Cheese 500g"


def test_receipt_store_key():
    assert store_key("IGA Condell Park") == "iga"
    assert store_key("Supa IGA") == "iga"
    assert store_key("Bridgegate Bakery") is None
    assert store_key("ALDI Stores") == "aldi"


async def test_migration_adds_iga(hass):
    entry = MockConfigEntry(domain="grocery_saver", version=1, minor_version=1, data={
        "todo_entity": "todo.shopping_list", "stores": ["woolworths", "coles", "aldi"],
        "cache_hours": 12, "update_minutes": 60},
        options={"todo_entity": "todo.shopping_list", "stores": ["woolworths", "aldi"],
                 "cache_hours": 12, "update_minutes": 60})
    entry.add_to_hass(hass)
    with patch("custom_components.grocery_saver.stores.StoreClient.search", fake_search):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done(wait_background_tasks=True)
    assert entry.minor_version == 2
    assert entry.options["stores"] == ["woolworths", "aldi", "iga"]
    assert entry.data["iga_store"] == "21776"
    coord = entry.runtime_data
    assert coord.clients["iga"].store_id == "21776"
    assert hass.states.get("sensor.grocery_saver_iga_total") is not None


async def test_options_iga_store(hass):
    entry = MockConfigEntry(domain="grocery_saver", version=1, minor_version=2, data={
        "todo_entity": "todo.shopping_list", "stores": ["woolworths", "iga"], "cache_hours": 12, "update_minutes": 60})
    entry.add_to_hass(hass)
    with patch("custom_components.grocery_saver.stores.StoreClient.search", fake_search):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done(wait_background_tasks=True)
        result = await hass.config_entries.options.async_init(entry.entry_id)
        base = {"todo_entity": "todo.shopping_list", "stores": ["woolworths", "iga"], "cache_hours": 12, "update_minutes": 60}
        result = await hass.config_entries.options.async_configure(result["flow_id"], {**base, "iga_store": "abc"})
        assert result["errors"] == {"iga_store": "bad_iga_store"}
        result = await hass.config_entries.options.async_configure(result["flow_id"], {**base, "iga_store": " 52511 "})
        assert result["type"] == "create_entry"
        await hass.async_block_till_done(wait_background_tasks=True)
    assert entry.runtime_data.clients["iga"].store_id == "52511"
