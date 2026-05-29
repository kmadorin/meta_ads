# tests/shopify_dtu/test_solana_pay.py
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

from shopify_dtu import solana_pay


def test_build_uri_shape(monkeypatch):
    monkeypatch.setenv("USDC_MINT_DEVNET", "MINT123")
    monkeypatch.setenv("SHOPIFY_OWNER_WALLET", "OWNER123")
    uri = solana_pay.build_solana_pay_uri(
        amount_usdc=3.0, reference_pubkey="REF123", ad_id="A1", message="Linden Honey"
    )
    assert uri.startswith("solana:OWNER123?")
    parts = urlsplit(uri)
    q = parse_qs(parts.query)
    assert q["amount"] == ["3"]
    assert q["spl-token"] == ["MINT123"]
    assert q["reference"] == ["REF123"]
    assert q["label"] == ["Apitherapy"]
    assert q["memo"] == ["ad_A1"]


def test_new_reference_is_base58_like():
    ref = solana_pay.new_reference_pubkey()
    assert isinstance(ref, str)
    assert 32 <= len(ref) <= 64


@pytest.mark.asyncio
async def test_poll_reference_returns_sig_when_rpc_has_signature(monkeypatch):
    async def fake_post(self, url, json=None, **kw):
        request = httpx.Request("POST", url)
        return httpx.Response(
            200,
            json={"jsonrpc": "2.0", "id": 1, "result": [{"signature": "SIG_ABC"}]},
            request=request,
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    monkeypatch.setenv("SOLANA_RPC", "https://api.devnet.solana.com")
    sig = await solana_pay.poll_reference("REF123")
    assert sig == "SIG_ABC"


@pytest.mark.asyncio
async def test_poll_reference_none_when_empty(monkeypatch):
    async def fake_post(self, url, json=None, **kw):
        request = httpx.Request("POST", url)
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": 1, "result": []}, request=request)

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    monkeypatch.setenv("SOLANA_RPC", "https://api.devnet.solana.com")
    sig = await solana_pay.poll_reference("REF123")
    assert sig is None
