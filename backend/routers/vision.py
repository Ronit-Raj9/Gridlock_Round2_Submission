"""POST /vision/verify — stub VLM verdict."""
from __future__ import annotations

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool

from backend.schemas.vision import VisionVerifyReq, VisionVerifyRes
from backend.services import vision_svc

router = APIRouter()


@router.post("/vision/verify", response_model=VisionVerifyRes, tags=["ai"])
async def vision_verify(req: VisionVerifyReq) -> VisionVerifyRes:
    out = await run_in_threadpool(
        vision_svc.verify,
        req.image_b64,
        req.claim,
        req.incident_id,
    )
    return VisionVerifyRes(**out)