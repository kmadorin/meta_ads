// P4 Ads Manager UI
const state = { level: "campaigns", campaignId: null, adsetId: null, openAdId: null, data: null };

const HEADERS = ["Off/On", "Name", "Delivery", "Results", "Reach", "Impressions",
  "Cost per result", "Amount spent", "Purchase ROAS"];
const NUMCOLS = new Set([3, 4, 5, 6, 7, 8]);

// Delivery dot classes the server emits via delivery.dot_class (see dtu/routes/manager.py _DELIVERY).
const DOT_CLASSES = ["dot--active", "dot--learning", "dot--review", "dot--rejected", "dot--off"];

// Snapshot strings (names, creative copy) are interpolated into innerHTML — escape them so a
// stray "<" or quote in a creative can't break the table or inject markup mid-demo.
function esc(s) {
  return String(s == null ? "" : s)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
}

// Only allow http(s)/relative image URLs into src="" attributes.
function safeUrl(u) {
  if (!u) return "";
  return /^(https?:|\/)/i.test(u) ? esc(u) : "";
}

function el(tag, cls, html) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (html != null) e.innerHTML = html;
  return e;
}

async function poll() {
  try {
    const r = await fetch("/manager/api/snapshot");
    state.data = await r.json();
    render();
  } catch (e) { /* keep last render on transient error */ }
}

function setTab(level) {
  state.level = level;
  document.querySelectorAll(".tab").forEach(t =>
    t.classList.toggle("active", t.dataset.level === level));
  render();
}

function renderCrumbs() {
  const c = document.getElementById("crumbs");
  c.innerHTML = "";
  const d = state.data;
  if (state.campaignId) {
    const camp = (d.campaigns || []).find(x => x.id === state.campaignId);
    const chip = el("span", "chip", "Campaign: " + esc(camp ? camp.name : state.campaignId) + " ×");
    chip.onclick = () => { state.campaignId = null; state.adsetId = null; render(); };
    c.appendChild(chip);
  }
  if (state.adsetId) {
    const a = (d.adsets || []).find(x => x.id === state.adsetId);
    const chip = el("span", "chip", "Ad set: " + esc(a ? a.name : state.adsetId) + " ×");
    chip.onclick = () => { state.adsetId = null; render(); };
    c.appendChild(chip);
  }
}

function renderHead() {
  const tr = document.getElementById("thead");
  tr.innerHTML = "";
  HEADERS.forEach((h, i) => {
    const th = el("th", NUMCOLS.has(i) ? "num" : null, h);
    tr.appendChild(th);
  });
}

function metricCells(m) {
  return [
    `<div>${m.results}</div><div class="sub">Purchases</div>`,
    m.reach.toLocaleString(),
    m.impressions.toLocaleString(),
    m.cost_per_result,
    m.amount_spent,
    m.roas,
  ];
}

function deliveryCell(delivery) {
  return `<span class="delivery"><span class="status-dot ${delivery.dot_class}"></span>${delivery.label}</span>`;
}

function row(name, delivery, metrics, on, onClick, thumb) {
  const tr = el("tr");
  tr.appendChild(el("td", null, `<span class="toggle ${on ? "on" : ""}"></span>`));
  const safeThumb = safeUrl(thumb);
  const img = safeThumb ? `<img class="thumb" src="${safeThumb}" alt="">` : `<span class="thumb"></span>`;
  const dot = delivery ? `<span class="status-dot ${delivery.dot_class}"></span>` : "";
  tr.appendChild(el("td", null, `<div class="namecell">${img}<span>${dot}${esc(name)}</span></div>`));
  tr.appendChild(el("td", null, delivery ? deliveryCell(delivery) : "—"));
  metricCells(metrics).forEach(cell => tr.appendChild(el("td", "num", cell)));
  if (onClick) tr.onclick = onClick;
  return tr;
}

function zeroMetrics() {
  return { results: 0, reach: 0, impressions: 0, cost_per_result: "—", amount_spent: "$0.00", roas: "0.00" };
}

function aggMetrics(ads) {
  const m = zeroMetrics();
  let spend = 0, results = 0, impressions = 0, reach = 0, roasSum = 0;
  ads.forEach(a => {
    results += a.metrics.results; impressions += a.metrics.impressions;
    reach += a.metrics.reach; spend += parseFloat(a.metrics.amount_spent.replace("$", "")) || 0;
    roasSum += parseFloat(a.metrics.roas) || 0;
  });
  m.results = results; m.impressions = impressions; m.reach = reach;
  m.amount_spent = "$" + spend.toFixed(2);
  m.cost_per_result = results ? "$" + (spend / results).toFixed(2) : "—";
  m.roas = ads.length ? (roasSum / ads.length).toFixed(2) : "0.00";
  return m;
}

function render() {
  if (!state.data) return;
  const d = state.data;
  document.getElementById("acct-id").textContent = "(" + d.account.id + ")";
  renderHead();
  renderCrumbs();
  const tbody = document.getElementById("tbody");
  tbody.innerHTML = "";
  document.getElementById("preview").classList.remove("show");

  if (state.level === "campaigns") {
    (d.campaigns || []).forEach(c => {
      const ads = (d.ads || []).filter(a => a.campaign_id === c.id);
      const tr = row(c.name, null, aggMetrics(ads), c.status === "ACTIVE", () => {
        state.campaignId = c.id; setTab("adsets");
      });
      tbody.appendChild(tr);
    });
  } else if (state.level === "adsets") {
    (d.adsets || []).filter(a => !state.campaignId || a.campaign_id === state.campaignId)
      .forEach(s => {
        const ads = (d.ads || []).filter(a => a.adset_id === s.id);
        const tr = row(s.name, null, aggMetrics(ads), s.status === "ACTIVE", () => {
          state.adsetId = s.id; setTab("ads");
        });
        tbody.appendChild(tr);
      });
  } else {
    (d.ads || []).filter(a =>
      (!state.campaignId || a.campaign_id === state.campaignId) &&
      (!state.adsetId || a.adset_id === state.adsetId))
      .forEach(a => {
        const on = a.status === "ACTIVE";
        const tr = row(a.name, a.delivery, a.metrics, on,
          () => showPreview(a), a.creative.image_url);
        tbody.appendChild(tr);
      });
  }
}

function showPreview(ad) {
  state.openAdId = ad.id;
  const c = ad.creative;
  const p = document.getElementById("preview");
  const safeImg = safeUrl(c.image_url);
  const img = safeImg ? `<img class="pv-img" src="${safeImg}" alt="">` : `<div class="pv-img"></div>`;
  p.innerHTML = `
    <div class="pv-head">
      <span class="pv-avatar"></span>
      <span><div class="pv-page">${esc(c.page_name)}</div><div class="pv-spon">Sponsored</div></span>
    </div>
    <div class="pv-text">${esc(c.primary_text)}</div>
    ${img}
    <div class="pv-link">
      <span class="pv-headline">${esc(c.headline)}</span>
      <button class="pv-cta">${esc(c.cta || "Shop Now")}</button>
    </div>
    <div class="pv-foot"><span>Like</span><span>Comment</span><span>Share</span></div>`;
  p.classList.add("show");
}

document.querySelectorAll(".tab").forEach(t =>
  t.addEventListener("click", () => setTab(t.dataset.level)));

poll();
setInterval(poll, 1500);
