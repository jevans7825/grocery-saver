import importlib.util, sys, types, pathlib
base = pathlib.Path(__file__).resolve().parents[1] / "custom_components" / "grocery_saver"
pkg = types.ModuleType("gs"); pkg.__path__ = [str(base)]; sys.modules["gs"] = pkg
def load(name):
    spec = importlib.util.spec_from_file_location(f"gs.{name}", base / f"{name}.py")
    m = importlib.util.module_from_spec(spec); sys.modules[f"gs.{name}"] = m; spec.loader.exec_module(m); return m
c = load("compare")
P = c.Product

def test_parse():
    i = c.parse_item("2 x Milk 2L"); assert (i.query, i.qty) == ("Milk 2L", 2)
    i = c.parse_item("bananas x3"); assert (i.query, i.qty) == ("bananas", 3)
    i = c.parse_item("Eggs (2)"); assert (i.query, i.qty) == ("Eggs", 2)
    i = c.parse_item("Tim Tams", "coles=123 woolies: 456"); assert i.pins == {"coles": "123", "woolworths": "456"}
    i = c.parse_item("Weet-Bix 1.2kg"); assert i.qty == 1

def test_match():
    assert c.match_score("full cream milk 2l", "Coles Full Cream Milk 2L") == 1
    assert c.match_score("full cream milk 2L", "FARMDALE Full Cream Milk 2 l") == 1
    assert c.match_score("bananas", "Cavendish Banana Each") == 1
    assert c.match_score("milk 2l", "Milk Chocolate 200g") < 1

def test_pick():
    item = c.parse_item("full cream milk 2l")
    res = [P("coles","1","a2 Milk Full Cream Milk 2L",7.3), P("coles","2","Coles Full Cream Milk 2L",3.4), P("coles","3","Coles Light Milk 2L",3.4)]
    assert c.pick_product(item, res, "coles").product_id == "2"
    item = c.parse_item("full cream milk 2l", "coles=1")
    assert c.pick_product(item, res, "coles").product_id == "1"
    assert c.pick_product(c.parse_item("dragonfruit"), res, "coles") is None

def test_basket():
    items = [c.parse_item("milk"), c.parse_item("2 x bread"), c.parse_item("caviar")]
    m = {
      "milk": {"woolworths": P("woolworths","1","milk",3.4), "coles": P("coles","2","milk",3.5), "aldi": P("aldi","3","milk",3.39)},
      "2 x bread": {"woolworths": P("woolworths","4","bread",4.0, on_special=True, was_price=5.0), "coles": P("coles","5","bread",4.5), "aldi": None},
      "caviar": {"woolworths": None, "coles": None, "aldi": None},
    }
    b = c.build_basket(items, m, ["woolworths","coles","aldi"])
    assert b["items_priced"] == 2 and b["unpriced"] == ["caviar"]
    assert b["store_totals"] == {"woolworths": 11.4, "coles": 12.5, "aldi": 3.39}
    assert b["split_total"] == 11.39
    assert b["best_single"] == "woolworths"
    assert b["savings_vs_single"] == 0.01
    assert b["like_for_like_count"] == 1 and b["like_for_like"]["aldi"] == 3.39
    assert b["stores_used"] == ["woolworths","aldi"]
    assert b["specials"][0]["item"] == "bread"
    assert b["rows"][1]["save"] == 1.0

def test_live_mismatches():
    # Real bad matches seen at Aldi on 7 Dec 2026
    assert c.match_score("Bananas", "Brooklea Kids Banana Yogurt Pouch 70g") == 0
    assert c.match_score("Bananas", "Cavendish Bananas each") == 1
    assert c.match_score("Weet-Bix 1.2kg", "Sanitarium Weet-Bix 375g") == 0
    assert c.match_score("Weet-Bix 1.2kg", "Sanitarium Weet-bix Cereal 1.2kg") == 1
    eggs = c.parse_item("Free range eggs 12 pack")
    assert c.pick_product(eggs, [P("aldi","1","Cucina Free Range Egg Pappardelle 375g",4.49)], "aldi") is None
    assert c.pick_product(eggs, [P("aldi","2","Lodge Farm Free Range Eggs 12 Pack 700g",6.29)], "aldi").product_id == "2"
    assert c.match_score("Tim Tam original", "Arnott's Tim Tam Original Chocolate Biscuits 200g") == 1
    assert c.match_score("nutella", "Nutella B Ready Biscuit 6 pack") == 0
    assert c.match_score("nutella", "Ferrero Nutella 400g") == 1
    assert c.match_score("nutella", "Nutella Hazelnut Spread 400g") == 1
    assert c.match_score("nutella", "Nutella Croissants 4 pack") == 0
    assert c.match_score("milk", "Cadbury Dairy Milk Chocolate 180g") == 0
    # 4+ words may miss one non-size word
    item = c.parse_item("Dairy farmers full cream milk 2L")
    assert c.pick_product(item, [P("coles","3","Dairy Farmers Full Milk 2L",4.7)], "coles") is not None

