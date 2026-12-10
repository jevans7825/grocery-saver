import base64
import json
from unittest.mock import patch

from homeassistant.core import SupportsResponse
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.grocery_saver.compare import Product
from custom_components.grocery_saver.receipts import compare_item, parse_ai_reply, query_for, store_key, summarise

AI_REPLY = "```json\n" + json.dumps({
    "store": "ALDI Stores Sampletown", "date": "2026-12-07", "total": 30.27,
    "items": [
        {"text": "QuiltonTletPpr18pk", "name": "Quilton Toilet Paper 18 Pack", "brand": "Quilton",
         "search": "toilet paper 18 pack", "qty": 1, "price": 10.29},
        {"text": "I/C B/R Van R/F 2L", "name": "Reduced Fat Vanilla Ice Cream 2L", "brand": None,
         "search": "vanilla ice cream 2L", "qty": 1, "price": 6.49},
        {"text": "Bf Sctch Fillet CW", "name": "Beef Scotch Fillet", "brand": None, "search": "beef scotch fillet",
         "qty": 1, "price": 27.60, "sold_by_weight": True, "weight_kg": None},
        {"text": "Subtotal", "name": "", "price": 44.38},
    ]}) + "\n```"


def test_parse_and_helpers():
    r = parse_ai_reply(AI_REPLY)
    assert r["store"].startswith("ALDI") and r["date"] == "2026-12-07" and r["total"] == 30.27
    assert [i["name"] for i in r["items"]] == ["Quilton Toilet Paper 18 Pack", "Reduced Fat Vanilla Ice Cream 2L", "Beef Scotch Fillet"]
    assert r["items"][2]["by_weight"] is True
    assert store_key(r["store"]) == "aldi" and store_key("IGA Padstow") == "iga"
    assert query_for(r["items"][0]) == "Quilton toilet paper 18 pack"
    assert query_for(r["items"][1]) == "vanilla ice cream 2L"


def test_compare_and_summary():
    items = parse_ai_reply(AI_REPLY)["items"]
    compare_item(items[0], {"woolworths": [Product("woolworths", "1", "Quilton 3 Ply Toilet Paper 18 Pack", 14.0)]})
    compare_item(items[1], {"woolworths": [Product("woolworths", "2", "Woolworths Reduced Fat Vanilla Ice Cream 2L", 4.5)]})
    compare_item(items[2], {"woolworths": [Product("woolworths", "3", "Beef Scotch Fillet Steak", 9.5)]})
    assert items[0]["others"]["woolworths"]["line"] == 14.0 and "cheaper_at" not in items[0]
    assert items[1]["cheaper_at"] == "Woolworths" and items[1]["saving"] == 1.99
    assert items[2]["others"] == {} and items[2]["skipped"]
    s = summarise(items, ["woolworths", "coles"])
    assert s["stores"]["woolworths"] == {"name": "Woolworths", "count": 2, "would_cost": 18.5, "you_paid": 16.78, "difference": 1.72}
    assert s["cheaper_elsewhere"] == [{"name": "Reduced Fat Vanilla Ice Cream 2L", "store": "Woolworths", "saving": 1.99}]


PRICES = {
    ("woolworths", "Quilton toilet paper 18 pack"): [Product("woolworths", "1", "Quilton 3 Ply Toilet Paper 18 Pack", 14.0)],
    ("coles", "Quilton toilet paper 18 pack"): [Product("coles", "5", "Quilton 3 Ply Toilet Paper 18 Pack", 13.0)],
    ("woolworths", "vanilla ice cream 2L"): [Product("woolworths", "2", "Woolworths Reduced Fat Vanilla Ice Cream 2L", 4.5)],
}


async def fake_search(self, query):
    return PRICES.get((self.store, query), [])


