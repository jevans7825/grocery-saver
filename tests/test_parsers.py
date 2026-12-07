from custom_components.grocery_saver.stores import Aldi

HTML = '''<div class="product-grid"><div class="product-tile" data-x="1"><a class="base-link product-tile__link" href="/product/farmdale-full-cream-milk-2l-000000000000398689"><div class="product-tile__image-container"><img class="base-image" alt="x" src="https://dm.apac.cms.aldi.cx/is/image/aldiprodapac/product/jpg/scaleWidth/{width}/abc/Milk"></div>
<div class="product-tile__brandname"><p class="x">FARMDALE</p></div><div class="product-tile__name"><p>Full Cream Milk 2L</p></div>
<div class="product-tile__selling-size-and-comparison"><div class="product-tile__unit-of-measurement"><p>2 l</p></div><div class="product-tile__comparison-price"><p>($1.70 per 1 L)</p></div></div>
<div class="base-price base-price--product-tile"><div class="base-price__discount-tag__wrapper"></div><span class="base-price__regular"><span>$3.39</span></span></div></a></div>
<div class="product-tile"><a href="/product/farmdale-full-cream-milk-2l-000000000000398689"></a><div class="product-tile__name"><p>dup</p></div><span class="base-price__regular"><span>$3.39</span></span></div></div>'''

def test_aldi_parse():
    out = Aldi.parse(HTML)
    assert len(out) == 1
    p = out[0]
    assert p.product_id == "398689" and p.name == "Farmdale Full Cream Milk 2L"
    assert p.price == 3.39 and p.unit_price == "$1.70 per 1 L"
    assert p.url.endswith("398689")
    assert p.image == "https://dm.apac.cms.aldi.cx/is/image/aldiprodapac/product/jpg/scaleWidth/306/abc/Milk"
