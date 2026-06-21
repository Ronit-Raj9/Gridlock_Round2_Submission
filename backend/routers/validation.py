"""GET /validation — ml/outputs CSV tables as JSON."""
from __future__ import annotations

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool

from backend.schemas.validation import ValidationRes
from backend.services import validation_svc

router = APIRouter()


@router.get("/validation", response_model=ValidationRes, tags=["trust"])
async def validation() -> ValidationRes:
    data = await run_in_threadpool(validation_svc.load_all)
    return ValidationRes(**data)