from typing import NamedTuple

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from domain.models import Team


class TeamAuth(NamedTuple):
    id: int
    title: str
    login: str
    password: str
    is_admin: bool


async def find_team(team_login: str, async_session: AsyncSession) -> TeamAuth | None:
    """_summary_
    Метод для поиска команды
    Args:
        team_name (str): Название команды
        async_session (AsyncSession): Асинхронная сессия БД

    Returns:
        TeamAuth | None: Команда
    """
    async with async_session as session:
        result = await session.execute(
            select(Team).
            where(Team.login == team_login))

        team = result.scalars().first()
        if team is None:
            return None
        return TeamAuth(
            id=team.id,
            title=team.title,
            login=team.login,
            password=team.password,
            is_admin=team.is_admin,
        )


async def change_team_status(team_login: str, is_active: bool, async_session: AsyncSession):
    async with async_session as session:
        await session.execute(
            update(Team).
            where(Team.login == team_login).
            values(is_active = is_active)
        )

        await session.commit()


async def deactivate_all_teams(async_session: AsyncSession) -> None:
    async with async_session as session:
        await session.execute(update(Team).values(is_active=False))
        await session.commit()
