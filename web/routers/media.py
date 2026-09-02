from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from core.config import web_settings
from core.errors import ForbiddenError, NotFoundError
from core.files import find_hint_photo_paths, find_reference_answer_photo
from core.kinds import parse_kind
from core.repositories.game import get_round_by_id
from core.repositories.statistics import get_statistics_by_id
from web.deps import current_user, get_session

router = APIRouter(prefix="/api/media", tags=["media"])


def _send(path: Path) -> FileResponse:
    if not path.is_file():
        raise NotFoundError("Файл не найден")
    return FileResponse(path)


@router.get("/answer/{statistics_id}")
async def team_answer_photo(
    statistics_id: int,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    user = await current_user(session, request.session.get("team_id"))
    stat = await get_statistics_by_id(session, statistics_id)
    if stat is None or not stat.photo_path:
        raise NotFoundError("Фото ответа не найдено")
    if not user.is_admin and stat.team_id != user.id:
        raise ForbiddenError("Нельзя смотреть чужие ответы")
    stored = Path(stat.photo_path)
    root = Path(web_settings.team_answers_dir).resolve()
    candidate = stored.resolve() if stored.is_absolute() else (Path.cwd() / stored).resolve()
    if root not in candidate.parents and candidate != root:
        raise ForbiddenError("Недопустимый путь к файлу")
    return _send(candidate)


@router.get("/hint/{kind}/{number}/{index}")
async def hint_photo(
    kind: str,
    number: int,
    index: int,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    await current_user(session, request.session.get("team_id"))
    parsed = parse_kind(kind)
    paths = find_hint_photo_paths(number, parsed.value == "contributor")
    if index < 0 or index >= len(paths):
        raise NotFoundError("Фото подсказки не найдено")
    return _send(paths[index])


@router.get("/reference/{kind}/{number}")
async def reference_photo(
    kind: str,
    number: int,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    user = await current_user(session, request.session.get("team_id"))
    if not user.is_admin:
        raise ForbiddenError("Эталон доступен только администраторам")
    parsed = parse_kind(kind)
    path = find_reference_answer_photo(
        number,
        is_contributor=parsed.value == "contributor",
        is_graffiti=parsed.value == "graffiti",
        is_bereal=parsed.value == "bereal",
    )
    if path is None:
        raise NotFoundError("Эталонное фото не найдено")
    return _send(path)


@router.get("/bereal/{round_id}")
async def bereal_reference(
    round_id: int,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    await current_user(session, request.session.get("team_id"))
    round_ = await get_round_by_id(session, round_id)
    if round_ is None:
        raise NotFoundError("Раунд не найден")
    path = Path(round_.reference_photo_path)
    candidate = path.resolve() if path.is_absolute() else (Path.cwd() / path).resolve()
    root = Path(web_settings.bereal_photo_path).resolve()
    root.mkdir(parents=True, exist_ok=True)
    if root not in candidate.parents and candidate != root:
        raise ForbiddenError("Недопустимый путь к файлу")
    return _send(candidate)
