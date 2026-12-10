"""Shop card: each phone views and ticks its own list."""

from unittest.mock import patch

from .test_integration import fake_search
from .test_shopping import _items, _setup


async def test_shop_card_lists(hass, hass_ws_client, hass_admin_user):
    with patch("custom_components.grocery_saver.stores.StoreClient.search", fake_search):
        await _setup(hass)
        gs = "grocery_saver"
        await hass.services.async_call(gs, "add_items", {"items": "milk 2L, bread"}, blocking=True, return_response=True)
        await hass.services.async_call(gs, "create_list", {"name": "Movie night", "show": False}, blocking=True,
                                       return_response=True)
        await hass.async_block_till_done(wait_background_tasks=True)
        ws = await hass_ws_client(hass)

        await ws.send_json({"id": 1, "type": "grocery_saver/shop/subscribe"})
        assert (await ws.receive_json())["success"]

        # Another phone adds to Movie night without changing what's shown elsewhere
        await ws.send_json({"id": 2, "type": "grocery_saver/shop/add", "list": "Movie night", "text": "popcorn, 2 chips"})
        msg = await ws.receive_json()
        while msg["id"] != 2:
            msg = await ws.receive_json()
        assert msg["result"]["list"] == "Movie night"
        assert hass.states.get("select.grocery_saver_showing_list").state == "Main list"

        async def call(n, **kw):
            await ws.send_json({"id": n, **kw})
            m = await ws.receive_json()
            while m["id"] != n:
                m = await ws.receive_json()
            return m

        v = (await call(3, type="grocery_saver/shop/view", list="movie night"))["result"]
        assert v["list"]["name"] == "Movie night"
        assert sorted(r["name"] for r in v["rows"]) == ["Chips", "Popcorn"]
        main = (await call(4, type="grocery_saver/shop/view", list="main", shop_at="woolworths"))["result"]
        assert main["list"]["name"] == "Main list" and main["shop_at"] == "Woolworths"
        assert {r["name"] for r in main["rows"]} | {e["name"] for e in main["elsewhere"]} == {"Milk 2L", "Bread"}

        # Tick on Movie night; main list untouched; untick puts it back
        pop = next(r for r in v["rows"] if r["name"] == "Popcorn")
        assert (await call(5, type="grocery_saver/shop/tick", list=v["list"]["key"], uid=pop["uid"]))["success"]
        v = (await call(6, type="grocery_saver/shop/view", list=v["list"]["key"]))["result"]
        assert [r["name"] for r in v["rows"]] == ["Chips"] and v["ticked"] == 1
        coord = hass.config_entries.async_entries(gs)[0].runtime_data
        assert coord.bought["popcorn"]["count"] == 1
        assert ("Milk 2L", "needs_action") in await _items(hass)
        await call(7, type="grocery_saver/shop/tick", list=v["list"]["key"], uid=pop["uid"], done=False)
        assert coord.bought["popcorn"]["count"] == 0
        await call(8, type="grocery_saver/shop/tick", list=v["list"]["key"], uid=pop["uid"])
        assert (await call(9, type="grocery_saver/shop/clear", list=v["list"]["key"]))["success"]
        v = (await call(10, type="grocery_saver/shop/view", list=v["list"]["key"]))["result"]
        assert v["ticked"] == 0

        # "mine" makes and shows the logged-in user's own list
        v = (await call(11, type="grocery_saver/shop/view", list="mine"))["result"]
        assert v["list"]["owner"] == hass_admin_user.id


async def test_price_history_and_one_store(hass, hass_ws_client):
    with patch("custom_components.grocery_saver.stores.StoreClient.search", fake_search):
        await _setup(hass)
        gs = "grocery_saver"
        await hass.services.async_call(gs, "add_items", {"items": "milk 2L, bread"}, blocking=True, return_response=True)
        await hass.services.async_call(gs, "refresh", {}, blocking=True)
        await hass.async_block_till_done(wait_background_tasks=True)
        ws = await hass_ws_client(hass)
        await ws.send_json({"id": 1, "type": "grocery_saver/history/items"})
        items = (await ws.receive_json())["result"]["items"]
        assert "Milk 2L" in items
        await ws.send_json({"id": 2, "type": "grocery_saver/history/get", "item": "Milk 2L"})
        h = (await ws.receive_json())["result"]
        assert h["stores"] and h["best"]["advice"]["kind"] == "learning"
        assert all(s["points"] for s in h["stores"])

        await hass.services.async_call("select", "select_option", {"entity_id": "select.grocery_saver_shopping_at",
                                                                   "option": "Aldi"}, blocking=True)
        await hass.async_block_till_done()
        a = hass.states.get("sensor.grocery_saver_shopping_list").attributes
        assert a["at_store"] == "Aldi"
        assert all(r["store"] in ("Aldi", None) for r in a["rows"])
