"""Schemas for RAG endpoint."""
from __future__ import annotations

from pydantic import BaseModel, Field


class RagQueryReq(BaseModel):
    query: str = Field(..., min_length=1)


class RagCitation(BaseModel):
    doc_id: str
    title: str
    snippet: str
    page: int | None = None
    source: str | None = None
    section: str | None = None


class RagQueryRes(BaseModel):
    answer: str
    citations: list[RagCitation]
    confidence: float = 0.0
    grounded: bool = False
    mode: str = "keyword"