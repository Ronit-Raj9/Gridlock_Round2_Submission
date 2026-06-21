"""RAG — cited SOP snippets from backend/data/sops/."""
from __future__ import annotations

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool

from backend.schemas.rag import RagCitation, RagQueryReq, RagQueryRes
from backend.services import rag_svc

router = APIRouter(tags=["ai"])


@router.post("/rag/query", response_model=RagQueryRes)
async def rag_query(req: RagQueryReq) -> RagQueryRes:
    out = await run_in_threadpool(rag_svc.query, req.query)
    citations = [RagCitation(**c) for c in out.get("citations", [])]
    return RagQueryRes(
        answer=out["answer"],
        citations=citations,
        confidence=out.get("confidence", 0.0),
        grounded=out.get("grounded", False),
        mode=out.get("mode", "keyword"),
    )