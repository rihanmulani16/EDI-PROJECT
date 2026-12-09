"""GET /api/stream/rings — SSE ring stream with keepalives.

Headers (frozen):
    X-Accel-Buffering: no
    Cache-Control: no-cache, no-transform
    Connection: keep-alive
"""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from app.config import settings
from app.services.live_sim import broker

router = APIRouter(tags=["stream"])

SSE_HEADERS = {
    "X-Accel-Buffering": "no",
    "Cache-Control": "no-cache, no-transform",
    "Connection": "keep-alive",
}


def _now_iso() -> str:
    return datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _sse_frame(event: dict) -> str:
    payload = {k: v for k, v in event.items() if not k.startswith("_")}
    payload.setdefault("ts_iso", _now_iso())
    data = json.dumps(payload, default=str)
    return f"event: {payload.get('type', 'message')}\ndata: {data}\n\n"


@router.get("/api/stream/rings")
async def stream_rings(request: Request):
    async def generator():
        seq = 0
        yield _sse_frame(
            {
                "type": "keepalive",
                "ring_id": None,
                "message": "connected to FraudMesh ring stream",
            }
        )
        last_keepalive = asyncio.get_event_loop().time()
        while True:
            if await request.is_disconnected():
                break
            events = broker.events_since(seq)
            for event in events:
                seq = event["_seq"]
                yield _sse_frame(event)
            now = asyncio.get_event_loop().time()
            if now - last_keepalive >= settings.sse_keepalive_sec:
                last_keepalive = now
                yield _sse_frame(
                    {
                        "type": "keepalive",
                        "ring_id": None,
                        "message": "keepalive",
                    }
                )
            await asyncio.sleep(0.25)

    return StreamingResponse(
        generator(),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )
