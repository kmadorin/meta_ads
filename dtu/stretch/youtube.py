from __future__ import annotations

from fastapi import APIRouter


router = APIRouter(prefix="/stretch/youtube", tags=["stretch-youtube"])

_BODY = {
    "error": "not_implemented",
    "roadmap": True,
    "platform": "youtube",
}


@router.post("/v1/campaigns")
async def create_campaign() -> dict[str, object]:
    return _BODY


@router.get("/v1/insights")
async def get_insights() -> dict[str, object]:
    return _BODY


@router.post("/v1/topup")
async def topup() -> dict[str, object]:
    return _BODY


@router.get("/health")
async def health() -> dict[str, object]:
    return _BODY
