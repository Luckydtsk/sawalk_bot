from __future__ import annotations

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from core.errors import ConflictError, NotFoundError, ValidationAppError
from core.repositories.game import add_audit, list_audit
from core.repositories.team import add_team, get_team_by_id, get_team_by_login, list_teams
from core.security import hash_password
from domain.models import AuditLog, Team


async def create_account(
    session: AsyncSession,
    admin: Team,
    *,
    title: str,
    login: str,
    password: str,
    is_admin: bool,
) -> Team:
    title = title.strip()
    login = login.strip()
    if not title or not login or not password:
        raise ValidationAppError("Название, логин и пароль обязательны")
    if await get_team_by_login(session, login) is not None:
        raise ConflictError("Такой логин уже занят")
    team = Team(
        title=title,
        login=login,
        password=hash_password(password),
        is_admin=is_admin,
        is_active=True,
    )
    try:
        await add_team(session, team)
    except IntegrityError as exc:
        raise ConflictError("Такой логин уже занят") from exc
    await add_audit(
        session,
        AuditLog(
            actor_id=admin.id,
            action="account.create",
            details=f"{'админ' if is_admin else 'команда'} {login}",
        ),
    )
    return team


async def update_account(
    session: AsyncSession,
    admin: Team,
    team_id: int,
    *,
    title: str | None = None,
    is_active: bool | None = None,
    is_admin: bool | None = None,
) -> Team:
    team = await get_team_by_id(session, team_id)
    if team is None:
        raise NotFoundError("Команда не найдена")
    if title is not None:
        if not title.strip():
            raise ValidationAppError("Название не может быть пустым")
        team.title = title.strip()
    if is_active is not None:
        team.is_active = is_active
    if is_admin is not None:
        team.is_admin = is_admin
    await add_audit(
        session,
        AuditLog(actor_id=admin.id, action="account.update", details=f"{team.login}"),
    )
    await session.flush()
    return team


async def reset_password(session: AsyncSession, admin: Team, team_id: int, password: str) -> None:
    if not password:
        raise ValidationAppError("Пароль не может быть пустым")
    team = await get_team_by_id(session, team_id)
    if team is None:
        raise NotFoundError("Команда не найдена")
    team.password = hash_password(password)
    await add_audit(
        session,
        AuditLog(actor_id=admin.id, action="password.reset", details=team.login),
    )
    await session.flush()


async def accounts(session: AsyncSession, *, admins: bool | None = None) -> list[Team]:
    return await list_teams(session, admins=admins)


async def audit_entries(session: AsyncSession):
    return await list_audit(session)
