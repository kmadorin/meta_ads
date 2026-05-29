# Creative Roulette — UI prototype

Single-file HTML/CSS/JS demo of a 5-screen autonomous-ads flow for Shopify store owners.

## Run

```bash
cd meta_ads/dashboard-prototype
python3 -m http.server 8766
# open http://localhost:8766/
```

Must serve over HTTP, not `file://` — the QR-code library is blocked by Chrome ORB on file origins.

## Demo flow (~75s recording)

1. **Onboard.** Paste a URL ending in `.com` (or click "Try with a demo store" to autofill `zenwick.com`). Watch 5 console lines stream in, then click **Connect Facebook Ads**.
2. **Plan & Pay.** Toggle products to exclude, drag daily budget slider, change run length. Scroll to the dual Solana Pay QRs. Click **Demo: I've paid — show creatives**.
3. **Creative review.** Reject any of the 6 ads, regenerate, approve at least one, then **Continue with N ads**.
4. **Live monitor.** Watch the dashboard — winners, tiring ads, activity feed, blocked-policy entry. Click **Pause agent → End campaign**.
5. **Done.** Summary card with ROAS, spend, decision count.

## Keyboard

- `→` / `←` step screens (skipped when an input has focus)
- Type in URL field then `Enter` submits

## What's mocked

| Thing | Reality |
|---|---|
| Shopify scrape | Hardcoded `STORE` + `PRODUCTS` array |
| Facebook OAuth | 1.2s spinner, success toast |
| Solana Pay confirmation | "Demo: I've paid" button advances state |
| Agent monitor | Static data — does not tick |
| Wallet address | Demo string from `ml-intern` reference |

The Solana Pay URI in the left QR is a real, scannable `solana:` URI but funds go to a demo wallet on devnet.

## Files

- `index.html` — single-file prototype
- `index.v1.html` — backup of the previous 7-step wizard
- `ad1.png` … `ad6.png` — product images (Gemini-generated)
- `_t*.png`, `_s*.png` — task screenshots from chrome-devtools verification
- `README.md` — this file

## Specs

- Spec: `meta_ads/docs/superpowers/specs/2026-05-15-light-onboarding-redesign.md`
- Plan: `meta_ads/docs/superpowers/plans/2026-05-15-light-onboarding-redesign.md`
