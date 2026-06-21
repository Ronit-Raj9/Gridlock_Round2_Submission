"""POST /chat — copilot assistant with retrieval + LiteLLM.

Layer A (ui_snapshot) + Layer B (ops) + RAG + grounded tools, same stack as voice.
JSON by default; SSE token stream if stream=true.
"""
from __future__ import annotations

import asyncio

import orjson
from fastapi import APIRouter, Depends
from fastapi.concurrency import run_in_threadpool
from sse_starlette.sse import EventSourceResponse

from backend.ai import agent
from backend.deps import get_ctx
from backend.data.artifacts import AppCtx
from backend.schemas.chat import ChatReq, ChatRes, ChatStatusRes
from backend.settings import settings

router = APIRouter()


def _messages_as_dicts(req: ChatReq) -> list[dict]:
    return [{"role": m.role, "content": m.content} for m in req.messages]


def _ui_dict(req: ChatReq) -> dict | None:
    return req.ui_snapshot


@router.get("/chat/status", response_model=ChatStatusRes, tags=["ai"])
def chat_status() -> ChatStatusRes:
    return ChatStatusRes(
        enabled=settings.enable_llm,
        ready=settings.llm_ready,
        provider=settings.llm_provider,
        model=settings.llm_model,
    )


@router.post("/chat", tags=["ai"])
async def chat(req: ChatReq, ctx: AppCtx = Depends(get_ctx)):
    msgs = _messages_as_dicts(req)
    ui = _ui_dict(req)
    result = await run_in_threadpool(agent.answer_copilot, ctx, msgs, req.date, req.shift, ui)

    if not req.stream:
        return ChatRes(
            text=result["text"],
            tool_runs=result.get("tool_runs", []),
            sources=result.get("sources", []),
            mode=result.get("mode", "template"),
            grounded=bool(result.get("grounded", True)),
            retrieval_hits=int(result.get("retrieval_hits") or 0),
        )

    async def _gen():
        yield {"event": "meta", "data": orjson.dumps({
            "mode": result.get("mode", "template"),
            "tool_runs": result.get("tool_runs", []),
            "sources": result.get("sources", []),
            "grounded": bool(result.get("grounded", True)),
            "retrieval_hits": int(result.get("retrieval_hits") or 0),
        }).decode("utf-8")}
        # Chunk by sentence so SSE frames keep natural spacing (word-split loses
        # trailing spaces when proxies trim `data:` lines).
        import re

        text = result["text"]
        chunks = re.split(r"(?<=[.!?])\s+|\n{2,}", text)
        chunks = [c for c in chunks if c.strip()]
        if not chunks:
            chunks = [text]
        for chunk in chunks:
            piece = chunk if chunk.endswith((" ", "\n")) else chunk + " "
            yield {"event": "token", "data": piece}
            await asyncio.sleep(0.02)
        yield {"event": "done", "data": "{}"}

    return EventSourceResponse(_gen(), ping=15)