def test_verdicts():
    h = {}
    tt = lambda price, was=None, sp=False: P("coles", "5", "Tim Tam", price, was_price=was, on_special=sp)
    # Day 0..59 at $6, then half price $3
    c.record_price(h, tt(6.0), "2026-09-01")
    assert c.price_verdict(h, tt(6.0), "2026-09-05")["verdict"] == "new"
    v = c.price_verdict(h, tt(3.0, 6.0, True), "2026-11-01")
    c.record_price(h, tt(3.0, 6.0, True), "2026-11-01")
    v = c.price_verdict(h, tt(3.0, 6.0, True), "2026-11-01")
    assert v["verdict"] == "great" and v["usual"] == 6.0, v
    # Fake special: price bumped to 8 for a while, then "special" back to 6 (was 8) -> usual is 6
    h2 = {}
    c.record_price(h2, tt(6.0), "2026-08-01")
    c.record_price(h2, tt(8.0), "2026-11-20")
    c.record_price(h2, tt(6.0, 8.0, True), "2026-11-25")
    v = c.price_verdict(h2, tt(6.0, 8.0, True), "2026-11-25")
    assert v["verdict"] == "not_a_deal", v
    # Inflated was-price never seen
    h3 = {}
    c.record_price(h3, tt(5.0), "2026-09-01")
    v = c.price_verdict(h3, tt(5.0, 9.0, True), "2026-11-01")
    assert v["verdict"] == "not_a_deal" and "usually" in v["reason"], v
    # Basket carries verdicts
    item = c.parse_item("tim tam")
    b = c.build_basket([item], {"tim tam": {"coles": tt(5.0, 9.0, True)}}, ["coles"], {"coles:5": v})
    assert b["fake_specials"][0]["store"] == "coles" and b["rows"][0]["prices"]["coles"]["verdict"] == "not_a_deal"
    # Prune keeps the last old point
    h4 = {"k": {"name": "x", "first": "2026-01-01", "last": "2026-12-01", "points": [["2026-01-01", 1, None], ["2026-02-01", 2, None], ["2026-11-01", 3, None]]}}
    c.prune_history(h4, "2026-06-01")
    assert h4["k"]["points"] == [["2026-02-01", 2, None], ["2026-11-01", 3, None]]

def test_rank_search_no_size_only_matches():
    res = c.rank_search("nutella 1kg", {
        "aldi": [P("aldi","1","Mandarins 1kg",3.99), P("aldi","2","Ferrero Nutella 900g",11.99)],
        "woolworths": [P("woolworths","3","Nutella Hazelnut Spread 1kg",14.8)]})
    assert [p.product_id for p in res] == ["2", "3"]  # Aldi near miss (900g) kept, mandarins dropped
    res = c.rank_search("nutella 2kg", {"aldi": [P("aldi","1","Mandarins 1kg",3.99), P("aldi","2","Ferrero Nutella 900g",11.99)]})
    assert [p.product_id for p in res] == ["2"]

