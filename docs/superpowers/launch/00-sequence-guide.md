# Launch Sequence Guide — Creative Roulette Finale

One phase per fresh Claude Code chat. In each chat, paste:

> Read and follow `docs/superpowers/launch/launch-p<N>-<slug>.md`.

Each launch file tells Claude Code to create a git worktree, execute that phase's TDD plan task-by-task, run code review, and merge to `main`.

## Order

```
STEP 1   P0 preflight              ──► merge to main      (BLOCKING — run alone first)

STEP 2   P1 inference_proxy  ┐
         P2 shopify+store    │ parallel — 4 separate chats, all branch off main after P0
         P3 creative crew    │ (group A)
         P4 ads-manager UI   ┘ ──► review + merge each to main

STEP 3   P5 outer loop             ──► merge   (needs P1+P2+P3 merged)
STEP 4   P6 cockpit                ──► merge   (needs P5 merged)
STEP 5   P7 rehearse + live config (no worktree; final prep)
```

## Gates
- **Do not start STEP 2 until P0 is merged to `main`.** P1-P4 all branch off post-P0 main.
- **Do not start P5 until P1, P2, P3 are merged.** (P4 not required for P5 — it's a read-only UI.)
- **Do not start P6 until P5 is merged.**
- Every phase: phase tests green → `superpowers:requesting-code-review` → merge.

## Shared-file merge contention (group A)
P1-P4 mostly own disjoint files, but these are touched by more than one phase:
- `scripts/start_all.sh` — P1, P2 (later P6)
- `.mcp.json` — P2, P3
- `requirements.txt` — P2, P3, P5

**Mitigation:** merge group A **one phase at a time** in finish order. Before each merge, the launch file tells Claude to rebase the worktree on latest `main` and re-run tests, so the second/third merge resolves any small config-file overlap. Suggested merge order if they finish together: P1 → P3 → P4 → P2 (P2 is largest/last).

## Baseline caveats (already true on main)
- `tests/image_proxy/test_image_cache.py` is RED on main — **P1 fixes it**; ignore elsewhere.
- `claude_agent_sdk` not installed — **P3 adds+pins it**; P5 inherits.

## Before the live demo (STEP 5 / P7)
Fill devnet config (build + tests work without it):
- `SHOPIFY_OWNER_WALLET` ← `shopify_owner` pubkey from `~/.config/pay/accounts.yml`
- `DTU_ACCOUNT_ID` ← your Meta `act_##########` (else default `act_1029384756`)
- `INFERENCE_TREASURY` ← else falls back to `DTU_TREASURY`

## Files
- `launch-p0-preflight.md`
- `launch-p1-inference-proxy.md`
- `launch-p2-shopify-storefront.md`
- `launch-p3-creative-crew.md`
- `launch-p4-ads-manager-ui.md`
- `launch-p5-outer-loop.md`
- `launch-p6-cockpit.md`
- `launch-p7-rehearse.md`
