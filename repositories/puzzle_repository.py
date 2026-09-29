from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from domain.models import Puzzle


async def get_puzzle_by_flags(
    number: int,
    is_contributor: bool,
    is_graffiti: bool,
    async_session: AsyncSession,
) -> Puzzle | None:
    async with async_session as session:
        result = await session.execute(
            select(Puzzle)
            .where(Puzzle.puzzle_number == number)
            .where(Puzzle.is_contributor == is_contributor)
            .where(Puzzle.is_graffiti == is_graffiti)
            .where(Puzzle.is_bereal.is_(False))
        )
        return result.scalars().first()


async def get_puzzle(number: int, is_contributor: bool, async_session: AsyncSession) -> Puzzle | None:
    """Обычная или партнёрская загадка, без граффити и бирила."""
    async with async_session as session:
        result = await session.execute(
            select(Puzzle)
            .where(Puzzle.puzzle_number == number)
            .where(Puzzle.is_contributor == is_contributor)
            .where(Puzzle.is_graffiti.is_(False))
            .where(Puzzle.is_bereal.is_(False))
        )
        return result.scalars().first()
