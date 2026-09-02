from __future__ import annotations

import logging

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from core.errors import ConflictError, ValidationAppError
from core.events import broker
from core.files import save_team_answer_bytes
from core.kinds import KIND_LABELS, PuzzleKind, flags_from_kind
from core.repositories.game import add_audit, get_active_round
from core.repositories.hint import get_hint
from core.repositories.statistics import add_statistics, get_latest_submission
from core.services.puzzles import assert_can_submit, get_puzzle_or_404, submission_status
from domain.models import AuditLog, Statistics, Team

logger = logging.getLogger(__name__)


async def submit_puzzle_answer(
    session: AsyncSession,
    team: Team,
    *,
    kind: PuzzleKind,
    number: int,
    photo_bytes: bytes,
    content_type: str | None,
    answer_text: str | None,
) -> Statistics:
    await get_puzzle_or_404(session, kind, number)
    await assert_can_submit(session, team, kind, number)

    if kind == PuzzleKind.graffiti:
        if answer_text:
            raise ValidationAppError("Для тренажёра нужно только фото, без текста")
    else:
        if not (answer_text or "").strip():
            raise ValidationAppError("Нужно написать ответ")

    flags = flags_from_kind(kind)
    is_hint = False
    if kind == PuzzleKind.standart:
        hint = await get_hint(
            session,
            team.id,
            number,
            is_contributor=False,
            is_graffiti=False,
        )
        is_hint = hint is not None

    relative_path = str(
        save_team_answer_bytes(
            photo_bytes,
            team_login=team.login,
            kind=kind,
            puzzle_number=number,
            content_type=content_type,
        )
    )

    statistics = Statistics(
        team_id=team.id,
        puzzle_number=number,
        is_true=False,
        is_hint=is_hint,
        is_contributor=flags["is_contributor"],
        is_graffiti=flags["is_graffiti"],
        is_bereal=False,
        is_checked=False,
        answer_text=(answer_text or "").strip() or None,
        photo_path=relative_path,
    )
    try:
        await add_statistics(session, statistics)
    except IntegrityError as exc:
        raise ConflictError("Ответ уже отправлен и ждёт проверки") from exc

    session.add(
        AuditLog(
            actor_id=team.id,
            action="answer.submit",
            details=f"{KIND_LABELS[kind]} №{number}",
        )
    )
    await session.flush()
    logger.info(
        "Команда %s отправила ответ на %s №%s (statistics_id=%s)",
        team.login,
        kind.value,
        number,
        statistics.id,
    )
    await broker.publish(
        "answer.created",
        {
            "statistics_id": statistics.id,
            "team_id": team.id,
            "team_title": team.title,
            "kind": kind.value,
            "puzzle_number": number,
        },
    )
    return statistics


async def submit_bereal_answer(
    session: AsyncSession,
    team: Team,
    *,
    photo_bytes: bytes,
    content_type: str | None,
) -> Statistics:
    round_ = await get_active_round(session)
    if round_ is None:
        raise ValidationAppError("Сейчас нет активного бирила")

    latest = await get_latest_submission(
        session,
        team.id,
        round_.id,
        is_contributor=False,
        is_graffiti=False,
        is_bereal=True,
    )
    if latest is not None:
        raise ConflictError("Вы уже отправили бирил в этом раунде")

    relative_path = str(
        save_team_answer_bytes(
            photo_bytes,
            team_login=team.login,
            kind=PuzzleKind.bereal,
            puzzle_number=round_.id,
            content_type=content_type,
        )
    )
    statistics = Statistics(
        team_id=team.id,
        puzzle_number=round_.id,
        is_true=False,
        is_hint=False,
        is_contributor=False,
        is_graffiti=False,
        is_bereal=True,
        is_checked=False,
        photo_path=relative_path,
    )
    try:
        await add_statistics(session, statistics)
    except IntegrityError as exc:
        raise ConflictError("Вы уже отправили бирил в этом раунде") from exc

    await add_audit(
        session,
        AuditLog(actor_id=team.id, action="bereal.submit", details=f"раунд {round_.id}"),
    )
    await broker.publish(
        "answer.created",
        {
            "statistics_id": statistics.id,
            "team_id": team.id,
            "team_title": team.title,
            "kind": PuzzleKind.bereal.value,
            "puzzle_number": round_.id,
        },
    )
    return statistics


def public_status(stat: Statistics) -> str:
    return submission_status(stat)
