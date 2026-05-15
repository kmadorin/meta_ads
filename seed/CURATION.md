# Seed curation runbook (AT-EVENT)

Hackathon rule: assets must be curated live. Pre-saved files disqualify the
submission.

This runbook replaces the 25 scaffolded placeholder rows in
`seed/seed_ads.json` with real Meta Ad Library captures while preserving the
30-entry shape required by `SHARED_CONTRACTS` Section 7 and the Bundle 9 errata.

## Browser bookmarks

Open these before starting:

- https://www.facebook.com/ads/library/?active_status=active&ad_type=all&country=US&q=candle
- https://www.facebook.com/ads/library/?active_status=active&ad_type=all&country=US&q=soy%20candle
- https://www.facebook.com/ads/library/?active_status=active&ad_type=all&country=US&q=hotel%20candle
- https://www.facebook.com/ads/library/?active_status=active&ad_type=all&country=US&q=hand%20poured%20candle

## Per-entry procedure

Work slots `seed_006` through `seed_030` in order. Budget about 45 seconds per
slot.

1. In Meta Ad Library, find a candle ad whose copy and image clearly match one
   of the approved hook categories:
   `FOMO`, `social-proof`, `save-time`, `premium`, `transformation`,
   `problem-aware`, `problem-unaware`.
2. Open the ad details view and copy the advertiser page name into
   `page_name`.
3. Copy the visible ad body text exactly into `body_text`.
4. Copy the Ad Library permalink into `source_url`, replacing the matching
   `PLACEHOLDER_NNN` token.
5. Save the primary image to `seed/images/seed_NNN.jpg`, where `NNN` matches
   the row you are replacing.
6. Set `hook_category` from the approved enum list above.
7. Set `visual_style` from the approved enum list:
   `flat-lay`, `lifestyle`, `before-after`, `UGC-style`, `animation`.
8. Leave `approx_ctr` and `approx_roas` unchanged unless the team explicitly
   decides to rebalance the stylized priors across all 30 entries.
9. Keep the first five worked rows (`seed_001` through `seed_005`) intact.
   Only replace the 25 scaffolded placeholder entries.

## JSON edit pattern

Use this shape for every edited row:

```json
{
  "id": "seed_00N",
  "page_name": "Brand name from Ad Library",
  "body_text": "Exact ad copy from the live capture.",
  "hook_category": "social-proof",
  "visual_style": "UGC-style",
  "image_path": "seed/images/seed_00N.jpg",
  "approx_ctr": 2.4,
  "approx_roas": 3.1,
  "source_url": "https://www.facebook.com/ads/library/?id=REAL_ID"
}
```

## Verification

After each batch of 5 replacements:

```bash
pytest tests/test_seed_schema.py -v
ls seed/images/seed_*.jpg | wc -l
```

Expected:

- `pytest` stays green.
- The image count increases as placeholder rows are replaced.

Final verification before demo handoff:

```bash
curl -s -X POST http://localhost:8000/sim/seed \
  -H 'Content-Type: application/json' \
  -d '{"path":"./seed/seed_ads.json"}'
```

Expected response:

```json
{"loaded": 30}
```

Optional peek check if the local stack is already running:

```bash
curl -s 'http://localhost:8000/seed/peek?n=5&hook=transformation'
```
