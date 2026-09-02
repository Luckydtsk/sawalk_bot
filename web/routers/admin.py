from __future__ import annotations

import csv
from io import StringIO

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from core.files import find_reference_answer_photo
from core.kinds import KIND_LABELS, PuzzleKind, kind_from_flags, parse_kind
from core.repositories.puzzle import get_puzzle_by_flags
from core.repositories.statistics import list_pending_with_team
from core.repositories.team import get_team_by_id
from core.services.admin_accounts import (
    accounts,
    audit_entries,
    create_account,
    reset_password,
    update_account,
)
from core.services.bereal import create_announcement, start_bereal
from core.services.leaderboard import leaderboard
from core.services.review import review_answer
from web.deps import current_admin, get_session
from web.schemas import AccountCreate, AccountUpdate, AnnouncementIn, PasswordReset, TeamOut

router = APIRouter(prefix="/api/admin", tags=["admin"])


async def _admin(request: Request, session: AsyncSession):
    return await current_admin(session, request.session.get("team_id"))


def _kind_filters(kind: str | None) -> dict:
    if not kind:
        return {}
    parsed = parse_kind(kind)
    flags = {
        "is_contributor": parsed == PuzzleKind.contributor,
        "is_graffiti": parsed == PuzzleKind.graffiti,
        "is_bereal": parsed == PuzzleKind.bereal,
    }
    return flags


@router.get("/reviews")
async def pending_reviews(
    request: Request,
    team_id: int | None = Query(default=None),
    kind: str | None = Query(default=None),
    session: AsyncSession = Depends(get_session),
):
    await _admin(request, session)
    flags = _kind_filters(kind)
    rows = await list_pending_with_team(session, team_id=team_id, **flags)
    items = []
    for stat, team in rows:
        kind_enum = kind_from_flags(
            is_contributor=stat.is_contributor,
            is_graffiti=stat.is_graffiti,
            is_bereal=stat.is_bereal,
        )
        puzzle = None
        if not stat.is_bereal:
            puzzle = await get_puzzle_by_flags(
                session,
                stat.puzzle_number,
                is_contributor=stat.is_contributor,
                is_graffiti=stat.is_graffiti,
                is_bereal=False,
            )
        reference = find_reference_answer_photo(
            stat.puzzle_number,
            is_contributor=stat.is_contributor,
            is_graffiti=stat.is_graffiti,
            is_bereal=stat.is_bereal,
        )
        items.append(
            {
                "id": stat.id,
                "team_id": team.id,
                "team_title": team.title,
                "team_login": team.login,
                "kind": kind_enum.value,
                "kind_label": KIND_LABELS[kind_enum],
                "puzzle_number": stat.puzzle_number,
                "answer_text": stat.answer_text,
                "is_hint": stat.is_hint,
                "photo_url": f"/api/media/answer/{stat.id}",
                "puzzle_text": puzzle.text if puzzle else None,
                "correct_answer": puzzle.answer if puzzle else None,
                "reference_photo_url": (
                    f"/api/media/reference/{kind_enum.value}/{stat.puzzle_number}"
                    if reference
                    else None
                ),
                "bereal_reference_url": (
                    f"/api/media/bereal/{stat.puzzle_number}" if stat.is_bereal else None
                ),
            }
        )
    return {"items": items}


@router.post("/reviews/{statistics_id}/approve")
async def approve(
    statistics_id: int,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    admin = await _admin(request, session)
    return await review_answer(session, admin, statistics_id, is_true=True)


@router.post("/reviews/{statistics_id}/reject")
async def reject(
    statistics_id: int,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    admin = await _admin(request, session)
    return await review_answer(session, admin, statistics_id, is_true=False)


@router.post("/bereal")
async def create_bereal(
    request: Request,
    photo: UploadFile = File(...),
    condition: str = Form(...),
    duration_seconds: int = Form(300),
    session: AsyncSession = Depends(get_session),
):
    admin = await _admin(request, session)
    data = await photo.read()
    round_ = await start_bereal(
        session,
        admin,
        condition=condition,
        photo_bytes=data,
        content_type=photo.content_type,
        duration_seconds=duration_seconds,
    )
    return {
        "ok": True,
        "round_id": round_.id,
        "ends_at": round_.ends_at.isoformat(),
        "duration_seconds": round_.duration_seconds,
    }


@router.post("/announcements")
async def announce(
    payload: AnnouncementIn,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    admin = await _admin(request, session)
    item = await create_announcement(session, admin, payload.text)
    return {"ok": True, "id": item.id}


@router.get("/teams")
async def get_teams(
    request: Request,
    admins: bool | None = Query(default=None),
    session: AsyncSession = Depends(get_session),
):
    await _admin(request, session)
    teams = await accounts(session, admins=admins)
    return {
        "items": [
            TeamOut(
                id=team.id,
                title=team.title,
                login=team.login,
                is_admin=team.is_admin,
                is_active=team.is_active,
            ).model_dump()
            for team in teams
        ]
    }


@router.post("/teams")
async def post_team(
    payload: AccountCreate,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    admin = await _admin(request, session)
    team = await create_account(
        session,
        admin,
        title=payload.title,
        login=payload.login,
        password=payload.password,
        is_admin=payload.is_admin,
    )
    return TeamOut(
        id=team.id,
        title=team.title,
        login=team.login,
        is_admin=team.is_admin,
        is_active=team.is_active,
    )


@router.patch("/teams/{team_id}")
async def patch_team(
    team_id: int,
    payload: AccountUpdate,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    admin = await _admin(request, session)
    team = await update_account(
        session,
        admin,
        team_id,
        title=payload.title,
        is_active=payload.is_active,
        is_admin=payload.is_admin,
    )
    return TeamOut(
        id=team.id,
        title=team.title,
        login=team.login,
        is_admin=team.is_admin,
        is_active=team.is_active,
    )


@router.post("/teams/{team_id}/reset-password")
async def post_reset_password(
    team_id: int,
    payload: PasswordReset,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    admin = await _admin(request, session)
    await reset_password(session, admin, team_id, payload.password)
    return {"ok": True}


@router.get("/audit")
async def get_audit(
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    await _admin(request, session)
    entries = await audit_entries(session)
    result = []
    for entry in entries:
        actor = await get_team_by_id(session, entry.actor_id) if entry.actor_id else None
        result.append(
            {
                "id": entry.id,
                "action": entry.action,
                "details": entry.details,
                "created_at": entry.created_at.isoformat() if entry.created_at else None,
                "actor": actor.title if actor else None,
                "actor_login": actor.login if actor else None,
            }
        )
    return {"items": result}


@router.get("/leaderboard.csv")
async def export_csv(
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    await _admin(request, session)
    scores = await leaderboard(session)
    buffer = StringIO()
    buffer.write("\ufeff")
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "Место",
            "Команда",
            "Логин",
            "Обычные",
            "Партнёры",
            "Тренажёры",
            "Бирилы",
            "Сумма",
        ]
    )
    for index, item in enumerate(scores, start=1):
        writer.writerow(
            [
                index,
                item.title,
                item.login,
                sum(cell.points or 0 for cell in item.standart),
                sum(cell.points or 0 for cell in item.contributor),
                sum(cell.points or 0 for cell in item.graffiti),
                sum(cell.points or 0 for cell in item.bereal),
                item.total,
            ]
        )
    return Response(
        content=buffer.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="sawalk_leaderboard.csv"'},
    )
