// shared/timeline.js — single source of truth for all three surfaces.
// Part 1: static data (catalog, creatives, sim config).
// Part 2: the canned emit_action event log (window.TIMELINE), same shape the real cockpit consumes.

window.SIM = {
  store: "Yummi Candles",
  domain: "yummicandles.com",
  ad_account: "act_4417026318",
  durationSec: 90,
  startBalanceUsdc: 20.00,
  currency: "USDC",
};

// Storefront catalog (USD ~1:1 USDC). Live-demo SKU is the cheap one.
window.CATALOG = [
  { sku: "SLIM-PILLAR-12", title: "Slim Pillar Candles — Set of 12", price_usdc: 39.00,
    image: "assets/products/p-01.jpg", category: "Pillar Candles",
    description: "Twelve slim pillar candles in 45 colors. Long burn, soft flicker — the centerpiece for weddings and galas." },
  { sku: "GOLD-LANTERN", title: "Gold Lantern Set", price_usdc: 58.00,
    image: "assets/products/p-02.jpg", category: "Lanterns",
    description: "Intricate gold lanterns that turn any tablescape into an event." },
  { sku: "BLACK-LANTERN", title: "Black Lantern Set", price_usdc: 54.00,
    image: "assets/products/p-03.jpg", category: "Lanterns",
    description: "Matte black lanterns for modern, dramatic receptions." },
  { sku: "TAPER-CANDLE", title: "Taper Candles — Box of 24", price_usdc: 3.00,
    image: "assets/products/p-04.jpg", category: "Taper Candles",
    description: "Classic dripless tapers. The live-demo favorite." },  // ← stage SKU (~$3)
];

// Ad creatives the crew "generates". ad_id is the join key across surfaces.
// destiny drives the demo beats. One is editor-rejected; one is meta-rejected→regenerated.
window.CREATIVES = {
  "ad_1001": { ad_id:"ad_1001", creative_id:"cr_01", image:"assets/ads/ad-01.jpg",
    headline:"Your Reception, Reimagined", cta:"Shop Now",
    primary_text:"Event planners are quietly switching to this. 45 colors, one unforgettable glow. ✨",
    persona:"Wedding planner", value_driver:"occasion", qa_score:9, approved:true, destiny:"WINNER" },
  "ad_1002": { ad_id:"ad_1002", creative_id:"cr_02", image:"assets/ads/ad-02.jpg",
    headline:"The Tablescape Secret", cta:"Shop Now",
    primary_text:"Hosts keep getting asked where the candles are from. Here's the answer. 🔥",
    persona:"Luxe host", value_driver:"identity", qa_score:8, approved:true, destiny:"STEADY" },
  "ad_1003": { ad_id:"ad_1003", creative_id:"cr_03", image:"assets/ads/ad-03.jpg",
    headline:"Buy Candles Now!!!", cta:"Shop Now",
    primary_text:"Best candles. Great price. Buy today!!!",
    persona:"(generic)", value_driver:"price", qa_score:4, approved:false, destiny:"REJECT_EDITOR",
    reject_reason:"Hook reveals product in second 1; no curiosity gap; salesy. Score 4/10 — below ship gate." },
  "ad_1004": { ad_id:"ad_1004", creative_id:"cr_04", image:"assets/ads/ad-04.jpg",
    headline:"Galas Don't Glow Themselves", cta:"Shop Now",
    primary_text:"The difference between a nice event and an unforgettable one is the lighting. 🕯️",
    persona:"Event decorator", value_driver:"outcome", qa_score:8, approved:true, destiny:"LOSER" },
  "ad_1005": { ad_id:"ad_1005", creative_id:"cr_05", image:"assets/ads/ad-05.jpg",
    headline:"Sponsored by Every Wedding Board on Pinterest", cta:"Shop Now",
    primary_text:"You've seen these. Now you can have them. Lighting up real weddings nationwide.",
    persona:"Bride-to-be", value_driver:"identity", qa_score:7, approved:true, destiny:"REJECT_META",
    reject_reason:"" },
  // Regenerated replacement for the Meta-rejected ad_1005:
  "ad_1006": { ad_id:"ad_1006", creative_id:"cr_06", image:"assets/ads/ad-06.jpg",
    headline:"The Glow Every Wedding Is Copying", cta:"Shop Now",
    primary_text:"Soft, flickering, photogenic. The candles real planners reach for first. 🕯️",
    persona:"Bride-to-be", value_driver:"identity", qa_score:9, approved:true, destiny:"WINNER_2" },
};

