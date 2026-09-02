from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from domain.models import TeamHint


async def get_hint(
    session: AsyncSession,
    team_id: int,
    puzzle_number: int,
    *,
    is_contributor: bool,
    is_graffiti: bool,
) -> TeamHint | None:
    result = await session.execute(
        select(TeamHint)
        .where(TeamHint.team_id == team_id)
        .where(TeamHint.puzzle_number == puzzle_number)
        .where(TeamHint.is_contributor == is_contributor)
        .where(TeamHint.is_graffiti == is_graffiti)
    )
    return result.scalars().first()


async def list_hint_numbers(
    session: AsyncSession,
    team_id: int,
    *,
    is_contributor: bool,
    is_graffiti: bool,
) -> set[int]:
    result = await session.execute(
        select(TeamHint.puzzle_number)
        .where(TeamHint.team_id == team_id)
        .where(TeamHint.is_contributor == is_contributor)
        .where(TeamHint.is_graffiti == is_graffiti)
    )
    return set(result.scalars().all())


async def add_hint(session: AsyncSession, hint: TeamHint) -> TeamHint:
    session.add(hint)
    await session.flush()
    return hint
