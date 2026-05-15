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

import json
import os
import re
from typing import Any, Awaitable, Callable

GatedResolver = Callable[[str, str], "dict[str, Any] | None"]


def topup_resolver(method: str, path: str) -> "dict[str, Any] | None":
    """Resolve a /act_<id>/topup path to a PaymentRequirements dict."""
    if method != "POST":
        return None
    m = re.match(r"^/act_(?P<aid>[^/]+)/topup$", path)
    if not m:
        return None
    aid = m.group("aid")
    return {
        "scheme": "exact",
        "network": os.environ["SOLANA_NETWORK_CAIP"],
        "maxAmountRequired": "25000000",
        "asset": os.environ["USDC_MINT_DEVNET"],
        "payTo": os.environ["DTU_TREASURY"],
        "resource": None,  # filled in by middleware (uses Host header)
        "description": f"Top up ad account {aid} with 25 USDC",
        "mimeType": "application/json",
        "maxTimeoutSeconds": 60,
    }


def image_resolver(method: str, path: str) -> "dict[str, Any] | None":
    if method != "POST" or path != "/image/generate":
        return None
    return {
        "scheme": "exact",
        "network": os.environ["SOLANA_NETWORK_CAIP"],
        "maxAmountRequired": "40000",
        "asset": os.environ["USDC_MINT_DEVNET"],
        "payTo": os.environ["DTU_TREASURY"],
        "resource": None,
        "description": "AI image generation (gpt-image-1)",
        "mimeType": "application/json",
        "maxTimeoutSeconds": 60,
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
        requirements = self.resolver(method, path)

        if requirements is None:
            await self.app(scope, receive, send)
            return

        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
        if "x-payment" in headers:
            # Settlement verification is performed by the route handler / agent transport.
            await self.app(scope, receive, send)
            return

        # Fill in absolute resource URL using Host header.
        host = headers.get("host", "localhost")
        scheme_proto = scope.get("scheme", "http")
        requirements = dict(requirements)
        requirements["resource"] = f"{scheme_proto}://{host}{path}"

        body = {
            "x402Version": 2,
            "error": "X-PAYMENT required",
            "accepts": [requirements],
        }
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
