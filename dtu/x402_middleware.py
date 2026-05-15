from __future__ import annotations

import os

from x402 import x402ResourceServer
from x402.http import FacilitatorConfig, HTTPFacilitatorClient, PaymentOption, RouteConfig
from x402.mechanisms.svm.exact import ExactSvmServerScheme
from x402.schemas import AssetAmount


def build_facilitator_client() -> HTTPFacilitatorClient:
    return HTTPFacilitatorClient(
        FacilitatorConfig(
            url=os.environ.get("X402_FACILITATOR_URL", "https://x402.org/facilitator")
        )
    )


def build_resource_server() -> x402ResourceServer:
    server = x402ResourceServer(build_facilitator_client())
    server.register("solana:*", ExactSvmServerScheme())
    return server


def build_topup_route_config(
    *,
    max_amount_micro_usdc: str,
    resource: str,
    description: str,
) -> RouteConfig:
    return RouteConfig(
        accepts=[
            PaymentOption(
                scheme="exact",
                network=os.environ["SOLANA_NETWORK_CAIP"],
                price=AssetAmount(
                    amount=max_amount_micro_usdc,
                    asset=os.environ["USDC_MINT_DEVNET"],
                    extra={},
                ),
                pay_to=os.environ["DTU_TREASURY"],
                max_timeout_seconds=60,
            )
        ],
        resource=resource,
        description=description,
        mime_type="application/json",
    )


def build_image_route_config(*, resource: str) -> RouteConfig:
    return RouteConfig(
        accepts=[
            PaymentOption(
                scheme="exact",
                network=os.environ["SOLANA_NETWORK_CAIP"],
                price=AssetAmount(
                    amount="40000",
                    asset=os.environ["USDC_MINT_DEVNET"],
                    extra={},
                ),
                pay_to=os.environ["DTU_TREASURY"],
                max_timeout_seconds=60,
            )
        ],
        resource=resource,
        description="AI image generation (gpt-image-1)",
        mime_type="application/json",
    )
