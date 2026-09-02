from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from core.kinds import PuzzleKind, parse_kind
from core.services.answers import submit_bereal_answer, submit_puzzle_answer
from core.services.bereal import current_bereal
from core.services.leaderboard import leaderboard
from core.services.puzzles import hint_payload, list_kind_cards, take_hint
from web.deps import current_player, current_user, get_session

router = APIRouter(prefix="/api", tags=["team"])


async def _player(request: Request, session: AsyncSession):
    return await current_player(session, request.session.get("team_id"))


@router.get("/puzzles/{kind}")
async def puzzles(
    kind: str,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    team = await _player(request, session)
    return {"items": await list_kind_cards(session, team, parse_kind(kind))}


@router.post("/puzzles/{kind}/{number}/hint")
async def hint(
    kind: str,
    number: int,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    team = await _player(request, session)
    parsed = parse_kind(kind)
    if parsed is not PuzzleKind.standart:
        from core.errors import ValidationAppError

        raise ValidationAppError("Подсказка доступна только для обычных загадок")
    return await take_hint(session, team, number)


@router.get("/puzzles/{kind}/{number}/hint")
async def get_hint(
    kind: str,
    number: int,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    team = await _player(request, session)
    parsed = parse_kind(kind)
    if parsed is not PuzzleKind.standart:
        from core.errors import ValidationAppError

        raise ValidationAppError("Подсказка доступна только для обычных загадок")
    return await hint_payload(session, team, number)


@router.post("/puzzles/{kind}/{number}/answer")
async def answer(
    kind: str,
    number: int,
    request: Request,
    photo: UploadFile = File(...),
    text: str | None = Form(default=None),
    session: AsyncSession = Depends(get_session),
):
    team = await _player(request, session)
    data = await photo.read()
    stat = await submit_puzzle_answer(
        session,
        team,
        kind=parse_kind(kind),
        number=number,
        photo_bytes=data,
        content_type=photo.content_type,
        answer_text=text,
    )
    return {
        "ok": True,
        "statistics_id": stat.id,
        "status": "pending",
        "message": "Ответ принят и отправлен на проверку",
    }


@router.get("/bereal")
async def bereal_state(
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    team = await current_user(session, request.session.get("team_id"))
    return {"bereal": await current_bereal(session, team)}


@router.post("/bereal/answer")
async def bereal_answer(
    request: Request,
    photo: UploadFile = File(...),
    session: AsyncSession = Depends(get_session),
):
    team = await _player(request, session)
    data = await photo.read()
    stat = await submit_bereal_answer(
        session,
        team,
        photo_bytes=data,
        content_type=photo.content_type,
    )
    return {
        "ok": True,
        "statistics_id": stat.id,
        "status": "pending",
        "message": "Бирил отправлен",
    }


@router.get("/leaderboard")
async def get_leaderboard(
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    user = await current_user(session, request.session.get("team_id"))
    scores = await leaderboard(session)
    items = []
    for index, item in enumerate(scores, start=1):
        row = {
            "place": index,
            "team_id": item.team_id,
            "title": item.title,
            "total": item.total,
        }
        if user.is_admin:
            row.update(
                {
                    "login": item.login,
                    "standart": [cell.__dict__ for cell in item.standart],
                    "contributor": [cell.__dict__ for cell in item.contributor],
                    "graffiti": [cell.__dict__ for cell in item.graffiti],
                    "bereal": [cell.__dict__ for cell in item.bereal],
                }
            )
        items.append(row)
    return {"items": items}
