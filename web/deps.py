from __future__ import annotations

from collections.abc import AsyncIterator, Callable

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from domain.database import async_session
from domain.models import Team
from core.services.auth import get_current_team, require_admin, require_player

session_factory: async_sessionmaker[AsyncSession] | Callable[[], AsyncSession] = async_session


async def get_session() -> AsyncIterator[AsyncSession]:
    session = session_factory()
    try:
        yield session
        await session.commit()
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


async def current_user(session: AsyncSession, team_id: int | None) -> Team:
    return await get_current_team(session, team_id)


async def current_player(session: AsyncSession, team_id: int | None) -> Team:
    team = await current_user(session, team_id)
    return await require_player(team)


async def current_admin(session: AsyncSession, team_id: int | None) -> Team:
    team = await current_user(session, team_id)
    return await require_admin(team)
