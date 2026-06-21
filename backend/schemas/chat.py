"""Schemas for POST /chat (assistant; template or LLM)."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class ChatMessage(BaseModel):
    role: Literal["user", "assistant", "system"] = "user"
    content: str


class ChatReq(BaseModel):
    messages: list[ChatMessage] = Field(default_factory=list)
    date: str | None = None
    shift: int | None = Field(default=None, description="API shift 1/2/3 (optional context).")
    stream: bool = Field(default=False, description="If true, return an SSE token stream.")
    ui_snapshot: dict[str, Any] | None = Field(
        default=None,
        description="Layer A UI + replay snapshot (same contract as voice turns).",
    )


class ChatStatusRes(BaseModel):
    enabled: bool
    ready: bool
    provider: str
    model: str


class ChatRes(BaseModel):
    text: str
    tool_runs: list[str] = Field(default_factory=list)
    sources: list[dict[str, Any]] = Field(default_factory=list)
    mode: Literal["template", "llm"] = "template"
    grounded: bool = True
    retrieval_hits: int = 0
