# Creative Roulette

Autonomous Meta-ads marketing agent. Brief + USDC budget in -> 5 sim-day creative-test loop out. Every decision and every dollar logged on-chain inside an OWS policy envelope.

## Quickstart

    python -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt
    cp .env.example .env   # then fill in keys
    bash scripts/start_all.sh
    bash scripts/smoke.sh  # expect: 200 200 200

## Services

| Service | Port | Entry |
| --- | --- | --- |
| DTU (Meta API mock) | 8000 | `uvicorn dtu.main:app --port 8000` |
| Image proxy | 8001 | `uvicorn image_proxy.main:app --port 8001` |
| Dashboard | 8501 | `streamlit run dashboard/app.py` |

## Env

See `.env.example`. Required at runtime: `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL`, `OPENAI_API_KEY`, `OWS_KEY`, `DTU_TREASURY`.

## Docs

- `docs/superpowers/specs/2026-05-15-creative-roulette-design.md` - full design
- `docs/superpowers/specs/SHARED_CONTRACTS.md` - canonical schemas
