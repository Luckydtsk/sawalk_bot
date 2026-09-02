from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from core.errors import NotFoundError
from core.events import broker
from core.kinds import KIND_LABELS, kind_from_flags
from core.repositories.game import add_audit
from core.repositories.statistics import get_statistics_with_team, try_set_verdict
from core.repositories.team import get_team_by_id
from domain.models import AuditLog, Team


async def review_answer(
    session: AsyncSession,
    admin: Team,
    statistics_id: int,
    *,
    is_true: bool,
) -> dict:
    stat_team = await get_statistics_with_team(session, statistics_id)
    if stat_team is None:
        raise NotFoundError("Ответ не найден")
    stat, team = stat_team

    won = await try_set_verdict(
        session,
        statistics_id,
        is_true=is_true,
        reviewed_by_id=admin.id,
    )
    await session.refresh(stat)

    reviewer = admin
    if stat.reviewed_by_id and stat.reviewed_by_id != admin.id:
        other = await get_team_by_id(session, stat.reviewed_by_id)
        if other is not None:
            reviewer = other

    verdict = "accepted" if stat.is_true else "rejected"
    kind = kind_from_flags(
        is_contributor=stat.is_contributor,
        is_graffiti=stat.is_graffiti,
        is_bereal=stat.is_bereal,
    )
    payload = {
        "statistics_id": stat.id,
        "won": won,
        "already_reviewed": not won,
        "is_true": stat.is_true if stat.is_checked else None,
        "verdict": verdict if stat.is_checked else None,
        "reviewed_by": reviewer.title if stat.is_checked else None,
        "reviewed_by_login": reviewer.login if stat.is_checked else None,
        "team_id": team.id,
        "team_title": team.title,
        "kind": kind.value,
        "puzzle_number": stat.puzzle_number,
    }
    if won:
        await add_audit(
            session,
            AuditLog(
                actor_id=admin.id,
                action="answer.review",
                details=f"{KIND_LABELS[kind]} №{stat.puzzle_number} / {team.title}: {verdict}",
            ),
        )
        await broker.publish("answer.reviewed", payload)
        await broker.publish("leaderboard.changed", {"team_id": team.id})
    return payload
