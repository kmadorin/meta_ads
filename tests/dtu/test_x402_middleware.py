from __future__ import annotations

from x402.schemas import AssetAmount
from x402.mechanisms.svm.exact import ExactSvmServerScheme


def _accept(route_config):
    accepts = route_config.accepts
    if isinstance(accepts, list):
        return accepts[0]
    return accepts


def test_build_payment_routes_and_server(monkeypatch):
    monkeypatch.setenv("X402_FACILITATOR_URL", "https://x402.org/facilitator")
    monkeypatch.setenv("SOLANA_NETWORK_CAIP", "solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1")
    monkeypatch.setenv("USDC_MINT_DEVNET", "4zMMC9srt5Ri5X14GAgXhaHii3GnPAEERYPJgZJDncDU")
    monkeypatch.setenv("DTU_TREASURY", "TreasuryAddress11111111111111111111111111111")

    from dtu.x402_middleware import (
        build_facilitator_client,
        build_image_route_config,
        build_resource_server,
        build_topup_route_config,
    )

    topup = build_topup_route_config(
        max_amount_micro_usdc="25000000",
        resource="http://localhost:8000/act_X/topup",
        description="Top up ad account X with 25 USDC",
    )
    accept = _accept(topup)
    assert accept.scheme == "exact"
    assert accept.network == "solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1"
    assert accept.pay_to == "TreasuryAddress11111111111111111111111111111"
    assert accept.max_timeout_seconds == 60
    assert isinstance(accept.price, AssetAmount)
    assert accept.price.amount == "25000000"
    assert accept.price.asset == "4zMMC9srt5Ri5X14GAgXhaHii3GnPAEERYPJgZJDncDU"
    assert topup.resource == "http://localhost:8000/act_X/topup"
    assert topup.description == "Top up ad account X with 25 USDC"
    assert topup.mime_type == "application/json"

    image = build_image_route_config(resource="http://localhost:8001/image/generate")
    image_accept = _accept(image)
    assert isinstance(image_accept.price, AssetAmount)
    assert image_accept.price.amount == "40000"
    assert image_accept.pay_to == "TreasuryAddress11111111111111111111111111111"

    facilitator = build_facilitator_client()
    assert facilitator.url == "https://x402.org/facilitator"

    server = build_resource_server()
    assert server.has_registered_scheme("solana:*", "exact") is True
    assert isinstance(server._schemes["solana:*"]["exact"], ExactSvmServerScheme)
