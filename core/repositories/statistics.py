from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from domain.models import Statistics, Team


async def add_statistics(session: AsyncSession, statistics: Statistics) -> Statistics:
    session.add(statistics)
    await session.flush()
    return statistics


async def get_statistics_by_id(session: AsyncSession, statistics_id: int) -> Statistics | None:
    return await session.get(Statistics, statistics_id)


async def get_statistics_with_team(
    session: AsyncSession,
    statistics_id: int,
) -> tuple[Statistics, Team] | None:
    result = await session.execute(
        select(Statistics, Team)
        .join(Team, Team.id == Statistics.team_id)
        .where(Statistics.id == statistics_id)
    )
    row = result.first()
    if row is None:
        return None
    return row[0], row[1]


async def list_pending_with_team(
    session: AsyncSession,
    *,
    team_id: int | None = None,
    is_contributor: bool | None = None,
    is_graffiti: bool | None = None,
    is_bereal: bool | None = None,
) -> list[tuple[Statistics, Team]]:
    query = (
        select(Statistics, Team)
        .join(Team, Team.id == Statistics.team_id)
        .where(Statistics.is_checked.is_(False))
        .where(Team.is_admin.is_(False))
        .order_by(Statistics.id)
    )
    if team_id is not None:
        query = query.where(Statistics.team_id == team_id)
    if is_contributor is not None:
        query = query.where(Statistics.is_contributor == is_contributor)
    if is_graffiti is not None:
        query = query.where(Statistics.is_graffiti == is_graffiti)
    if is_bereal is not None:
        query = query.where(Statistics.is_bereal == is_bereal)
    result = await session.execute(query)
    return list(result.all())


async def list_team_statistics(session: AsyncSession, team_id: int) -> list[Statistics]:
    result = await session.execute(
        select(Statistics)
        .where(Statistics.team_id == team_id)
        .order_by(Statistics.id)
    )
    return list(result.scalars().all())


async def list_all_non_admin_statistics(session: AsyncSession) -> list[Statistics]:
    result = await session.execute(
        select(Statistics)
        .join(Team, Team.id == Statistics.team_id)
        .where(Team.is_admin.is_(False))
        .order_by(Statistics.id)
    )
    return list(result.scalars().all())


async def get_latest_submission(
    session: AsyncSession,
    team_id: int,
    puzzle_number: int,
    *,
    is_contributor: bool,
    is_graffiti: bool,
    is_bereal: bool,
) -> Statistics | None:
    result = await session.execute(
        select(Statistics)
        .where(Statistics.team_id == team_id)
        .where(Statistics.puzzle_number == puzzle_number)
        .where(Statistics.is_contributor == is_contributor)
        .where(Statistics.is_graffiti == is_graffiti)
        .where(Statistics.is_bereal == is_bereal)
        .order_by(Statistics.id.desc())
        .limit(1)
    )
    return result.scalars().first()


async def try_set_verdict(
    session: AsyncSession,
    statistics_id: int,
    *,
    is_true: bool,
    reviewed_by_id: int,
) -> bool:
    result = await session.execute(
        update(Statistics)
        .where(Statistics.id == statistics_id)
        .where(Statistics.is_checked.is_(False))
        .values(
            is_true=is_true,
            is_checked=True,
            reviewed_by_id=reviewed_by_id,
            reviewed_at=datetime.now(timezone.utc),
        )
    )
    await session.flush()
    return (result.rowcount or 0) > 0
