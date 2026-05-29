# Launch — Mock Insurance Prototype (static, self-contained)

**Track: INSURANCE. No dependencies — start immediately, in parallel with any build phase (even before P0).** Pure static front-end: no backend, no devnet, no real payments. Everything canned/mocked.

## Step 0 — Brainstorm first (REQUIRED)

Invoke **`superpowers:brainstorming`** before building anything. Settle with the user:
- the screen list + navigation,
- the auto-playing "agent loop" script (the beat sheet below is a starting point),
- file format (single self-contained `index.html` vs. multiple files per surface),
- where it lives (recommend: a new folder in the repo so it's git-tracked and the real UI phases can reuse the markup — e.g. `mock-prototype/`; the user floated "outside the project" too — decide together),
- how faithfully to mirror the real target UIs.

Present the design, get approval, THEN build with the design skills. Do not skip the gate.

## What you're building & why

A fully static, dependency-free, **self-playing demo** that LOOKS like the finished product across all three surfaces, for: (1) **insurance** — guaranteed-to-play demo if the live build isn't finished on time; (2) **video recording** now; (3) **presentation** material. Bonus: it doubles as the **visual design target** for the real UI phases (P2 storefront, P4 ads-manager, P6 cockpit) — mirror the real markup so they can lift it.

It must open with `file://` (or `python -m http.server`), run offline, and be trivial to screen-record.

## Context — read these first (output of the planning chat that designed this)

In repo `/Users/kirillmadorin/Projects/hackathons/money_agent_hackathon/r3/meta_ads`:
- `docs/superpowers/specs/2026-05-29-creative-roulette-cleaned-design.md` — master design. **§4 describes the three surfaces in detail; §6 is the 90s demo arc + autonomy proofs.**
- `docs/superpowers/specs/2026-05-29-shared-contracts.md` — **§4 = the `emit_action` event schema. Drive the whole prototype from a canned log of these events (see recommendation below).** §4.1 storefront, §4.2 ads-manager, §4.3 cockpit panels.
- `docs/superpowers/plans/2026-05-29-phase-p2-shopify-storefront-plan.md` — Apitherapy catalog (real SKUs/prices), Dawn UI tells, storefront markup.
- `docs/superpowers/plans/2026-05-29-phase-p4-ads-manager-ui-plan.md` — exact Meta Ads Manager palette/labels/columns + ad-preview anatomy.
- `docs/superpowers/plans/2026-05-29-phase-p3-creative-crew-plan.md` — the ad-craft skill content (real hook formulas, persona×value-driver) → use it to write believable ad copy/headlines in the mock.
- `dashboard-prototype/index.html` — the existing 5-screen mockup (warm palette, Crimson Pro serif + IBM Plex). **Good starting point for the onboarding + cockpit/monitor screens.**

These docs were produced in a planning chat (committed at `137acb1` and `c219d47`). That chat holds the full reasoning behind every decision — if you need it, the user can paste that transcript.

## Design skills to use
- **Read and apply** `/Users/kirillmadorin/Projects/hackathons/money_agent_hackathon/claude-design-system-prompt` (explore the folder; apply its system prompt + any `polish-pass`/skill files).
- `document-skills:frontend-design` — for the production-quality static UI.
- `/design-html`, `/design-shotgun` (gstack) — to generate/finalize and to explore variants.
- `/browse` (gstack) — to open the result, screenshot each surface, and QA the auto-play.

## The surfaces to showcase (4 screens + the loop)

1. **Onboarding** — owner pastes `apitherapy.rs` + a USDC budget, hits Go; loader streams ✓ lines (read store · 4 SKUs · inferred audience · drafted plan). (Reuse the existing prototype's onboard screen.)
2. **Shopify storefront** (`:8002` look) — Dawn-skinned Apitherapy honey shop: announcement bar, header w/ cart bubble, hero, 4-up product grid (real SKUs: Propolis Tincture 30%, Bee Pollen 1000g, Bee Bread 10g, Linden Honey 500g/1000g), PDP with "Add to cart" + "Buy it now", and a **mock checkout** with a Solflare-connect button + Solana Pay QR that fakes a successful USDC purchase.
3. **Meta Ads Manager mimic** (`:8000/manager` look) — recognizably Facebook: account selector `Apitherapy (act_…)`, Campaigns/Ad sets/Ads tabs, Off/On toggles, Delivery status dots (🟢 Active/Learning, 🔴 Rejected, ⚪ Off), metric columns (Results · Reach · Impressions · Cost per result · Amount spent · Purchase ROAS), and clickable **ad preview cards** showing the AI creatives.
4. **Agent cockpit / Monitor** (`:8501` look) — wallet ticker (drops on image-spend + topup, **rises on the purchase**), creative-crew panel (Strategist/Creator/Editor status), current-thought ticker (type-on), ad grid with KILL/SCALE/REGEN/ROTATE badges, decision log, and a final **profit card** (spent $X · earned $Y · surplus $Z returned).

## The self-playing loop (canned beat sheet — refine in brainstorming)

A "director" replays a scripted timeline with play / pause / step / speed controls so the user can narrate:
1. Read store → infer audience → plan.
2. Crew generates N variants: Strategist hook → Creator image (wallet drops ~$0.039 each) → Editor QA, **rejects 1 weak**.
3. Ship approved ads to Meta → ad-account topup (wallet drops). Ads appear "In review" → "Active".
4. Sim days play: one ad **Meta-rejected** → agent reads feedback → **regenerates**; one **loser** (low hook/hold-rate) → **KILL**; one **winner** (high ROAS) → **SCALE**.
5. **Customer buys honey** (Solflare/QR mock) → wallet **rises**; agent's next poll attributes the order to the winning ad and scales it.
6. Run ends → profit card + surplus-return.

Map these beats onto the **§4 `emit_action` event schema** so the cockpit renders them exactly as the real agent would.

## Strong recommendations
- **Drive everything from a canned event log shaped like shared-contracts §4.** Same render logic the real cockpit (P6) uses → honest "this is the real data the agent emits," and the JS is reusable. Ship the log as a JS array or a `.json` the page fetches.
- **Self-contained, zero external deps** (inline or vendored CSS/JS; no CDN required to run offline). QR can be a static image; Solflare popup can be a faked modal.
- Reuse the Apitherapy palette, real SKUs/prices, and plausible AI-creative images (placeholder or pre-generated honey-ad images in an assets folder).
- **Mirror the real target markup** (P2/P4/P6) so those phases can lift it.

## Deliverable
Static prototype files + a short `README.md`: how to open it, how to drive the loop, and how to screen-record the 90s arc. Confirm with `/browse` that each surface renders and the loop auto-plays clean. Commit on a branch (e.g. `feat/mock-prototype`) and open a PR or merge per the user's preference.
