"""Shop card: each phone views and ticks its own list."""

from unittest.mock import patch

from custom_components.grocery_saver.stores import StoreError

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


async def test_typed_woolworths_price(hass, hass_ws_client):
    """A price typed in by hand is used until a newer lookup finds the item."""
    calls = []

    async def woolworths_down(self, query):
        calls.append((self.store, query))
        if self.store == "woolworths":
            raise StoreError("woolworths: HTTP 404")
        return await fake_search(self, query)

    with patch("custom_components.grocery_saver.stores.StoreClient.search", woolworths_down):
        await _setup(hass)
        gs = "grocery_saver"
        await hass.services.async_call(gs, "add_items", {"items": "2 x Milk 2L"}, blocking=True, return_response=True)
        await hass.async_block_till_done(wait_background_tasks=True)
        coord = hass.config_entries.async_entries(gs)[0].runtime_data
        ws = await hass_ws_client(hass)
        n = 0

        async def call(**kw):
            nonlocal n
            n += 1
            await ws.send_json({"id": n, **kw})
            return await ws.receive_json()

        async def row():
            v = (await call(type="grocery_saver/shop/view", list="main"))["result"]
            await hass.async_block_till_done(wait_background_tasks=True)
            return v["rows"][0]

        r = await row()
        assert r["query"] == "Milk 2L" and r["saved"] is None and r["store"] == "Aldi"
        # Reloading the card doesn't keep asking a store that's down
        before = len(calls)
        await row()
        await row()
        assert len(calls) == before

        for bad in (0, -1, 5000):
            assert not (await call(type="grocery_saver/price/save", item="Milk 2L", price=bad))["success"]
        assert (await call(type="grocery_saver/price/save", item="2 x milk 2l", price=2.5))["success"]
        r = await row()
        assert r["store"] == "Woolworths" and r["price"] == 5.0 and r["saved"]["price"] == 2.5
        await coord.async_refresh()
        p = coord.data["rows"][0]["prices"]["woolworths"]
        assert p["price"] == 2.5 and "price you saved" in p["name"] and "browse.woolworths.com.au" in p["url"]

        # An older lookup doesn't replace it, a newer one does
        prod = {"store": "woolworths", "product_id": "1", "name": "Woolworths Full Cream Milk 2L", "price": 3.4}
        saved_at = coord.manual_prices["milk 2l"]["t"]
        coord._cache["woolworths"]["milk 2l"] = {"t": saved_at - 60, "products": [prod]}
        assert (await row())["price"] == 5.0
        coord._cache["woolworths"]["milk 2l"] = {"t": saved_at + 60, "products": [prod]}
        r = await row()
        assert r["saved"] is None and r["store"] == "Aldi"

        coord._cache["woolworths"].clear()
        assert (await call(type="grocery_saver/price/save", item="Milk 2L", price=None))["success"]
        assert coord.manual_prices == {}
