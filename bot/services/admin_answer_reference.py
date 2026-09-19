import logging
from pathlib import Path

from telegram.ext import ContextTypes

from bot.config import settings
from repositories.puzzle_repository import get_puzzle_by_flags

logger = logging.getLogger(__name__)

_STUB_ANSWER = "[заглушка — добавьте answer в БД или фото в photo_answer/]"
_STUB_RIDDLE = "[заглушка — добавьте text загадки в БД]"

TELEGRAM_CAPTION_LIMIT = 1024


def _photo_answer_root() -> Path:
    root = Path(settings.puzzle_answer_photo_path)
    if root.is_absolute():
        return root
    return Path(__file__).resolve().parents[2] / root


def _answer_photo_candidates(
    puzzle_number: int,
    *,
    is_contributor: bool,
    is_graffiti: bool,
    is_bereal: bool,
) -> list[Path]:
    root = _photo_answer_root()
    if is_bereal:
        names = [f"answer_bereal_{puzzle_number}.jpg"]
    else:
        contrib = int(is_contributor)
        graffiti = int(is_graffiti)
        names = [
            f"answer_{puzzle_number}_{contrib}_{graffiti}.jpg",
            f"answer_{puzzle_number}_{contrib}_{graffiti}.jpeg",
            f"answer_{puzzle_number}_{contrib}_{graffiti}.png",
        ]
    return [root / name for name in names]


def find_reference_answer_photo(
    puzzle_number: int,
    *,
    is_contributor: bool = False,
    is_graffiti: bool = False,
    is_bereal: bool = False,
) -> Path | None:
    for path in _answer_photo_candidates(
        puzzle_number,
        is_contributor=is_contributor,
        is_graffiti=is_graffiti,
        is_bereal=is_bereal,
    ):
        if path.is_file():
            return path
    return None


def _puzzle_kind_label(
    *,
    is_contributor: bool,
    is_graffiti: bool,
    is_bereal: bool,
) -> str:
    if is_bereal:
        return "бирил"
    if is_graffiti:
        return "граффити"
    if is_contributor:
        return "партнёрская"
    return "обычная"


def _reference_photo_stub_name(
    puzzle_number: int,
    *,
    is_contributor: bool,
    is_graffiti: bool,
    is_bereal: bool,
) -> str:
    if is_bereal:
        return f"answer_bereal_{puzzle_number}.jpg"
    return f"answer_{puzzle_number}_{int(is_contributor)}_{int(is_graffiti)}.jpg"


def truncate_telegram_caption(text: str, limit: int = TELEGRAM_CAPTION_LIMIT) -> str:
    if len(text) <= limit:
        return text
    return text[: limit - 1] + "…"


async def build_answer_reference_block(
    async_session_factory,
    puzzle_number: int,
    *,
    is_contributor: bool = False,
    is_graffiti: bool = False,
    is_bereal: bool = False,
) -> tuple[str, Path | None]:
    """Текст эталона и путь к эталонному фото (если есть на диске)."""
    kind = _puzzle_kind_label(
        is_contributor=is_contributor,
        is_graffiti=is_graffiti,
        is_bereal=is_bereal,
    )

    riddle_text = _STUB_RIDDLE
    answer_text = _STUB_ANSWER

    if not is_bereal:
        puzzle = await get_puzzle_by_flags(
            puzzle_number,
            is_contributor,
            is_graffiti,
            async_session_factory(),
        )
        if puzzle is not None:
            riddle_text = puzzle.text or _STUB_RIDDLE
            answer_text = puzzle.answer or _STUB_ANSWER

    reference_text = (
        f"📋 Эталон для проверки\n"
        f"Загадка №{puzzle_number} ({kind})\n\n"
        f"Текст загадки:\n{riddle_text}\n\n"
        f"Правильный ответ:\n{answer_text}"
    )

    photo_path = find_reference_answer_photo(
        puzzle_number,
        is_contributor=is_contributor,
        is_graffiti=is_graffiti,
        is_bereal=is_bereal,
    )
    if photo_path is None:
        stub_name = _reference_photo_stub_name(
            puzzle_number,
            is_contributor=is_contributor,
            is_graffiti=is_graffiti,
            is_bereal=is_bereal,
        )
        reference_text += (
            f"\n\n🖼 Фото эталона не найдено.\n"
            f"Положите файл в {settings.puzzle_answer_photo_path}/:\n"
            f"{stub_name}"
        )

    return reference_text, photo_path
