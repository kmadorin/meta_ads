// shopify_dtu/static/storefront.js
const cart = [];

function renderCart() {
  document.getElementById('cart-count').textContent = cart.reduce((n, i) => n + i.qty, 0);
  const box = document.getElementById('cart-items');
  if (box) {
    box.innerHTML = cart.map(i => `<div class="line"><span>${i.title} ×${i.qty}</span><span>$${(i.usdc * i.qty).toFixed(2)}</span></div>`).join('') || '<p>Your cart is empty.</p>';
  }
  const co = document.getElementById('cart-checkout');
  if (co && cart.length) co.href = '/checkout?sku=' + cart[cart.length - 1].sku;
}

function addToCart(sku, usdc, title) {
  const qtyEl = document.getElementById('qty');
  const qty = qtyEl ? parseInt(qtyEl.value, 10) : 1;
  const existing = cart.find(i => i.sku === sku);
  if (existing) existing.qty += qty; else cart.push({ sku, usdc, title, qty });
  renderCart();
  openCart();
}

function stepQty(delta) {
  const el = document.getElementById('qty');
  el.value = Math.max(1, parseInt(el.value, 10) + delta);
}

function openCart() {
  document.getElementById('cart-drawer').classList.add('open');
  document.getElementById('cart-overlay').classList.add('open');
}
function closeCart() {
  document.getElementById('cart-drawer').classList.remove('open');
  document.getElementById('cart-overlay').classList.remove('open');
}

// ---- Checkout / Solana payment ----
let checkoutRef = null;
let pollTimer = null;

async function startCheckout() {
  const main = document.querySelector('.checkout');
  if (!main) return;
  const sku = main.dataset.sku;
  const resp = await fetch('/storefront/checkout', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ sku, click_id: localStorage.getItem('click_id') || null }),
  });
  const data = await resp.json();
  checkoutRef = data.reference_pubkey;
  // Render QR for the solana: URI via a public QR image endpoint.
  const qr = document.getElementById('solana-qr');
  const img = document.createElement('img');
  img.src = 'https://api.qrserver.com/v1/create-qr-code/?size=200x200&data=' + encodeURIComponent(data.solana_pay_uri);
  img.alt = 'Solana Pay QR';
  qr.innerHTML = '';
  qr.appendChild(img);
  qr.dataset.uri = data.solana_pay_uri;
  qr.dataset.recipient = data.recipient_address;
  qr.dataset.amount = data.amount_usdc;
  qr.dataset.mint = data.mint;
  pollStatus();
}

async function pollStatus() {
  if (!checkoutRef) return;
  pollTimer = setInterval(async () => {
    const r = await fetch(`/storefront/checkout/${checkoutRef}/status`);
    const s = await r.json();
    if (s.paid) {
      clearInterval(pollTimer);
      document.getElementById('pay-status').textContent = '✅ Paid · order ' + s.order_id + ' · tx ' + (s.tx_sig || '').slice(0, 12) + '…';
    }
  }, 2500);
}

async function payWithSolflare() {
  const status = document.getElementById('pay-status');
  if (!window.solflare) {
    status.textContent = 'Solflare wallet not detected. Scan the QR instead.';
    return;
  }
  try {
    await window.solflare.connect();
    const qr = document.getElementById('solana-qr');
    // Build a devnet USDC SPL transfer to recipient. The dapp constructs the
    // transaction with @solana/web3.js + @solana/spl-token (loaded on the page
    // at demo time); here we delegate to a helper the demo page injects.
    const sig = await window.__buildAndSignUsdcTransfer({
      recipient: qr.dataset.recipient,
      amount: parseFloat(qr.dataset.amount),
      mint: qr.dataset.mint,
      reference: checkoutRef,
    });
    await fetch(`/storefront/checkout/${checkoutRef}/submit_tx`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ tx_sig: sig }),
    });
    status.textContent = '✅ Signed · confirming on devnet…';
  } catch (e) {
    status.textContent = 'Payment cancelled: ' + e.message;
  }
}

// Capture ad attribution click_id from the landing URL.
(function captureClick() {
  const p = new URLSearchParams(location.search);
  if (p.get('click_id')) localStorage.setItem('click_id', p.get('click_id'));
})();

document.addEventListener('DOMContentLoaded', () => {
  renderCart();
  if (document.querySelector('.checkout')) startCheckout();
});