def test_sizes_and_closest():
    assert c.parse_sizes("Farmdale Full Cream Milk 2L") == {"ml": 2000}
    assert c.parse_sizes("Coke 10 x 375ml") == {"ml": 3750}
    assert c.parse_sizes("Woolworths 12 Pack Large Free Range Eggs 600g") == {"ea": 12, "g": 600}
    item = c.parse_item("Full cream milk 3L")
    aldi = [P("aldi","1","Farmdale Full Cream Milk 2L",3.39), P("aldi","2","Farmdale Full Cream Milk 1L",1.99),
            P("aldi","9","Farmdale Light Milk 2L",3.0)]
    p = c.pick_product(item, aldi, "aldi")
    assert p.product_id == "1" and p.equiv == 5.08 and p.size_note == "2L, not 3L", p
    # exact size still wins and has no note
    p = c.pick_product(item, aldi + [P("aldi","3","Farmdale Full Cream Milk 3L",4.95)], "aldi")
    assert p.product_id == "3" and p.size_note is None
    # silly sizes rejected
    assert c.pick_product(c.parse_item("Coke 10L"), [P("aldi","4","Coke 375ml",1.0)], "aldi") is None
    # basket compares on the size-adjusted price
    woolies = P("woolworths","5","Woolworths Full Cream Milk 3L",4.95)
    aldi_p = c.pick_product(item, aldi, "aldi")
    b = c.build_basket([item], {item.raw: {"woolworths": woolies, "aldi": aldi_p}}, ["woolworths", "aldi"])
    row = b["rows"][0]
    assert row["cheapest"] == "woolworths" and row["prices"]["aldi"]["size_note"] == "2L, not 3L"
    assert row["prices"]["aldi"]["equiv"] == 5.08 and row["save"] == 0.13

def test_loose():
    item = c.parse_item("Nutella Hazelnut Chocolate Spread 1kg")
    aldi = [P("aldi","1","Ferrero Nutella 400g",6.69), P("aldi","2","Ferrero Nutella 900g",11.99), P("aldi","3","Mandarins 1kg",3.99)]
    p = c.pick_product(item, aldi, "aldi")
    assert p.product_id == "2" and p.similar and p.size_note == "900g, not 1kg" and p.equiv == 13.32, p
    # brand must be there
    item = c.parse_item("Moccona Freeze Dried Instant Coffee Classic Medium Roast 200g")
    assert c.pick_product(item, [P("aldi","4","Alcafe Freeze Dried Instant Coffee 200g",7.99)], "aldi") is None
    # strict match is not marked similar
    p = c.pick_product(c.parse_item("full cream milk 2l"), [P("coles","5","Coles Full Cream Milk 2L",3.4)], "coles")
    assert not p.similar
    # form words still block
    assert not c.loose_match("Nutella Spread 1kg", "Nutella Croissants 4 pack")

if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"): f(); print("ok", k)


def test_small_pack_does_not_make_store_look_cheaper():
    """IGA's 49g M&Ms ($1.50) mustn't beat Aldi's 180g ($4.79) in the store total."""
    item = c.parse_item("Milk Chocolate MMs 180g")
    aldi = c.Product("aldi", "1", "M&Ms 180g", 4.79)
    iga = c.Product("iga", "2", "M&Ms 49g", 1.50, size_note="49g, not 180g", equiv=5.51)
    b = c.build_basket([item], {item.raw: {"aldi": aldi, "iga": iga}}, ["aldi", "iga"])
    assert b["split_total"] == 4.79
    assert b["store_totals"] == {"aldi": 4.79, "iga": 5.51}
    assert b["store_shelf_totals"]["iga"] == 1.5 and b["store_adjusted"]["iga"] == 1
    assert b["split_total"] <= min(b["store_totals"].values())


def test_buy_advice():
    from custom_components.grocery_saver.compare import buy_advice

    h = {"name": "Milk 2L", "first": "2026-09-01", "points": [
        ["2026-09-01", 3.10, None], ["2026-09-15", 2.50, 3.10], ["2026-09-22", 3.10, None],
        ["2026-10-13", 2.50, 3.10], ["2026-10-20", 3.10, None], ["2026-11-10", 2.50, 3.10], ["2026-11-17", 3.10, None]]}
    a = buy_advice(h, "woolworths", "2026-11-30")
    assert a["usual"] == 3.10 and a["low"] == 2.50
    assert a["drops"] == ["2026-09-15", "2026-10-13", "2026-11-10"] and a["every_days"] == 28
    assert a["advice"]["kind"] == "wait" and "8 Dec" in a["advice"]["text"]
    h["points"].append(["2026-12-08", 2.50, 3.10])
    assert buy_advice(h, "woolworths", "2026-12-09")["advice"]["kind"] == "buy"
    new = {"name": "Eggs", "first": "2026-12-07", "points": [["2026-12-07", 5.89, None]]}
    assert buy_advice(new, "aldi", "2026-12-10")["advice"]["kind"] == "learning"
