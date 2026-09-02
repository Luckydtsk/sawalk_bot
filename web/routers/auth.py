from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from core.repositories.game import latest_announcement
from core.services.auth import authenticate
from core.services.bereal import current_bereal
from core.services.puzzles import list_kind_cards
from core.kinds import PuzzleKind
from domain.models import Team
from web.deps import current_user, get_session
from web.schemas import LoginRequest, TeamOut

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _set_session(request: Request, team: Team) -> None:
    request.session.clear()
    request.session["team_id"] = team.id
    request.session["is_admin"] = team.is_admin


@router.post("/login")
async def login(
    payload: LoginRequest,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    team = await authenticate(session, payload.login, payload.password)
    _set_session(request, team)
    return {
        "team": TeamOut(
            id=team.id,
            title=team.title,
            login=team.login,
            is_admin=team.is_admin,
            is_active=team.is_active,
        ).model_dump()
    }


@router.post("/logout")
async def logout(request: Request):
    request.session.clear()
    return {"ok": True}


@router.get("/me")
async def me(
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    team = await current_user(session, request.session.get("team_id"))
    announcement = await latest_announcement(session)
    bereal = await current_bereal(session, team)
    payload = {
        "team": TeamOut(
            id=team.id,
            title=team.title,
            login=team.login,
            is_admin=team.is_admin,
            is_active=team.is_active,
        ).model_dump(),
        "announcement": (
            {"id": announcement.id, "text": announcement.text, "created_at": announcement.created_at.isoformat()}
            if announcement
            else None
        ),
        "bereal": bereal,
    }
    if not team.is_admin:
        payload["puzzles"] = {
            "standart": await list_kind_cards(session, team, PuzzleKind.standart),
            "contributor": await list_kind_cards(session, team, PuzzleKind.contributor),
            "graffiti": await list_kind_cards(session, team, PuzzleKind.graffiti),
        }
    return payload
