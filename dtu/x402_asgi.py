"""Hand-rolled ASGI middleware emitting the SHARED_CONTRACTS §4 402 wire format.

Why hand-rolled: the official `x402` Python SDK middleware
(`x402.http.middleware.fastapi.PaymentMiddlewareASGI`) requires live facilitator
initialization (`server.initialize()` calls `/supported`), and its emitted body
shape differs from the project's canonical wire (it emits PaymentRequirements v2
with key `amount`, while contracts §4 require key `maxAmountRequired`).

ERRATA Bundle 4 explicitly permits a custom ASGI middleware as long as the
camelCase wire keys match SHARED_CONTRACTS §4. SDK config builders in
`dtu/x402_middleware.py` remain for reference + future settlement wiring.

Behavior:
- If request matches a gated route AND has no `X-PAYMENT` header → 402 challenge.
- If `X-PAYMENT` present → forward to app (settlement verification is a TODO
  for live-fire integration; agent transport (`ows pay request`) handles signing).
"""
from __future__ import annotations

import base64
import json
import os
import re
from typing import Any, Awaitable, Callable

import httpx

GatedResolver = Callable[[str, str, "dict[str, Any]"], "dict[str, Any] | None"]

DEFAULT_TOPUP_USDC = 5.0
MAX_TOPUP_USDC = 50.0


def topup_resolver(method: str, path: str, body: "dict[str, Any]") -> "dict[str, Any] | None":
    """Resolve a /act_<id>/topup path. Amount is read from body.amount_usdc (default $5, clamped to MAX_TOPUP_USDC)."""
    if method != "POST":
        return None
    m = re.match(r"^/act_(?P<aid>[^/]+)/topup$", path)
    if not m:
        return None
    aid = m.group("aid")
    try:
        amount_usdc = float(body.get("amount_usdc", DEFAULT_TOPUP_USDC))
    except (TypeError, ValueError):
        amount_usdc = DEFAULT_TOPUP_USDC
    if amount_usdc <= 0 or amount_usdc > MAX_TOPUP_USDC:
        amount_usdc = DEFAULT_TOPUP_USDC
    micro = str(int(round(amount_usdc * 1_000_000)))
    return {
        "scheme": "exact",
        "network": os.environ["SOLANA_NETWORK_CAIP"],
        "maxAmountRequired": micro,
        "asset": os.environ["USDC_MINT_DEVNET"],
        "payTo": os.environ["DTU_TREASURY"],
        "resource": None,  # filled in by middleware (uses Host header)
        "description": f"Top up ad account {aid} with {amount_usdc:g} USDC",
        "mimeType": "application/json",
        "maxTimeoutSeconds": 60,
        "extra": {"feePayer": "CKPKJWNdJEqa81x7CkZ14BVPiY6y16Sxs7owznqtWYp5"},
    }


def inference_resolver(method: str, path: str, body: "dict[str, Any]") -> "dict[str, Any] | None":
    # payTo reads INFERENCE_TREASURY (shared-contracts §7 settle destination)
    # and falls back to DTU_TREASURY so the demo works with today's .env.
    if method != "POST" or path != "/v1/images/generate":
        return None
    return {
        "scheme": "exact",
        "network": os.environ["SOLANA_NETWORK_CAIP"],
        "maxAmountRequired": "39000",
        "asset": os.environ["USDC_MINT_DEVNET"],
        "payTo": os.environ.get("INFERENCE_TREASURY") or os.environ["DTU_TREASURY"],
        "resource": None,
        "description": "AI image generation (google/gemini-2.5-flash-image)",
        "mimeType": "application/json",
        "maxTimeoutSeconds": 60,
        "extra": {"feePayer": "CKPKJWNdJEqa81x7CkZ14BVPiY6y16Sxs7owznqtWYp5"},
    }


