import asyncio
import logging
from pathlib import Path

from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes

from bot.config import settings
from bot.handlers.auth import ADMIN_ID, REVIEW_MESSAGES_BY_STAT_ID
from bot.services.admin_answer_reference import (
    build_answer_reference_block,
    truncate_telegram_caption,
)
from bot.services.team_answer_storage import find_latest_team_answer_photo
from domain.models import Statistics, Team
from repositories.statistics_repository import get_statistics_with_team, set_statistics_photo_path

logger = logging.getLogger(__name__)

# Путь эталона → file_id Telegram. Файл заливается один раз за запуск бота, дальше только id.
_reference_file_ids: dict[str, str] = {}
_reference_upload_locks: dict[str, asyncio.Lock] = {}


def _reference_cache_key(path: Path) -> str:
    stat = path.stat()
    return f"{path.resolve()}:{stat.st_mtime_ns}:{stat.st_size}"


def _reference_upload_lock(path: Path) -> asyncio.Lock:
    key = str(path.resolve())
    lock = _reference_upload_locks.get(key)
    if lock is None:
        lock = asyncio.Lock()
        _reference_upload_locks[key] = lock
    return lock


async def _send_reference_photo(
    context: ContextTypes.DEFAULT_TYPE,
    admin_chat_id: int,
    path: Path,
    *,
    caption: str,
    reply_to_message_id: int,
) -> None:
    """Первый раз файл уходит с диска, дальше тот же эталон — по file_id."""
    cache_key = _reference_cache_key(path)
    file_id = _reference_file_ids.get(cache_key)
    if file_id is None:
        async with _reference_upload_lock(path):
            file_id = _reference_file_ids.get(cache_key)
            if file_id is None:
                with path.open("rb") as reference_file:
                    sent = await context.bot.send_photo(
                        chat_id=admin_chat_id,
                        photo=reference_file,
                        caption=caption,
                        reply_to_message_id=reply_to_message_id,
                    )
                if sent.photo:
                    _reference_file_ids[cache_key] = sent.photo[-1].file_id
                return

    try:
        await context.bot.send_photo(
            chat_id=admin_chat_id,
            photo=file_id,
            caption=caption,
            reply_to_message_id=reply_to_message_id,
        )
    except Exception:
        logger.warning("file_id эталона не принят, заливаю файл заново: %s", path.name)
        _reference_file_ids.pop(cache_key, None)
        with path.open("rb") as reference_file:
            sent = await context.bot.send_photo(
                chat_id=admin_chat_id,
                photo=reference_file,
                caption=caption,
                reply_to_message_id=reply_to_message_id,
            )
        if sent.photo:
            _reference_file_ids[cache_key] = sent.photo[-1].file_id


def register_review_message(statistics_id: int, admin_chat_id: int, message_id: int) -> None:
    REVIEW_MESSAGES_BY_STAT_ID.setdefault(statistics_id, []).append((admin_chat_id, message_id))


def review_message_id_for_admin(statistics_id: int, admin_chat_id: int) -> int | None:
    for chat_id, message_id in REVIEW_MESSAGES_BY_STAT_ID.get(statistics_id, []):
        if chat_id == admin_chat_id:
            return message_id
    return None


def _stored_team_photo_path(stat: Statistics) -> Path | None:
    if not stat.photo_path:
        return None
    path = Path(stat.photo_path)
    return path if path.is_file() else None


def puzzle_kind_from_statistics(stat: Statistics) -> str:
    if stat.is_bereal:
        return settings.puzzle_type_bereal
    if stat.is_graffiti:
        return settings.puzzle_type_graffiti
    if stat.is_contributor:
        return settings.puzzle_type_contributor
    return settings.puzzle_type_standart


def puzzle_kind_label(stat: Statistics) -> str:
    if stat.is_bereal:
        return "бирил"
    if stat.is_graffiti:
        return "граффити"
    if stat.is_contributor:
        return "партнёрская"
    return "обычная"


def review_keyboard(statistics_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("✅ Да", callback_data=f"approve_{statistics_id}"),
                InlineKeyboardButton("❌ Нет", callback_data=f"reject_{statistics_id}"),
            ]
        ]
    )


async def _send_single_admin_review(
    context: ContextTypes.DEFAULT_TYPE,
    admin_chat_id: int,
    statistics_id: int,
    puzzle_number: int,
    *,
    caption: str,
    photo_file_id: str | None,
    team_photo_path: Path | None,
    reference_photo_path: Path | None = None,
) -> None:
    keyboard = review_keyboard(statistics_id)
    full_caption = truncate_telegram_caption(caption)

    if photo_file_id is not None:
        message = await context.bot.send_photo(
            chat_id=admin_chat_id,
            photo=photo_file_id,
            caption=full_caption,
            reply_markup=keyboard,
        )
    elif team_photo_path is not None:
        with team_photo_path.open("rb") as photo_file:
            message = await context.bot.send_photo(
                chat_id=admin_chat_id,
                photo=photo_file,
                caption=full_caption,
                reply_markup=keyboard,
            )
    else:
        message = await context.bot.send_message(
            chat_id=admin_chat_id,
            text=f"{full_caption}\n\n(фото ответа не найдено в {settings.team_answers_dir}/)",
            reply_markup=keyboard,
        )
    register_review_message(statistics_id, admin_chat_id, message.message_id)

    if reference_photo_path is not None:
        try:
            await _send_reference_photo(
                context,
                admin_chat_id,
                reference_photo_path,
                caption=f"Эталонное фото — загадка №{puzzle_number}",
                reply_to_message_id=message.message_id,
            )
        except Exception:
            logger.exception(
                "Не удалось отправить эталонное фото админу %s (загадка №%s)",
                admin_chat_id,
                puzzle_number,
            )


