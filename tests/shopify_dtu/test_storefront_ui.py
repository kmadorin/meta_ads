import pytest


@pytest.mark.asyncio
async def test_home_has_dawn_tells(client):
    r = await client.get("/")
    assert r.status_code == 200
    html = r.text
    assert "Free shipping across Serbia" in html          # announcement bar
    assert 'id="cart-count"' in html                       # cart count bubble
    assert "Nature in service of health" in html           # tagline / hero
    assert "Sort" in html and "Filter" in html             # collection bar
    assert "linden-honey-500g" in html                     # product grid card


@pytest.mark.asyncio
async def test_pdp_has_buy_buttons(client):
    r = await client.get("/product/linden-honey-500g")
    assert r.status_code == 200
    html = r.text
    assert "Add to cart" in html                           # outlined
    assert "Buy it now" in html                            # filled
    assert 'class="qty-stepper"' in html                   # quantity stepper
    assert "PDO" in html                                   # trust badge
    assert "500g" in html and "1000g" in html              # variant selector


@pytest.mark.asyncio
async def test_checkout_page_solana_section(client):
    r = await client.get("/checkout?sku=linden-honey-500g")
    assert r.status_code == 200
    html = r.text
    assert "Pay with USDC (Solana)" in html
    assert "Taxes and shipping calculated at checkout" in html
    assert "Solflare" in html
    assert 'id="solana-qr"' in html                        # QR mount
    assert "RSD" in html and "USDC" in html                # dual currency
