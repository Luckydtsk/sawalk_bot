from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from domain.models import Team


async def get_team_by_login(session: AsyncSession, login: str) -> Team | None:
    result = await session.execute(select(Team).where(Team.login == login))
    return result.scalars().first()


async def get_team_by_id(session: AsyncSession, team_id: int) -> Team | None:
    return await session.get(Team, team_id)


async def list_teams(session: AsyncSession, *, admins: bool | None = None) -> list[Team]:
    query = select(Team).order_by(Team.title)
    if admins is True:
        query = query.where(Team.is_admin.is_(True))
    elif admins is False:
        query = query.where(Team.is_admin.is_(False))
    result = await session.execute(query)
    return list(result.scalars().all())


async def add_team(session: AsyncSession, team: Team) -> Team:
    session.add(team)
    await session.flush()
    return team