async def send_review_to_admins(
    context: ContextTypes.DEFAULT_TYPE,
    async_session_factory,
    stat: Statistics,
    team: Team,
    *,
    photo_file_id: str | None = None,
    answer_caption: str | None = None,
    resync: bool = False,
    target_admin_chat_ids: list[int] | None = None,
) -> None:
    kind = puzzle_kind_from_statistics(stat)
    kind_label = puzzle_kind_label(stat)
    prefix = "♻️ После перезапуска бота — проверьте ответ:\n" if resync else ""
    # при resync подпись в памяти не сохранилась, берём её из БД
    answer_text = answer_caption if answer_caption is not None else stat.answer_text
    answer_part = f"\nОтвет: {answer_text}" if answer_text else ""
    reference_photo_path = None
    if stat.is_bereal:
        rule_part = f"\n\nПравило:\n{answer_text}" if answer_text else ""
        caption = (
            f"{prefix}📸 Бирил — команда {team.title} ({team.login}), "
            f"ответ №{stat.puzzle_number}{rule_part}"
        )
    else:
        review_header = (
            f"{prefix}"
            f"Команда {team.title} ({team.login}) — {kind_label} загадка №{stat.puzzle_number}"
            f"{answer_part}"
        )
        reference_block, reference_photo_path = await build_answer_reference_block(
            async_session_factory,
            stat.puzzle_number,
            is_contributor=stat.is_contributor,
            is_graffiti=stat.is_graffiti,
            is_bereal=False,
        )
        caption = f"{review_header}\n\n{reference_block}"

    if resync:
        reference_photo_path = None

    team_photo_path = _stored_team_photo_path(stat) or find_latest_team_answer_photo(
        team.login, kind, stat.puzzle_number
    )
    if resync or photo_file_id is None:
        if team_photo_path is None:
            photo_file_id = None
    else:
        team_photo_path = None

    admin_chat_ids = (
        target_admin_chat_ids
        if target_admin_chat_ids is not None
        else list(ADMIN_ID)
    )

    async def _send_to_admin(admin_chat_id: int) -> None:
        try:
            await _send_single_admin_review(
                context,
                admin_chat_id,
                stat.id,
                stat.puzzle_number,
                caption=caption,
                photo_file_id=photo_file_id,
                team_photo_path=team_photo_path,
                reference_photo_path=reference_photo_path,
            )
        except Exception:
            logger.exception(
                "Не удалось отправить ответ на проверку админу %s (statistics_id=%s)",
                admin_chat_id,
                stat.id,
            )

    if admin_chat_ids:
        await asyncio.gather(*(_send_to_admin(admin_chat_id) for admin_chat_id in admin_chat_ids))


async def notify_admins_about_answer(
    context: ContextTypes.DEFAULT_TYPE,
    async_session_factory,
    statistics_id: int,
    *,
    photo_file_id: str | None = None,
    answer_caption: str | None = None,
    resync: bool = False,
    target_admin_chat_ids: list[int] | None = None,
) -> None:
    stat_team = await get_statistics_with_team(statistics_id, async_session_factory())
    if stat_team is None:
        logger.warning("notify_admins: statistics_id=%s не найден", statistics_id)
        return
    stat, team = stat_team
    await send_review_to_admins(
        context,
        async_session_factory,
        stat,
        team,
        photo_file_id=photo_file_id,
        answer_caption=answer_caption,
        resync=resync,
        target_admin_chat_ids=target_admin_chat_ids,
    )


def schedule_review_to_admins(
    context: ContextTypes.DEFAULT_TYPE,
    async_session_factory,
    statistics_id: int,
    *,
    photo_file_id: str | None,
    answer_caption: str | None = None,
    save_photo_job=None,
) -> None:
    """Отправка админам в фоне; команда не ждёт загрузку фото в Telegram."""

    async def _job() -> None:
        if save_photo_job is not None:
            try:
                saved_path = await save_photo_job()
                if saved_path is not None:
                    await set_statistics_photo_path(
                        statistics_id,
                        str(saved_path),
                        async_session_factory(),
                    )
            except Exception:
                logger.exception(
                    "Не удалось сохранить фото ответа в фоне (statistics_id=%s)",
                    statistics_id,
                )
        try:
            await notify_admins_about_answer(
                context,
                async_session_factory,
                statistics_id,
                photo_file_id=photo_file_id,
                answer_caption=answer_caption,
            )
        except Exception:
            logger.exception(
                "Не удалось отправить ответ на проверку админам (statistics_id=%s)",
                statistics_id,
            )

    context.application.create_task(_job())
