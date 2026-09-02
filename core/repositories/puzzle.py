from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from domain.models import Puzzle


async def get_puzzle_by_flags(
    session: AsyncSession,
    number: int,
    *,
    is_contributor: bool,
    is_graffiti: bool,
    is_bereal: bool = False,
) -> Puzzle | None:
    result = await session.execute(
        select(Puzzle)
        .where(Puzzle.puzzle_number == number)
        .where(Puzzle.is_contributor == is_contributor)
        .where(Puzzle.is_graffiti == is_graffiti)
        .where(Puzzle.is_bereal == is_bereal)
    )
    return result.scalars().first()


async def list_puzzles_by_flags(
    session: AsyncSession,
    *,
    is_contributor: bool,
    is_graffiti: bool,
    is_bereal: bool = False,
) -> list[Puzzle]:
    result = await session.execute(
        select(Puzzle)
        .where(Puzzle.is_contributor == is_contributor)
        .where(Puzzle.is_graffiti == is_graffiti)
        .where(Puzzle.is_bereal == is_bereal)
        .order_by(Puzzle.puzzle_number)
    )
    return list(result.scalars().all())


async def list_all_puzzles(session: AsyncSession) -> list[Puzzle]:
    result = await session.execute(select(Puzzle).order_by(Puzzle.puzzle_number))
    return list(result.scalars().all())
