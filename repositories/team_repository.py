from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from domain.models import Team

async def find_team(team_login: str, async_session: AsyncSession) -> Team | None:
    """_summary_
    Метод для поиска команды
    Args:
        team_name (str): Название команды
        async_session (AsyncSession): Асинхронная сессия БД

    Returns:
        Team | None: Команда
    """
    async with async_session as session:
        result = await session.execute(
            select(Team).
            where(Team.login == team_login))

        team = result.scalars().first()

        if team is not None:
            return team

        return None

async def change_team_status(team_login: str, is_active: bool, async_session: AsyncSession):
    async with async_session as session:
        await session.execute(
            update(Team).
            where(Team.login == team_login).
            values(is_active = is_active)
        )

        await session.commit()