from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse

from shopify_dtu.db import get_conn

router = APIRouter()

_HEAD = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Apitherapy — Nature in service of health</title>
<link rel="stylesheet" href="/storefront/static/storefront.css">
</head><body>
<div class="announcement-bar">Free shipping across Serbia · Nature in service of health</div>
<header class="site-header">
  <a class="brand" href="/">Apitherapy</a>
  <nav class="nav"><a href="/">Shop</a><a href="/#collection">Honey</a></nav>
  <button id="cart-toggle" class="cart-btn" onclick="openCart()">
    Cart <span id="cart-count" class="cart-count">0</span>
  </button>
</header>
"""

_FOOTER = """
<aside id="cart-drawer" class="cart-drawer">
  <div class="cart-drawer-head"><h2>Your cart</h2><button onclick="closeCart()">×</button></div>
  <div id="cart-items"></div>
  <a id="cart-checkout" class="btn btn-filled" href="#">Checkout</a>
</aside>
<div id="cart-overlay" class="cart-overlay" onclick="closeCart()"></div>
<footer class="site-footer"><p>Apitherapy · Nature in service of health · PDO-protected Serbian honey</p></footer>
<script src="/storefront/static/storefront.js"></script>
</body></html>
"""


def _money(rsd: float, usdc: float) -> str:
    return f'<span class="price">{rsd:g} RSD · ${usdc:g} USDC</span>'


@router.get("/", response_class=HTMLResponse)
async def home(conn=Depends(get_conn)) -> str:
    rows = conn.execute("SELECT * FROM products ORDER BY rowid").fetchall()
    hero = """
    <section class="hero">
      <h1>Nature in service of health</h1>
      <p>Raw Serbian honey, propolis and bee products from Fruska Gora.</p>
      <a class="btn btn-filled" href="#collection">Shop honey</a>
    </section>"""
    bar = """
    <div id="collection" class="collection-bar">
      <span class="filter">Filter ▾</span>
      <span class="sort">Sort ▾</span>
    </div>"""
    cards = []
    for r in rows[:8]:
        cards.append(f"""
        <a class="product-card" href="/product/{r['sku']}" data-sku="{r['sku']}">
          <div class="thumb"><img src="{r['image_url']}" alt="{r['title']}"></div>
          <h3>{r['title']}</h3>
          <p class="variant">{r['variant']}</p>
          {_money(r['price_rsd'], r['price_usdc'])}
        </a>""")
    grid = f'<section class="product-grid">{"".join(cards)}</section>'
    return _HEAD + hero + bar + grid + _FOOTER


@router.get("/product/{sku}", response_class=HTMLResponse)
async def pdp(sku: str, conn=Depends(get_conn)) -> str:
    row = conn.execute("SELECT * FROM products WHERE sku=?", (sku,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="product not found")
    # Variant options: this SKU plus its sibling weight if it exists.
    variants = ["500g", "1000g"]
    options = "".join(f'<option value="{v}">{v}</option>' for v in variants)
    body = f"""
    <main class="pdp">
      <div class="gallery"><img src="{row['image_url']}" alt="{row['title']}"></div>
      <div class="pdp-info">
        <h1>{row['title']}</h1>
        {_money(row['price_rsd'], row['price_usdc'])}
        <label class="variant-label">Size
          <select id="variant" class="variant-select">{options}</select>
        </label>
        <div class="qty-stepper">
          <button onclick="stepQty(-1)">−</button>
          <input id="qty" value="1" readonly>
          <button onclick="stepQty(1)">+</button>
        </div>
        <button class="btn btn-outline" onclick="addToCart('{row['sku']}', {row['price_usdc']}, '{row['title']}')">Add to cart</button>
        <a class="btn btn-filled" href="/checkout?sku={row['sku']}">Buy it now</a>
        <details class="accordion"><summary>Description</summary><p>{row['description']}</p></details>
        <div class="trust-badge">🛡️ PDO protected · Authentic Serbian origin</div>
      </div>
    </main>"""
    return _HEAD + body + _FOOTER


@router.get("/checkout", response_class=HTMLResponse)
async def checkout_page(sku: str = "linden-honey-500g", conn=Depends(get_conn)) -> str:
    row = conn.execute("SELECT * FROM products WHERE sku=?", (sku,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="product not found")
    body = f"""
    <main class="checkout" data-sku="{row['sku']}" data-amount="{row['price_usdc']}">
      <section class="checkout-form">
        <h2>Contact</h2>
        <input class="field" placeholder="Email">
        <h2>Shipping address</h2>
        <input class="field" placeholder="Full name">
        <input class="field" placeholder="Address">
        <input class="field" placeholder="City">
        <h2>Payment</h2>
        <div class="solana-pay">
          <h3>Pay with USDC (Solana)</h3>
          <button id="solflare-btn" class="btn btn-filled" onclick="payWithSolflare()">Connect Solflare &amp; Pay</button>
          <p class="or">or scan to pay</p>
          <div id="solana-qr" class="qr"></div>
          <p id="pay-status" class="pay-status"></p>
        </div>
      </section>
      <aside class="order-summary">
        <h2>Order summary</h2>
        <div class="line"><span>{row['title']} ({row['variant']})</span><span>{row['price_rsd']:g} RSD</span></div>
        <div class="line total"><span>Total</span><span>{row['price_rsd']:g} RSD · ${row['price_usdc']:g} USDC</span></div>
        <p class="microcopy">Taxes and shipping calculated at checkout.</p>
        <p class="microcopy">~110 RSD = $1 USDC</p>
      </aside>
    </main>"""
    return _HEAD + body + _FOOTER
