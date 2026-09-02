import logging
import re
from datetime import datetime
from pathlib import Path

from telegram import File

from bot.config import settings

logger = logging.getLogger(__name__)


def _safe_path_segment(name: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\s]', "_", name.strip())
    return cleaned or "unknown"


def find_latest_team_answer_photo(
    team_login: str,
    puzzle_kind: str,
    puzzle_number: int,
) -> Path | None:
    team_dir = Path(settings.team_answers_dir) / _safe_path_segment(team_login)
    if not team_dir.is_dir():
        return None
    candidates = sorted(
        team_dir.glob(f"{puzzle_kind}_puzzle_{puzzle_number}_*.jpg"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    return candidates[0] if candidates else None


async def save_team_answer_photo(
    file: File,
    team_login: str,
    puzzle_kind: str,
    puzzle_number: int,
) -> Path | None:
    try:
        team_dir = Path(settings.team_answers_dir) / _safe_path_segment(team_login)
        team_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{puzzle_kind}_puzzle_{puzzle_number}_{timestamp}.jpg"
        path = team_dir / filename
        await file.download_to_drive(custom_path=str(path))
        logger.info("Сохранён ответ команды %s: %s", team_login, path)
        return path
    except Exception:
        logger.exception("Не удалось сохранить фото ответа команды %s", team_login)
        return None
