from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from core.errors import ForbiddenError, UnauthorizedError
from core.repositories.team import get_team_by_id, get_team_by_login
from core.security import hash_password, needs_rehash, verify_password
from domain.models import Team


async def authenticate(session: AsyncSession, login: str, password: str) -> Team:
    team = await get_team_by_login(session, login.strip())
    if team is None or not verify_password(password, team.password):
        raise UnauthorizedError("Неверный логин или пароль")
    if not team.is_active:
        raise ForbiddenError("Команда сейчас неактивна. Обратитесь к организаторам")
    if needs_rehash(team.password):
        team.password = hash_password(password)
        await session.flush()
    return team


async def get_current_team(session: AsyncSession, team_id: int | None) -> Team:
    if team_id is None:
        raise UnauthorizedError("Нужно войти в аккаунт")
    team = await get_team_by_id(session, team_id)
    if team is None:
        raise UnauthorizedError("Нужно войти в аккаунт")
    if not team.is_active:
        raise ForbiddenError("Команда сейчас неактивна")
    return team


async def require_admin(team: Team) -> Team:
    if not team.is_admin:
        raise ForbiddenError("Только для администраторов")
    return team


async def require_player(team: Team) -> Team:
    if team.is_admin:
        raise ForbiddenError("Администратор не может сдавать задания команды")
    return team
