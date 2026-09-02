from __future__ import annotations

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.responses import StreamingResponse

from core.events import broker
from fastapi import APIRouter

from web.deps import current_user, session_factory

router = APIRouter(tags=["events"])


def _allowed(event: dict, team_id: int, is_admin: bool) -> bool:
    event_type = event.get("type")
    payload = event.get("payload") or {}
    if event_type in {"bereal.started", "bereal.ended", "announcement", "leaderboard.changed"}:
        return True
    if event_type in {"answer.created", "answer.reviewed"}:
        return is_admin or payload.get("team_id") == team_id
    return is_admin


def _for_client(event: dict, is_admin: bool) -> dict:
    if is_admin or event.get("type") != "answer.reviewed":
        return event
    payload = dict(event.get("payload") or {})
    payload.pop("is_true", None)
    payload.pop("verdict", None)
    payload.pop("won", None)
    payload["status"] = "submitted"
    return {"type": event.get("type"), "payload": payload}


@router.get("/api/events")
async def events(request: Request):
    session: AsyncSession = session_factory()
    try:
        user = await current_user(session, request.session.get("team_id"))
        await session.commit()
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()

    async def stream():
        yield "event: ping\ndata: {}\n\n"
        async for event in broker.subscribe():
            if await request.is_disconnected():
                break
            if not _allowed(event, user.id, user.is_admin):
                continue
            yield f"event: {event['type']}\ndata: {broker.encode(_for_client(event, user.is_admin))}\n\n"

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