async def test_scan_flow(hass, hass_ws_client, tmp_path):
    hass.config.media_dirs = {"local": str(tmp_path)}
    sl = MockConfigEntry(domain="shopping_list")
    sl.add_to_hass(hass)
    assert await hass.config_entries.async_setup(sl.entry_id)
    calls = []

    async def fake_ai(call):
        calls.append(call.data)
        return {"data": AI_REPLY}

    hass.services.async_register("ai_task", "generate_data", fake_ai, supports_response=SupportsResponse.ONLY)
    hass.states.async_set("ai_task.test_ai", "unknown")
    entry = MockConfigEntry(domain="grocery_saver", data={
        "todo_entity": "todo.shopping_list", "stores": ["woolworths", "coles", "aldi"], "cache_hours": 12, "update_minutes": 60})
    entry.add_to_hass(hass)
    with patch("custom_components.grocery_saver.stores.StoreClient.search", fake_search):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done(wait_background_tasks=True)
        ws = await hass_ws_client(hass)
        img = "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8" + b"x" * 5000).decode()
        await ws.send_json({"id": 1, "type": "grocery_saver/receipts/scan", "image": img})
        res = await ws.receive_json()
        assert res["success"], res
        rid = res["result"]["id"]
        assert calls[0]["entity_id"] == "ai_task.test_ai"
        assert calls[0]["attachments"][0]["media_content_id"].startswith("media-source://media_source/local/grocery_saver_receipts/")
        assert len(list((tmp_path / "grocery_saver_receipts").iterdir())) == 1
        await hass.async_block_till_done(wait_background_tasks=True)

        await ws.send_json({"id": 2, "type": "grocery_saver/receipts/get", "receipt_id": rid})
        r = (await ws.receive_json())["result"]
        assert r["status"] == "done"
        s = r["summary"]["stores"]
        assert s["woolworths"]["difference"] == 1.72 and s["coles"]["difference"] == 2.71
        assert "aldi" not in s  # the receipt's own store isn't compared

        await ws.send_json({"id": 3, "type": "grocery_saver/receipts/list"})
        lst = (await ws.receive_json())["result"]
        assert lst["receipts"][0]["id"] == rid and lst["receipts"][0]["items"] == 3
        st = hass.states.get("sensor.grocery_saver_grocery_spend_this_month")
        assert st is not None
        # Bought items feed "Buy again"
        names = [x["name"] for x in hass.states.get("sensor.grocery_saver_buy_again").attributes["suggestions"]]
        assert "Quilton Toilet Paper 18 Pack" in names and "Vanilla ice cream 2L" in names

        # Fix an item name and re-check
        await ws.send_json({"id": 4, "type": "grocery_saver/receipts/update", "receipt_id": rid,
                            "items": [{"i": 0, "name": "Quilton Toilet Paper 18 Pack", "qty": 1, "price": 10.29},
                                      {"i": 1, "name": "vanilla ice cream 2L", "qty": 2, "price": 12.98}]})
        assert (await ws.receive_json())["success"]
        await hass.async_block_till_done(wait_background_tasks=True)
        await ws.send_json({"id": 5, "type": "grocery_saver/receipts/get", "receipt_id": rid})
        r = (await ws.receive_json())["result"]
        assert len(r["items"]) == 2 and r["items"][1]["others"]["woolworths"]["line"] == 9.0

        await ws.send_json({"id": 6, "type": "grocery_saver/receipts/to_list", "receipt_id": rid, "items": [0]})
        assert (await ws.receive_json())["result"]["added"] == ["Quilton Toilet Paper 18 Pack"]

        await ws.send_json({"id": 7, "type": "grocery_saver/receipts/delete", "receipt_id": rid})
        assert (await ws.receive_json())["success"]
        assert list((tmp_path / "grocery_saver_receipts").iterdir()) == []
        names = [x["name"] for x in hass.states.get("sensor.grocery_saver_buy_again").attributes["suggestions"]]
        assert "Vanilla ice cream 2L" not in names
    assert await hass.config_entries.async_unload(entry.entry_id)


def test_fix_date():
    from datetime import date

    from custom_components.grocery_saver.receipts import fix_date
    assert fix_date("2026-07-12", date(2026, 12, 7)) == "2026-12-07"  # recent once swapped
    assert fix_date("2026-03-15", date(2026, 12, 7)) == "2026-03-15"  # can't be swapped: trusted
    assert fix_date("2026-12-07", date(2026, 7, 13)) == "2026-07-12"
    assert fix_date("2026-12-25", date(2026, 12, 7)) == "2026-12-07"
    assert fix_date(None, date(2026, 12, 7)) == "2026-12-07"
    assert fix_date("2026-10-12", date(2026, 12, 10)) == "2026-12-10"  # 59 days old, but swapped is today
    assert fix_date("2026-11-20", date(2026, 12, 10)) == "2026-11-20"  # can't be swapped
    assert fix_date("2026-12-03", date(2026, 12, 10)) == "2026-12-03"  # recent: trusted


def test_unsure_matches_not_counted():
    from custom_components.grocery_saver.receipts import compare_item, summarise
    item = {"name": "Corn Cob 400g", "search": "corn cob 400g", "brand": None, "qty": 2, "price": 9.92}
    compare_item(item, {"woolworths": [Product("woolworths", "9", "Woolworths Popping Corn Kernels 400g", 1.75)]})
    big = {"name": "Canola Oil 2L", "search": "canola oil 2L", "brand": None, "qty": 1, "price": 5.49}
    compare_item(big, {"woolworths": [Product("woolworths", "8", "Woolworths Canola Oil 4L", 11.9)]})
    assert item["others"] == {} or "woolworths" in item.get("maybe", {}) or item["others"]["woolworths"]["similar"] is False
    assert big["others"] == {} and big["maybe"]["woolworths"]["size_note"]
    s = summarise([item, big], ["woolworths"])
    assert s["unsure"] >= 1


def test_stats():
    from datetime import date
    from types import SimpleNamespace

    from custom_components.grocery_saver.receipts import ReceiptBook
    fake = SimpleNamespace(receipts=[
        {"id": "a", "created": 1, "status": "done", "store": "Aldi", "date": "2026-12-07", "total": 100.0,
         "items": [{"name": "Milk 2L", "price": 4.0}, {"name": "Bananas", "price": 3.0, "aisle": "produce"}],
         "summary": {"stores": {"woolworths": {"difference": 10.0, "count": 5}, "coles": {"difference": 6.0, "count": 4}}}},
        {"id": "b", "created": 2, "status": "done", "store": "Woolworths", "date": "2026-12-01", "total": 50.0, "items": []},
        {"id": "c", "created": 3, "status": "done", "store": "Coles", "date": "2026-11-20", "total": 30.0, "items": []},
        {"id": "d", "created": 4, "status": "failed", "store": None, "date": "2026-12-07", "total": None, "items": []},
    ])
    st = ReceiptBook.stats(fake, date(2026, 12, 7), 120)
    assert st["week"] == {"start": "2026-12-07", "spend": 100.0, "count": 1, "budget": 120, "left": 20.0, "pct": 83}
    assert st["month"] == {"month": "2026-12", "spend": 150.0, "count": 2, "saved": 6.0}
    assert st["by_store"][0] == {"name": "Aldi", "total": 100.0}
    assert {a["key"] for a in st["by_aisle"]} == {"dairy", "produce"}
    assert [m["total"] for m in st["months"]][-2:] == [30.0, 150.0]
