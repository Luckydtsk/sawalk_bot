from __future__ import annotations

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from core.errors import ConflictError, ForbiddenError, NotFoundError, ValidationAppError
from core.files import find_hint_photo_paths
from core.kinds import KIND_LABELS, PuzzleKind, flags_from_kind
from core.repositories.hint import add_hint, get_hint, list_hint_numbers
from core.repositories.puzzle import get_puzzle_by_flags, list_puzzles_by_flags
from core.repositories.statistics import get_latest_submission, list_team_statistics
from domain.models import Puzzle, Statistics, Team, TeamHint


def submission_status(stat: Statistics | None) -> str:
    if stat is None:
        return "none"
    if not stat.is_checked:
        return "pending"
    return "approved" if stat.is_true else "rejected"


def team_visible_status(status: str) -> str:
    if status in {"approved", "rejected"}:
        return "submitted"
    return status


def can_submit(status: str) -> bool:
    return status == "none"


async def list_kind_cards(
    session: AsyncSession,
    team: Team,
    kind: PuzzleKind,
) -> list[dict]:
    flags = flags_from_kind(kind)
    puzzles = await list_puzzles_by_flags(session, **flags)
    stats = await list_team_statistics(session, team.id)
    latest: dict[int, Statistics] = {}
    for stat in stats:
        if (
            stat.is_contributor == flags["is_contributor"]
            and stat.is_graffiti == flags["is_graffiti"]
            and stat.is_bereal == flags["is_bereal"]
        ):
            latest[stat.puzzle_number] = stat
    hint_numbers = (
        await list_hint_numbers(
            session,
            team.id,
            is_contributor=False,
            is_graffiti=False,
        )
        if kind == PuzzleKind.standart
        else set()
    )
    cards = []
    for puzzle in puzzles:
        stat = latest.get(puzzle.puzzle_number)
        status = submission_status(stat)
        cards.append(
            {
                "number": puzzle.puzzle_number,
                "kind": kind.value,
                "kind_label": KIND_LABELS[kind],
                "status": team_visible_status(status),
                "can_submit": can_submit(status),
                "has_hint": puzzle.puzzle_number in hint_numbers,
                "hint_available": kind == PuzzleKind.standart,
                "weight": puzzle.weight,
            }
        )
    return cards


async def get_puzzle_or_404(session: AsyncSession, kind: PuzzleKind, number: int) -> Puzzle:
    flags = flags_from_kind(kind)
    puzzle = await get_puzzle_by_flags(session, number, **flags)
    if puzzle is None:
        raise NotFoundError("Загадка не найдена")
    return puzzle


async def take_hint(session: AsyncSession, team: Team, number: int) -> dict:
    puzzle = await get_puzzle_or_404(session, PuzzleKind.standart, number)
    existing = await get_hint(
        session,
        team.id,
        number,
        is_contributor=False,
        is_graffiti=False,
    )
    if existing is None:
        try:
            await add_hint(
                session,
                TeamHint(
                    team_id=team.id,
                    puzzle_number=number,
                    is_contributor=False,
                    is_graffiti=False,
                ),
            )
        except IntegrityError as exc:
            raise ConflictError("Подсказка уже получена") from exc

    photos = find_hint_photo_paths(number, False)
    return {
        "number": number,
        "text": puzzle.hint_text if puzzle.is_hint_contains_text or puzzle.hint_text else "",
        "has_photos": bool(photos) or puzzle.is_hint_contains_photo,
        "photo_count": len(photos),
        "warning": "Правильный ответ принесёт только половину баллов",
    }


async def hint_payload(session: AsyncSession, team: Team, number: int) -> dict:
    existing = await get_hint(
        session,
        team.id,
        number,
        is_contributor=False,
        is_graffiti=False,
    )
    if existing is None:
        raise ForbiddenError("Сначала получите подсказку")
    return await take_hint(session, team, number)


async def assert_can_submit(
    session: AsyncSession,
    team: Team,
    kind: PuzzleKind,
    number: int,
) -> Statistics | None:
    if kind == PuzzleKind.bereal:
        raise ValidationAppError("Для бирила используйте отдельный запрос")
    flags = flags_from_kind(kind)
    latest = await get_latest_submission(session, team.id, number, **flags)
    status = submission_status(latest)
    if not can_submit(status):
        if status == "pending":
            raise ConflictError("Ответ уже отправлен и ждёт проверки")
        raise ConflictError("Эта загадка уже сдана")
    return latest
