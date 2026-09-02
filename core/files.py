from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path

from core.config import web_settings
from core.errors import ValidationAppError
from core.kinds import PuzzleKind
from core.security import safe_join, safe_path_segment

logger = logging.getLogger(__name__)

ALLOWED_SIGNATURES = (
    (b"\xff\xd8\xff", ".jpg"),
    (b"\x89PNG\r\n\x1a\n", ".png"),
    (b"RIFF", ".webp"),
)
ALLOWED_CONTENT_TYPES = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}


def detect_image_extension(data: bytes, content_type: str | None) -> str:
    if not data:
        raise ValidationAppError("Пустой файл")
    for signature, ext in ALLOWED_SIGNATURES:
        if data.startswith(signature):
            if ext == ".webp" and (len(data) < 12 or data[8:12] != b"WEBP"):
                continue
            return ext
    raise ValidationAppError("Можно загружать только JPEG, PNG или WebP")


def max_upload_bytes() -> int:
    return web_settings.max_upload_mb * 1024 * 1024


def validate_upload(data: bytes, content_type: str | None) -> str:
    if len(data) > max_upload_bytes():
        raise ValidationAppError(f"Файл больше {web_settings.max_upload_mb} МБ")
    return detect_image_extension(data, content_type)


def _ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def save_team_answer_bytes(
    data: bytes,
    *,
    team_login: str,
    kind: PuzzleKind,
    puzzle_number: int,
    content_type: str | None = None,
) -> Path:
    ext = validate_upload(data, content_type)
    root = Path(web_settings.team_answers_dir)
    root.mkdir(parents=True, exist_ok=True)
    team_dir = _ensure_dir(safe_join(root, safe_path_segment(team_login)))
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{kind.value}_puzzle_{puzzle_number}_{timestamp}{ext}"
    path = safe_join(team_dir, filename)
    path.write_bytes(data)
    logger.info("Сохранён ответ команды %s: %s", team_login, path)
    return path


def save_bereal_reference_bytes(data: bytes, round_key: str, content_type: str | None = None) -> Path:
    ext = validate_upload(data, content_type)
    root = _ensure_dir(Path(web_settings.bereal_photo_path))
    filename = f"round_{safe_path_segment(round_key)}{ext}"
    path = safe_join(root, filename)
    path.write_bytes(data)
    return path


def find_hint_photo_paths(puzzle_number: int, is_contributor: bool) -> list[Path]:
    root = Path(web_settings.puzzle_photo_path)
    if not root.is_dir():
        return []
    contributor_flag = int(is_contributor)
    paths: list[Path] = []
    for image_path in sorted(root.glob("hint_*")):
        if image_path.suffix.lower() not in {".jpg", ".jpeg", ".png", ".gif", ".webp"}:
            continue
        parts = image_path.stem.split("_")
        if len(parts) < 4:
            continue
        try:
            photo_puzzle_number = int(parts[1])
            is_puzzle_contributor = int(parts[3])
        except ValueError:
            continue
        if photo_puzzle_number != puzzle_number or is_puzzle_contributor != contributor_flag:
            continue
        paths.append(image_path)
    return paths


def find_reference_answer_photo(
    puzzle_number: int,
    *,
    is_contributor: bool = False,
    is_graffiti: bool = False,
    is_bereal: bool = False,
) -> Path | None:
    root = Path(web_settings.puzzle_answer_photo_path)
    if is_bereal:
        names = [f"answer_bereal_{puzzle_number}.jpg", f"answer_bereal_{puzzle_number}.png"]
    else:
        contrib = int(is_contributor)
        graffiti = int(is_graffiti)
        names = [
            f"answer_{puzzle_number}_{contrib}_{graffiti}.jpg",
            f"answer_{puzzle_number}_{contrib}_{graffiti}.jpeg",
            f"answer_{puzzle_number}_{contrib}_{graffiti}.png",
            f"answer_{puzzle_number}_{contrib}_{graffiti}.webp",
        ]
    for name in names:
        path = root / name
        if path.is_file():
            return path
    return None