// ── Part 2: the canned emit_action event log (ordered by ts). One source of truth. ──
// Wallet math (fixed, consistent): start $20.00; image gen 6×$0.039=$0.234; ad topup $8.00;
// revenue $42.00 across orders; profit card spent ≈ $8.23, earned $42.00, surplus $33.77.
const C = window.CREATIVES;
window.TIMELINE = [
  { ts:0.5, agent:"ads-manager", action:"read_brand",
    thought:"Reading yummicandles.com — pulling products and inferring who buys them.",
    tool_call:"read_store", args:{url:"yummicandles.com"},
    result:{products:4, audience:"Wedding & event planners, luxe hosts (US, 25–55)"},
    cost_usdc:0, revenue_usdc:0, tx_sig:null, asset_preview:null },
  { ts:2.5, agent:"ads-manager", action:"plan",
    thought:"Objective: Sales. I'll test 5 angles across persona × value-driver and let data pick winners.",
    tool_call:"plan_campaign", args:{},
    result:{objective:"Sales", budget_usdc:20.00, n_variants:5},
    cost_usdc:0, revenue_usdc:0, tx_sig:null, asset_preview:null },

  // ── Creative crew: 5 variants, Editor rejects 1 weak (ad_1003) ──
  { ts:5,  agent:"strategist", action:"creative_generated",
    thought:"Wedding planners, occasion driver. Curiosity-gap hook, no product reveal in sec 1.",
    tool_call:"generate_image", args:{persona:"Wedding planner"},
    result:{ad:C.ad_1001}, cost_usdc:0.039, revenue_usdc:0, tx_sig:"sim_img_01", asset_preview:C.ad_1001.image },
  { ts:8,  agent:"creator", action:"creative_generated",
    thought:"Luxe-host identity angle. Bright, elevated UGC look.",
    tool_call:"generate_image", args:{persona:"Luxe host"},
    result:{ad:C.ad_1002}, cost_usdc:0.039, revenue_usdc:0, tx_sig:"sim_img_02", asset_preview:C.ad_1002.image },
  { ts:11, agent:"editor", action:"creative_rejected",
    thought:"This one reveals the product in second 1 and reads salesy. 4/10 — below the ship gate. Reject.",
    tool_call:"qa_score", args:{ad_id:"ad_1003"},
    result:{ad:C.ad_1003}, cost_usdc:0.039, revenue_usdc:0, tx_sig:"sim_img_03", asset_preview:C.ad_1003.image },
  { ts:13, agent:"creator", action:"creative_generated",
    thought:"Outcome driver — 'nice vs unforgettable'. Distinct opening visual.",
    tool_call:"generate_image", args:{persona:"Event decorator"},
    result:{ad:C.ad_1004}, cost_usdc:0.039, revenue_usdc:0, tx_sig:"sim_img_04", asset_preview:C.ad_1004.image },
  { ts:15, agent:"creator", action:"creative_generated",
    thought:"Bride-to-be identity angle.",
    tool_call:"generate_image", args:{persona:"Bride-to-be"},
    result:{ad:C.ad_1005}, cost_usdc:0.039, revenue_usdc:0, tx_sig:"sim_img_05", asset_preview:C.ad_1005.image },

  // ── Ship the 4 approved ads + ad-account topup ──
  { ts:18, agent:"ads-manager", action:"topup",
    thought:"Funding the Meta ad account so the approved ads can run.",
    tool_call:"topup_ad_account", args:{amount_usdc:8.00},
    result:{account:window.SIM.ad_account}, cost_usdc:8.00, revenue_usdc:0, tx_sig:"5xTopUp…9aQ", asset_preview:null },
  { ts:20, agent:"ads-manager", action:"shipped",
    thought:"Shipping ad_1001, ad_1002, ad_1004, ad_1005 to Meta. Status: In review.",
    tool_call:"create_ads", args:{},
    result:{campaign:"Yummi — Sales — Q2", ad_ids:["ad_1001","ad_1002","ad_1004","ad_1005"]},
    cost_usdc:0, revenue_usdc:0, tx_sig:null, asset_preview:null },

  // ── Sim day 1: ads go Active/Learning, ad_1005 rejected by Meta ──
  { ts:26, agent:"ads-manager", action:"sim_advanced",
    thought:"Day 1. Ads cleared review and entered the learning phase.",
    tool_call:"read_insights", args:{}, result:{ day:1, insights:[
      {ad_id:"ad_1001", status:"Learning", results:2,  reach:1800, impressions:2400, cpr_usdc:1.10, spend_usdc:2.20, roas:1.4, hook_rate:0.31, hold_rate:0.22},
      {ad_id:"ad_1002", status:"Learning", results:1,  reach:1600, impressions:2100, cpr_usdc:1.80, spend_usdc:1.80, roas:0.9, hook_rate:0.24, hold_rate:0.18},
      {ad_id:"ad_1004", status:"Learning", results:0,  reach:1500, impressions:2000, cpr_usdc:0.00, spend_usdc:1.60, roas:0.0, hook_rate:0.12, hold_rate:0.09},
      {ad_id:"ad_1005", status:"Rejected", results:0,  reach:0,    impressions:0,    cpr_usdc:0.00, spend_usdc:0.00, roas:0.0, hook_rate:0.0,  hold_rate:0.0}
    ]}, cost_usdc:0, revenue_usdc:0, tx_sig:null, asset_preview:null },

  // ── Meta rejected ad_1005 → read feedback → regenerate as ad_1006 ──
  { ts:32, agent:"ads-manager", action:"regenerated",
    thought:"Meta rejected ad_1005: 'Unsubstantiated claim (\"every wedding board\")'. Rewriting the hook to drop the claim and regenerating.",
    tool_call:"generate_image", args:{ad_id:"ad_1005"},
    result:{ ad:C.ad_1006, fix_hint:"Remove unverifiable 'every wedding board' claim; keep identity angle." },
    cost_usdc:0.039, revenue_usdc:0, tx_sig:"sim_img_06", asset_preview:C.ad_1006.image },
  { ts:35, agent:"ads-manager", action:"shipped",
    thought:"Re-shipping the fixed creative as ad_1006.",
    tool_call:"create_ads", args:{}, result:{campaign:"Yummi — Sales — Q2", ad_ids:["ad_1006"]},
    cost_usdc:0, revenue_usdc:0, tx_sig:null, asset_preview:null },

  // ── Sim day 2: a clear loser emerges ──
  { ts:42, agent:"ads-manager", action:"sim_advanced",
    thought:"Day 2. ad_1004's hook-rate is dead (0.10) — not the funnel, the creative. Volume's job is to find this fast.",
    tool_call:"read_insights", args:{}, result:{ day:2, insights:[
      {ad_id:"ad_1001", status:"Active",  results:9,  reach:7200, impressions:9800,  cpr_usdc:0.70, spend_usdc:6.30, roas:3.1, hook_rate:0.41, hold_rate:0.33},
      {ad_id:"ad_1002", status:"Active",  results:5,  reach:6100, impressions:8200,  cpr_usdc:1.10, spend_usdc:5.50, roas:1.7, hook_rate:0.29, hold_rate:0.21},
      {ad_id:"ad_1004", status:"Active",  results:1,  reach:5400, impressions:7600,  cpr_usdc:4.20, spend_usdc:4.20, roas:0.3, hook_rate:0.10, hold_rate:0.07},
      {ad_id:"ad_1006", status:"Learning",results:3,  reach:2200, impressions:2900,  cpr_usdc:0.90, spend_usdc:2.70, roas:2.0, hook_rate:0.36, hold_rate:0.28}
    ]}, cost_usdc:0, revenue_usdc:0, tx_sig:null, asset_preview:null },
  { ts:46, agent:"ads-manager", action:"killed",
    thought:"Killing ad_1004. Hook-rate 0.10 after the learning window — no signal. Losers are cheap learning; cut it.",
    tool_call:"pause_ad", args:{ad_id:"ad_1004"}, result:{reason:"hook_rate 0.10 < 0.15 floor after learning"},
    cost_usdc:0, revenue_usdc:0, tx_sig:null, asset_preview:C.ad_1004.image },

  // ── Sim day 3: a winner, then scale ──
  { ts:54, agent:"ads-manager", action:"sim_advanced",
    thought:"Day 3. ad_1001 is the rare winner — ROAS 4.3, healthy hold-rate. This is what volume buys: a hit to scale.",
    tool_call:"read_insights", args:{}, result:{ day:3, insights:[
      {ad_id:"ad_1001", status:"Active", results:21, reach:14800, impressions:19500, cpr_usdc:0.52, spend_usdc:10.9, roas:4.3, hook_rate:0.44, hold_rate:0.36},
      {ad_id:"ad_1002", status:"Active", results:8,  reach:9200,  impressions:12100, cpr_usdc:1.00, spend_usdc:8.00, roas:1.9, hook_rate:0.30, hold_rate:0.22},
      {ad_id:"ad_1006", status:"Active", results:11, reach:7600,  impressions:9900,  cpr_usdc:0.70, spend_usdc:7.70, roas:3.0, hook_rate:0.38, hold_rate:0.30}
    ]}, cost_usdc:0, revenue_usdc:0, tx_sig:null, asset_preview:null },
  { ts:58, agent:"ads-manager", action:"scaled",
    thought:"Scaling ad_1001 — doubling its budget. High ROAS + healthy hold-rate on a steady ad.",
    tool_call:"update_budget", args:{ad_id:"ad_1001"}, result:{reason:"ROAS 4.3, hold_rate 0.36 — ×2 budget"},
    cost_usdc:0, revenue_usdc:0, tx_sig:null, asset_preview:C.ad_1001.image },

  // ── Live customer purchase → wallet rises → attribute → scale again ──
  { ts:64, agent:"ads-manager", action:"order_seen",
    thought:"A real order just landed on-chain — a Taper Candles box. Attributing it to the top ad, ad_1001.",
    tool_call:"poll_orders", args:{}, result:{order_id:"#1042", ad_id:"ad_1001", sku:"TAPER-CANDLE"},
    cost_usdc:0, revenue_usdc:3.00, tx_sig:"4QbuyTaper…7kP", asset_preview:null },
  { ts:70, agent:"ads-manager", action:"sim_advanced",
    thought:"Day 4. Orders compounding on the winner. ad_1002 fatiguing — hold-rate slipping.",
    tool_call:"read_insights", args:{}, result:{ day:4, insights:[
      {ad_id:"ad_1001", status:"Active", results:34, reach:24000, impressions:31000, cpr_usdc:0.46, spend_usdc:15.6, roas:4.6, hook_rate:0.45, hold_rate:0.37},
      {ad_id:"ad_1002", status:"Active", results:9,  reach:12800, impressions:17000, cpr_usdc:1.30, spend_usdc:11.7, roas:1.3, hook_rate:0.22, hold_rate:0.14},
      {ad_id:"ad_1006", status:"Active", results:16, reach:11200, impressions:14500, cpr_usdc:0.64, spend_usdc:10.2, roas:3.3, hook_rate:0.37, hold_rate:0.29}
    ]}, cost_usdc:0, revenue_usdc:39.00, tx_sig:null, asset_preview:null },
  { ts:74, agent:"ads-manager", action:"rotated",
    thought:"Rotating ad_1002 — hold-rate decayed from 0.22 to 0.14. Fatigue, not failure. Refreshing from the winning angle.",
    tool_call:"rotate_creative", args:{ad_id:"ad_1002"}, result:{reason:"hold_rate decay 0.22→0.14 (fatigue)"},
    cost_usdc:0, revenue_usdc:0, tx_sig:null, asset_preview:C.ad_1002.image },

  // ── Run end: profit + surplus return ──
  { ts:84, agent:"ads-manager", action:"run_complete",
    thought:"Run complete. Spent $8.23 on images + ad budget. Earned $42.00 in candle sales. The machine found a winner and scaled it.",
    tool_call:"report", args:{}, result:{spent_usdc:8.23, earned_usdc:42.00, surplus_usdc:33.77},
    cost_usdc:0, revenue_usdc:0, tx_sig:null, asset_preview:null },
  { ts:88, agent:"ads-manager", action:"surplus_returned",
    thought:"Returning the $33.77 surplus to the owner's wallet. On-chain.",
    tool_call:"pay_send", args:{}, result:{to:"owner-pocket"},
    cost_usdc:33.77, revenue_usdc:0, tx_sig:"5SurpLus…2zR", asset_preview:null },
];
