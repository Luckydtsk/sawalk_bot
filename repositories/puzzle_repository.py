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
        )
        return result.scalars().first()


async def get_puzzle(number: int, is_contributor: bool, async_session: AsyncSession) -> Puzzle:
    """_summary_
    Метод для получения загадки
    Args:
        number (int): Номер загадки
        is_contributor (bool): Загадка партнёра
        async_session (AsyncSession): Асинхронная сессия в БД

    Returns:
        Puzzle: Загадка
    """
    async with async_session as session:
        result = await session.execute(
            select(Puzzle).
            where(Puzzle.puzzle_number == number).
            where(Puzzle.is_contributor == is_contributor))

        puzzle = result.scalars().first()

        return puzzle