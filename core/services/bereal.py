from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from core.errors import ConflictError, NotFoundError, ValidationAppError
from core.events import broker
from core.files import save_bereal_reference_bytes
from core.repositories.game import (
    add_announcement,
    add_audit,
    add_round,
    close_expired_rounds,
    get_active_round,
    get_round_by_id,
)
from core.repositories.statistics import get_latest_submission
from domain.models import Announcement, AuditLog, BerealRound, Team


async def current_bereal(session: AsyncSession, team: Team | None = None) -> dict | None:
    expired = await close_expired_rounds(session)
    for round_ in expired:
        await broker.publish("bereal.ended", {"round_id": round_.id})

    round_ = await get_active_round(session)
    if round_ is None:
        return None

    submitted = False
    if team is not None and not team.is_admin:
        latest = await get_latest_submission(
            session,
            team.id,
            round_.id,
            is_contributor=False,
            is_graffiti=False,
            is_bereal=True,
        )
        submitted = latest is not None

    now = datetime.now(timezone.utc)
    remaining = max(0, int((round_.ends_at - now).total_seconds()))
    return {
        "round_id": round_.id,
        "condition": round_.condition_text,
        "ends_at": round_.ends_at.isoformat(),
        "remaining_seconds": remaining,
        "submitted": submitted,
        "reference_available": True,
    }


async def start_bereal(
    session: AsyncSession,
    admin: Team,
    *,
    condition: str,
    photo_bytes: bytes,
    content_type: str | None,
    duration_seconds: int,
) -> BerealRound:
    if duration_seconds < 30 or duration_seconds > 60 * 60:
        raise ValidationAppError("Длительность раунда — от 30 секунд до часа")
    if not condition.strip():
        raise ValidationAppError("Нужно указать условие бирила")

    existing = await get_active_round(session)
    if existing is not None:
        raise ConflictError("Уже идёт активный раунд бирила")

    key = uuid4().hex
    path = save_bereal_reference_bytes(photo_bytes, key, content_type)
    now = datetime.now(timezone.utc)
    round_ = BerealRound(
        condition_text=condition.strip(),
        reference_photo_path=str(path),
        duration_seconds=duration_seconds,
        starts_at=now,
        ends_at=now + timedelta(seconds=duration_seconds),
        created_by_id=admin.id,
        is_closed=False,
    )
    await add_round(session, round_)
    await add_audit(
        session,
        AuditLog(
            actor_id=admin.id,
            action="bereal.start",
            details=f"раунд {round_.id}, {duration_seconds} сек",
        ),
    )
    await broker.publish(
        "bereal.started",
        {
            "round_id": round_.id,
            "ends_at": round_.ends_at.isoformat(),
            "condition": round_.condition_text,
            "duration_seconds": duration_seconds,
        },
    )
    return round_


async def get_round_or_404(session: AsyncSession, round_id: int) -> BerealRound:
    round_ = await get_round_by_id(session, round_id)
    if round_ is None:
        raise NotFoundError("Раунд бирила не найден")
    return round_


async def create_announcement(session: AsyncSession, admin: Team, text: str) -> Announcement:
    if not text.strip():
        raise ValidationAppError("Текст объявления пустой")
    item = Announcement(text=text.strip(), created_by_id=admin.id)
    await add_announcement(session, item)
    await add_audit(
        session,
        AuditLog(actor_id=admin.id, action="announcement", details=text.strip()[:200]),
    )
    await broker.publish("announcement", {"id": item.id, "text": item.text})
    return item
