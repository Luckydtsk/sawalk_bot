from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from domain.models import Announcement, AuditLog, BerealRound


async def get_active_round(session: AsyncSession) -> BerealRound | None:
    now = datetime.now(timezone.utc)
    result = await session.execute(
        select(BerealRound)
        .where(BerealRound.is_closed.is_(False))
        .where(BerealRound.ends_at > now)
        .order_by(BerealRound.id.desc())
        .limit(1)
    )
    return result.scalars().first()


async def get_latest_round(session: AsyncSession) -> BerealRound | None:
    result = await session.execute(select(BerealRound).order_by(BerealRound.id.desc()).limit(1))
    return result.scalars().first()


async def get_round_by_id(session: AsyncSession, round_id: int) -> BerealRound | None:
    return await session.get(BerealRound, round_id)


async def add_round(session: AsyncSession, round_: BerealRound) -> BerealRound:
    session.add(round_)
    await session.flush()
    return round_


async def close_expired_rounds(session: AsyncSession) -> list[BerealRound]:
    now = datetime.now(timezone.utc)
    result = await session.execute(
        select(BerealRound)
        .where(BerealRound.is_closed.is_(False))
        .where(BerealRound.ends_at <= now)
    )
    rounds = list(result.scalars().all())
    for round_ in rounds:
        round_.is_closed = True
    if rounds:
        await session.flush()
    return rounds


async def add_audit(session: AsyncSession, log: AuditLog) -> None:
    session.add(log)
    await session.flush()


async def list_audit(session: AsyncSession, limit: int = 200) -> list[AuditLog]:
    result = await session.execute(
        select(AuditLog).order_by(AuditLog.id.desc()).limit(limit)
    )
    return list(result.scalars().all())


async def add_announcement(session: AsyncSession, item: Announcement) -> Announcement:
    session.add(item)
    await session.flush()
    return item


async def latest_announcement(session: AsyncSession) -> Announcement | None:
    result = await session.execute(select(Announcement).order_by(Announcement.id.desc()).limit(1))
    return result.scalars().first()
