# Creative Roulette — 90-second demo script

Read aloud as a single narrative. Pauses are intentional — they let the
dashboard catch up to the on-chain TX. Recovery cues in the right column
trigger only if the live run stalls.

| #  | T+ (mm:ss) | Duration | Beat | Narration (verbatim) | Screen | Recovery |
|----|------------|----------|------|----------------------|--------|----------|
| 1  | 00:00      | 8s       | Cold open | "Creative Roulette. One brief, one wallet, five sim-days of Meta ads — autonomous, on-chain, policy-gated." | Terminal: `bash agent/run.sh` poised; dashboard open at :8501 | If terminal hung: kill + restart from snapshot |
| 2  | 00:08      | 7s       | Brief paste | "Brief: ZenWick Candles, $50 USDC/day, five days, premium audience. Paste, enter." | Paste `agent/brief.example.json` into agent | Pre-pasted in scratchpad as fallback |
| 3  | 00:15      | 8s       | Research | "Agent queries the seed corpus — 30 hand-curated candle ads from Meta Ad Library." | Dashboard: seed peek log line scrolls | Skip narration, point at log |
| 4  | 00:23      | 10s      | Hook gen + top-up | "Five hooks generated. First on-chain TX: top-up the ad account, signed under the OWS policy." | Dashboard wallet gauge ticks; TX feed lights row 1 | If wallet doesn't tick: read TX from Surfpool Studio :18488 |
| 5  | 00:33      | 12s      | Image gen × 5 | "Five image generations. Each gen is a paid call — x402 challenge, Solana settle, image returned." | TX feed adds 5 rows; cache flags visible | If image proxy slow: pre-warmed cache hit |
| 6  | 00:45      | 7s       | Ship ads | "Pipeboard MCP — production-grade Meta tools — ships five ads against the DTU. One env var flips this to real Meta." | Ad cards appear in PENDING_REVIEW | If MCP stalls: agent has Bash fallback path |
| 7  | 00:52      | 10s      | Review + reject | "Ad review fires. One rejection comes back with text feedback. Agent regenerates the hook and reships." | Card flashes REJECTED → PENDING → ACTIVE | If no reject lands in 10s: skip, narrate "on a real run one in five rejects" |
| 8  | 01:02      | 10s      | Insights + kill | "Insights stream in. Two ads cross the kill threshold — CTR under 0.8% after the learning window. Killed. Reasoning logged." | Decision log gains 2 kill rows | None — decision log writes are local |
| 9  | 01:12      | 8s       | Scale + rotate | "Two winners. Budgets doubled. One ad fatigues — derivative generated and rotated in." | Budget gauge on winning cards jumps | None |
| 10 | 01:20      | 5s       | Policy tighten (STRETCH) | "Now I tighten the cap to one USDC per hour. Live." | Terminal: `bash scripts/tighten_policy.sh` | Skip beat if stretch tasks 5–8 not built |
| 11 | 01:25      | 3s       | Policy deny (STRETCH) | "Next agent TX — denied at the signing layer. The agent never even saw the network." | OWS ledger tail prints `deny` | Skip beat if stretch tasks 5–8 not built |
| 12 | 01:28      | 2s       | Close | "One brief in. Real money out. Every decision on-chain. That's the loop." | Dashboard summary card | None |

Total: 90s. Stretch beats 10–11 add 8s and are dropped if not green.

## Pre-run checklist (30s before demo)

- `bash scripts/start_all.sh` — all 3 services healthy (`scripts/smoke.sh` returns `200 200 200`)
- `ows wallet info creative-roulette` — balance ≥ 5 USDC
- `curl -s http://localhost:8000/sim/time | jq` — multiplier = 4800
- Browser tabs open: dashboard, Surfpool Studio :18488, agent terminal
- `demo/backup.mp4` queued in QuickTime — Cmd+Tab fallback if live run stalls > 10s past any beat

## Recovery escalation

- Beat stalls 5s past `T+ + Duration`: deliver narration anyway, continue to next beat.
- Beat stalls 10s: switch to backup recording (Cmd+Tab to QuickTime, hit space).
- Service down (`smoke.sh` reports < 200): say "I'll show the recording" — full pivot to `demo/backup.mp4`.