class X402Middleware:
    """ASGI middleware that emits a 402 challenge for gated routes."""

    def __init__(self, app: Any, resolver: GatedResolver) -> None:
        self.app = app
        self.resolver = resolver

    async def __call__(self, scope: dict[str, Any], receive: Callable, send: Callable) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        method = scope.get("method", "")
        path = scope.get("path", "")

        # Buffer request body so the resolver can inspect it (e.g. amount_usdc)
        # and the inner app can still consume it later via a replayed receive().
        request_body = b""
        more = True
        while more:
            msg = await receive()
            if msg.get("type") == "http.disconnect":
                more = False
                break
            request_body += msg.get("body", b"")
            more = msg.get("more_body", False)

        try:
            parsed_body = json.loads(request_body) if request_body else {}
            if not isinstance(parsed_body, dict):
                parsed_body = {}
        except Exception:
            parsed_body = {}

        requirements = self.resolver(method, path, parsed_body)

        body_replayed = False

        async def replay_receive() -> dict[str, Any]:
            nonlocal body_replayed
            if body_replayed:
                return {"type": "http.disconnect"}
            body_replayed = True
            return {"type": "http.request", "body": request_body, "more_body": False}

        if requirements is None:
            await self.app(scope, replay_receive, send)
            return

        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}

        # Fill in absolute resource URL using Host header.
        host = headers.get("host", "localhost")
        scheme_proto = scope.get("scheme", "http")
        requirements = dict(requirements)
        requirements["resource"] = f"{scheme_proto}://{host}{path}"

        payment_header = headers.get("payment-signature") or headers.get("x-payment")
        if payment_header:
            try:
                payment_payload = json.loads(base64.b64decode(payment_header).decode())
            except Exception as exc:
                await _send_402(send, requirements, error=f"malformed payment header: {exc}")
                return

            facilitator = os.environ.get("X402_FACILITATOR_URL", "https://x402.org/facilitator").rstrip("/")
            # Facilitator (x402.org) reads `amount`; our wire uses `maxAmountRequired`.
            req_for_facilitator = dict(requirements)
            req_for_facilitator["amount"] = req_for_facilitator.get("maxAmountRequired", "0")
            body = {"paymentPayload": payment_payload, "paymentRequirements": req_for_facilitator}
            print(f"[x402] payload={json.dumps(payment_payload)[:300]}", flush=True)
            print(f"[x402] requirements={json.dumps(requirements)}", flush=True)
            async with httpx.AsyncClient(timeout=30, follow_redirects=True) as cl:
                v = await cl.post(f"{facilitator}/verify", json=body)
                print(f"[x402] /verify status={v.status_code} body={v.text[:500]}", flush=True)
                if v.status_code != 200 or not v.json().get("isValid"):
                    reason = v.json().get("invalidReason") if v.headers.get("content-type", "").startswith("application/json") else v.text
                    await _send_402(send, requirements, error=f"verify failed: {reason}")
                    return
                s = await cl.post(f"{facilitator}/settle", json=body)
                if s.status_code != 200:
                    await _send_402(send, requirements, error=f"settle http {s.status_code}: {s.text}")
                    return
                settle_body = s.json()
                if not settle_body.get("success"):
                    await _send_402(send, requirements, error=f"settle failed: {settle_body.get('errorReason')}")
                    return
                tx_sig = settle_body.get("transaction", "")

            scope["x402_settlement_tx"] = tx_sig
            scope["x402_settled_micro"] = int(requirements.get("maxAmountRequired", "0"))
            await self.app(scope, replay_receive, send)
            return

        await _send_402(send, requirements, error="X-PAYMENT required")


async def _send_402(send: Callable, requirements: dict[str, Any], *, error: str) -> None:
    body = {"x402Version": 2, "error": error, "accepts": [requirements]}
    payload = json.dumps(body).encode("utf-8")
    await send(
        {
            "type": "http.response.start",
            "status": 402,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(payload)).encode("latin-1")),
            ],
        }
    )
    await send({"type": "http.response.body", "body": payload})
