import asyncio
import logging

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, Update
from telegram.error import BadRequest, NetworkError, RetryAfter, TimedOut
from telegram.ext import ContextTypes

logger = logging.getLogger(__name__)

from bot.config import settings
from bot.handlers.auth import (
    ADMIN_ID,
    REVIEW_MESSAGES_BY_STAT_ID,
    TEAMS_ID,
    admin_display_name,
    find_team_chat_id,
    log_team_action,
    login_required,
    team_required,
)
from bot.keyboards.common import get_menu_buttons
from bot.keyboards.puzzle import (
    apply_submission_status_to_keyboard,
    create_keyboard_list,
    edit_puzzle_button,
    puzzle_number_fits,
)
from bot.services.chat_lock import chat_lock
from bot.services.media_group_service import send_hint_photos
from bot.services.puzzle_service import get_puzzle
from bot.services.statistics_service import add_statistics, get_puzzle_submission_status, update_statistics
from bot.services.review_dispatch import puzzle_kind_label, schedule_review_to_admins
from bot.services.team_answer_storage import save_team_answer_photo
from repositories.statistics_repository import get_statistics_with_team
from domain.database import async_session

STANDART_PUZZLE_COUNT = settings.standart_puzzle_count
CONTRIBUTOR_PUZZLE_COUNT = settings.contributor_puzzle_count
GRAFFITI_PUZZLE_COUNT = settings.graffiti_puzzle_count
COUNT_PUZZLE_IN_ROW = settings.count_puzzle_in_row

PUZZLE_PHOTO_PATH = settings.puzzle_photo_path
PUZZLE_TYPE_CONTRIBUTOR = settings.puzzle_type_contributor
PUZZLE_TYPE_STANDART = settings.puzzle_type_standart
PUZZLE_TYPE_GRAFFITI = settings.puzzle_type_graffiti
PUZZLE_TYPE_BEREAL = settings.puzzle_type_bereal

TEAM_MENU_BUTTONS = [["Загадки", "Загадки от партнёров", "Граффити"], ["БИРИЛ"], ["Выйти из аккаунта команды"]]


async def _save_answer_photo(photo, team_login: str, puzzle_kind: str, puzzle_number: int):
    file = await photo.get_file()
    return await save_team_answer_photo(file, team_login, puzzle_kind, puzzle_number)


def _hint_key(chat_id: int, puzzle_number, puzzle_kind: str) -> str:
    """Вид загадки обязателен: номера у обычных, партнёрских и граффити пересекаются."""
    return f"{chat_id}_{puzzle_kind}_{puzzle_number}_hint"


async def _build_team_puzzle_keyboard(
    team_db_id: int,
    puzzle_count: int,
    *,
    is_contributor: bool,
    is_graffiti: bool,
    is_bereal: bool = False,
) -> list:
    keyboard = create_keyboard_list(puzzle_count, COUNT_PUZZLE_IN_ROW)
    status_map = await get_puzzle_submission_status(
        team_db_id,
        is_contributor,
        is_graffiti,
        is_bereal,
        async_session(),
    )
    return apply_submission_status_to_keyboard(
        status_map,
        puzzle_count,
        COUNT_PUZZLE_IN_ROW,
        keyboard,
    )


async def _sync_team_keyboard_after_review(
    context: ContextTypes.DEFAULT_TYPE,
    stat,
    team,
) -> None:
    """Команде не показываем вердикт, только значок «оценено»."""
    if stat.is_bereal:
        return

    team_chat_id = find_team_chat_id(team.id)
    if team_chat_id is None:
        return

    if stat.is_graffiti:
        puzzle_count = GRAFFITI_PUZZLE_COUNT
        stat_kind = PUZZLE_TYPE_GRAFFITI
    elif stat.is_contributor:
        puzzle_count = CONTRIBUTOR_PUZZLE_COUNT
        stat_kind = PUZZLE_TYPE_CONTRIBUTOR
    else:
        puzzle_count = STANDART_PUZZLE_COUNT
        stat_kind = PUZZLE_TYPE_STANDART

    # Клавиатуру меняем только если команда сейчас в этом же меню: иначе её puzzle_type
    # (он в user_data команды, а мы в контексте админа) разойдётся с показанными кнопками.
    team_data = context.application.user_data.get(team_chat_id) or {}
    team_menu_kind = team_data.get(f"puzzle_type_{team_chat_id}")

    keyboard = None
    if team_menu_kind == stat_kind:
        keyboard = await _build_team_puzzle_keyboard(
            team.id,
            puzzle_count,
            is_contributor=stat.is_contributor,
            is_graffiti=stat.is_graffiti,
        )

    kind_label = puzzle_kind_label(stat)
    try:
        await context.bot.send_message(
            chat_id=team_chat_id,
            text=f"Ответ на {kind_label} №{stat.puzzle_number} проверен ✅",
            reply_markup=(
                ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=False)
                if keyboard is not None
                else None
            ),
        )
    except Exception:
        logger.exception(
            "Не удалось обновить клавиатуру команды id=%s после проверки statistics_id=%s",
            team.id,
            stat.id,
        )


async def _telegram_call(factory, *, retries: int = 2):
    """Повтор при flood/timeout: иначе клик команды теряется, а хендлер падает."""
    last_error: Exception | None = None
    for attempt in range(retries + 1):
        try:
            return await factory()
        except RetryAfter as error:
            last_error = error
            delay = float(getattr(error, "retry_after", 1)) + 0.3
            logger.warning("Telegram flood, жду %.1f с (попытка %s)", delay, attempt + 1)
            await asyncio.sleep(delay)
        except (TimedOut, NetworkError) as error:
            last_error = error
            if attempt >= retries:
                break
            logger.warning("Сетевой сбой Telegram, повтор %s: %s", attempt + 1, error)
            await asyncio.sleep(1)
    raise last_error


async def clear_previous_inline_keyboard(update: Update, context: ContextTypes.DEFAULT_TYPE, chat_id: int):
    puzzle_id_key = f"puzzle_id_{chat_id}"
    old_puzzle_id = context.user_data.get(puzzle_id_key)

    for key in list(context.user_data.keys()):
        if not key.startswith(f"puzzle_msg_{chat_id}_"):
            continue
        message_id = context.user_data.pop(key, None)
        if message_id is None:
            continue
        try:
            await context.bot.edit_message_reply_markup(
                chat_id=chat_id,
                message_id=message_id,
                reply_markup=None,
            )
        except Exception:
            pass

    if old_puzzle_id is not None:
        context.user_data.pop(puzzle_id_key, None)


@team_required
async def button_puzzle_click(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    log_team_action(chat_id, "открыла меню обычных загадок")
    context.user_data.pop(f"puzzle_id_{chat_id}", None)
    context.user_data.pop(f"allow_bereal_{chat_id}", None)
    context.user_data[f"puzzle_type_{chat_id}"] = PUZZLE_TYPE_STANDART

    standart_keyboard = await _build_team_puzzle_keyboard(
        TEAMS_ID[chat_id][0],
        STANDART_PUZZLE_COUNT,
        is_contributor=False,
        is_graffiti=False,
    )

    await update.message.reply_text(
        "Вот ваши загадки",
        reply_markup=ReplyKeyboardMarkup(standart_keyboard, resize_keyboard=True, one_time_keyboard=False),
    )


@team_required
async def button_back(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    async with chat_lock(chat_id):
        log_team_action(chat_id, "вернулась в главное меню")
        context.user_data.pop(f"allow_bereal_{chat_id}", None)
        await clear_previous_inline_keyboard(update, context, chat_id)
        await _telegram_call(
            lambda: update.message.reply_text(
                text="Вы вернулись в главное меню",
                reply_markup=get_menu_buttons(TEAM_MENU_BUTTONS),
            )
        )


@team_required
async def load_puzzle_click(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    async with chat_lock(chat_id):
        await clear_previous_inline_keyboard(update, context, chat_id)
        context.user_data.pop(f"allow_answer_{chat_id}", None)

        button_text_data = update.message.text.split(" ")
        try:
            await _telegram_call(lambda: update.message.delete())
        except Exception:
            pass
        puzzle_id = int(button_text_data[0])
        context.user_data[f"puzzle_id_{chat_id}"] = puzzle_id

        puzzle_type = context.user_data.get(f"puzzle_type_{chat_id}")
        puzzle_type_text = ""
        keyboard = []

        if puzzle_type == PUZZLE_TYPE_GRAFFITI:
            kind = PUZZLE_TYPE_GRAFFITI
            keyboard = [
                [InlineKeyboardButton("Отправить фото граффити 🎨", callback_data=f"graffiti_{chat_id}_{puzzle_id}_{kind}")]
            ]
            puzzle_type_text = "Граффити"
        elif puzzle_type == PUZZLE_TYPE_CONTRIBUTOR:
            kind = PUZZLE_TYPE_CONTRIBUTOR
            keyboard = [[InlineKeyboardButton("Отправить ответ 🎯", callback_data=f"answer_{chat_id}_{puzzle_id}_{kind}")]]
            puzzle_type_text = "Загадка партнёра"
        else:
            kind = PUZZLE_TYPE_STANDART
            keyboard = [
                [InlineKeyboardButton("Отправить ответ 🎯", callback_data=f"answer_{chat_id}_{puzzle_id}_{kind}")],
                [InlineKeyboardButton("Получить подсказку 💡", callback_data=f"hint_{chat_id}_{puzzle_id}_{kind}")],
            ]
            puzzle_type_text = "Обычная"

        sent_message = await _telegram_call(
            lambda: context.bot.send_message(
                chat_id=chat_id,
                text=f"{puzzle_type_text} № {puzzle_id}",
                reply_markup=InlineKeyboardMarkup(keyboard),
            )
        )
        context.user_data[f"puzzle_msg_{chat_id}_{puzzle_id}"] = sent_message.message_id
        log_team_action(chat_id, f"выбрала {puzzle_type_text} под номером {puzzle_id}")


@team_required
async def handle_photo_with_caption(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id

    message = update.effective_message
    if message is None or not message.photo:
        return

    async with chat_lock(chat_id):
        photo = message.photo[-1]
        caption = message.caption
        puzzle_id_by_chat_id = context.user_data.get(f"puzzle_id_{chat_id}")
        allow_answer = context.user_data.get(f"allow_answer_{chat_id}", False)

        if context.user_data.get(f"allow_bereal_{chat_id}"):
            await context.bot.send_message(
                chat_id=chat_id,
                text="Для бирила нужно обычное фото из галереи без подписи. Пришлите снимок ещё раз без текста.",
            )
            log_team_action(chat_id, "отправила бирил с подписью")
            return

        if puzzle_id_by_chat_id is None or not allow_answer:
            await context.bot.send_message(chat_id=chat_id, text="Похоже вы отправили ответ 📌, не выбрав опцию загадки 👀")
            log_team_action(chat_id, "отправила ответ без выбора опции")
            return

        is_graffiti = context.user_data.get(f"puzzle_type_{chat_id}") == PUZZLE_TYPE_GRAFFITI
        if is_graffiti is True:
            await context.bot.send_message(
                chat_id=chat_id,
                text="Похоже вы отправили фото граффити с подписью 🧐, пришлите только фото без текста 🚫✍️",
            )
            log_team_action(chat_id, "граффити с текстом")
            return

        context.user_data.pop(f"allow_answer_{chat_id}", None)
        context.user_data.pop(f"puzzle_id_{chat_id}", None)
        is_contributor = context.user_data.get(f"puzzle_type_{chat_id}") == PUZZLE_TYPE_CONTRIBUTOR
        puzzle_type_text = "партнёрскую" if is_contributor else "обычную"
        puzzle_type = "contributor" if is_contributor else "standart"
        puzzle_count = CONTRIBUTOR_PUZZLE_COUNT if is_contributor else STANDART_PUZZLE_COUNT
        puzzle_number = int(puzzle_id_by_chat_id)

        if not puzzle_number_fits(puzzle_number, puzzle_count):
            await context.bot.send_message(
                chat_id=chat_id,
                text=(
                    f"Загадки №{puzzle_number} нет в списке {puzzle_type_text} загадок 🤔. "
                    "Откройте нужное меню и выберите загадку заново."
                ),
            )
            log_team_action(
                chat_id,
                f"отправила ответ на {puzzle_type_text} загадку №{puzzle_number} — номера нет в этом меню",
            )
            return

        is_hint = context.user_data.pop(_hint_key(chat_id, puzzle_number, puzzle_type), None) is not None

        try:
            empty_keyboard = await _build_team_puzzle_keyboard(
                TEAMS_ID[chat_id][0],
                puzzle_count,
                is_contributor=is_contributor,
                is_graffiti=is_graffiti,
            )
            statistics_id = await add_statistics(
                TEAMS_ID[chat_id][0],
                puzzle_number,
                False,
                is_hint,
                is_contributor,
                False,
                is_graffiti,
                False,
                async_session(),
                answer_text=caption,
            )
        except Exception:
            context.user_data[f"allow_answer_{chat_id}"] = True
            context.user_data[f"puzzle_id_{chat_id}"] = puzzle_id_by_chat_id
            if is_hint:
                context.user_data[_hint_key(chat_id, puzzle_number, puzzle_type)] = True
            raise

        log_team_action(chat_id, f'отправила ответ "{caption}" на {puzzle_type_text} загадку №{puzzle_number}')
        keyboard_with_new_answer = edit_puzzle_button(puzzle_number, COUNT_PUZZLE_IN_ROW, empty_keyboard)
        await context.bot.send_message(
            chat_id=chat_id,
            text=f"Ваш ответ на {puzzle_type_text} загадку {puzzle_number} принят!",
            reply_markup=ReplyKeyboardMarkup(keyboard_with_new_answer, resize_keyboard=True, one_time_keyboard=False),
        )

        schedule_review_to_admins(
            context,
            async_session,
            statistics_id,
            photo_file_id=photo.file_id,
            answer_caption=caption,
            save_photo_job=lambda: _save_answer_photo(photo, TEAMS_ID[chat_id][2], puzzle_type, puzzle_number),
        )


@team_required
async def button_puzzle_contributor_click(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    log_team_action(chat_id, "открыла меню партнёрских загадок")
    context.user_data.pop(f"puzzle_id_{chat_id}", None)
    context.user_data.pop(f"allow_bereal_{chat_id}", None)
    context.user_data[f"puzzle_type_{chat_id}"] = PUZZLE_TYPE_CONTRIBUTOR

    contributor_keyboard = await _build_team_puzzle_keyboard(
        TEAMS_ID[chat_id][0],
        CONTRIBUTOR_PUZZLE_COUNT,
        is_contributor=True,
        is_graffiti=False,
    )

    await update.message.reply_text(
        "Вот ваши загадки партнёров",
        reply_markup=ReplyKeyboardMarkup(contributor_keyboard, resize_keyboard=True, one_time_keyboard=False),
    )


@team_required
async def handle_text_without_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(text="Неизвестный текст, похоже, что вы прислали ответ без фото 🧐, попробуйте снова")


def _unsupported_media_kind(message) -> str:
    if message is None:
        return "медиа"
    if message.video:
        return "видео"
    if message.animation:
        return "гифка"
    if message.video_note:
        return "круглое видео"
    if message.sticker:
        return "стикер"
    if message.document:
        name = message.document.file_name or message.document.mime_type or "файл"
        return f"файл ({name})"
    if message.voice:
        return "голосовое"
    if message.audio:
        return "аудио"
    return "медиа"


async def handle_unsupported_answer_media(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    if chat_id not in TEAMS_ID:
        return

    message = update.effective_message
    kind = _unsupported_media_kind(message)

    async with chat_lock(chat_id):
        allow_answer = context.user_data.get(f"allow_answer_{chat_id}", False)
        allow_bereal = context.user_data.get(f"allow_bereal_{chat_id}", False)
        if not allow_answer and not allow_bereal:
            return

        puzzle_type = context.user_data.get(f"puzzle_type_{chat_id}")
        if puzzle_type in (PUZZLE_TYPE_GRAFFITI, PUZZLE_TYPE_BEREAL):
            text = (
                "Не тот формат 📎. Нужно обычное фото из галереи без подписи — "
                "не видео, не гифка и не файл. Отправьте снимок как фото, а не как документ."
            )
        else:
            text = (
                "Не тот формат 📎. Нужно обычное фото из галереи с подписью-ответом — "
                "не видео, не гифка и не файл. Отправьте снимок как фото, а не как документ."
            )

        if message:
            await message.reply_text(text)
        else:
            await context.bot.send_message(chat_id=chat_id, text=text)
        log_team_action(chat_id, f"отправила ответ неверного формата ({kind})")


async def _answer_callback_query(
    query,
    text: str | None = None,
    *,
    show_alert: bool = False,
) -> None:
    try:
        await query.answer(text=text, show_alert=show_alert)
    except BadRequest as error:
        message = str(error).lower()
        if "query is too old" in message or "query id is invalid" in message:
            logger.debug("Просроченный callback: %s", error)
            return
        raise
    except (TimedOut, NetworkError) as error:
        logger.warning("Не удалось ответить на callback (сеть): %s", error)


@login_required
async def button_callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    data = query.data.split("_")
    action = data[0]
    admin_chat_id = update.effective_chat.id

    if action in ("approve", "reject"):
        if admin_chat_id not in ADMIN_ID:
            await _answer_callback_query(query, "Только для администраторов", show_alert=True)
            return

        is_true = action == "approve"
        statistics_id = None
        if len(data) == 2:
            statistics_id = int(data[1])
        elif len(data) >= 5:
            statistics_id = int(data[4])

        if statistics_id is None:
            await _answer_callback_query(
                query,
                "Старая кнопка, нажмите «Непроверенные ответы»",
                show_alert=True,
            )
            return

        stat_team = await get_statistics_with_team(statistics_id, async_session())
        if stat_team is None:
            await _answer_callback_query(query, "Ответ не найден в базе", show_alert=True)
            return

        await _answer_callback_query(query)

        stat, team = stat_team
        updated = await update_statistics(statistics_id, is_true, async_session())
        if not updated:
            try:
                await context.bot.send_message(
                    chat_id=admin_chat_id,
                    text="Ответ уже проверен другим админом.",
                )
            except Exception:
                pass
            return

        status_text = "✅ Верно" if is_true else "❌ Неверно"
        approver = admin_display_name(admin_chat_id)
        kind_label = puzzle_kind_label(stat)
        new_text = (
            f"{kind_label} загадку № {stat.puzzle_number} у команды {team.title} "
            f"принял {approver}. Вердикт — {status_text}"
        )

        for chat_id_to_edit, message_id in REVIEW_MESSAGES_BY_STAT_ID.pop(statistics_id, []):
            try:
                await context.bot.edit_message_caption(
                    chat_id=chat_id_to_edit,
                    message_id=message_id,
                    caption=new_text,
                    reply_markup=None,
                )
            except Exception:
                try:
                    await context.bot.edit_message_text(
                        chat_id=chat_id_to_edit,
                        message_id=message_id,
                        text=new_text,
                        reply_markup=None,
                    )
                except Exception:
                    pass

        log_team_action(
            admin_chat_id,
            f'{"принял" if is_true else "отклонил"} ответ команды "{team.title}" '
            f"на {kind_label} загадку №{stat.puzzle_number}",
        )
        await _sync_team_keyboard_after_review(context, stat, team)
        return

    await _answer_callback_query(query)

    if len(data) < 2:
        return
    user_id = int(data[1])
    if action == "login":
        return
    if len(data) < 3:
        return
    if user_id not in TEAMS_ID:
        return

    async with chat_lock(user_id):
        await _handle_team_puzzle_callback(update, context, data, action, user_id)


async def _handle_team_puzzle_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    data: list[str],
    action: str,
    user_id: int,
) -> None:
    query = update.callback_query
    puzzle_id = int(data[2])
    # вид загадки берём из самой кнопки: текущее меню могло смениться после её отправки
    puzzle_kind = data[3] if len(data) > 3 else None
    if puzzle_kind not in (PUZZLE_TYPE_STANDART, PUZZLE_TYPE_CONTRIBUTOR, PUZZLE_TYPE_GRAFFITI):
        # кнопка старого формата, без вида — работаем по текущему меню, как раньше
        puzzle_kind = context.user_data.get(f"puzzle_type_{user_id}")
    if action == "graffiti":
        # такая кнопка бывает только в меню граффити, даже если она старого формата
        puzzle_kind = PUZZLE_TYPE_GRAFFITI
    is_contributor = puzzle_kind == PUZZLE_TYPE_CONTRIBUTOR
    is_graffiti = puzzle_kind == PUZZLE_TYPE_GRAFFITI
    kind_suffix = f"_{puzzle_kind}" if puzzle_kind else ""

    if action == "hint":
        keyboard = [
            [InlineKeyboardButton("Да, получить подсказку 🧩", callback_data=f"yes_{user_id}_{puzzle_id}{kind_suffix}")],
            [InlineKeyboardButton("Нет", callback_data=f"no_{user_id}_{puzzle_id}{kind_suffix}")],
        ]
        sent_message = await _telegram_call(
            lambda: context.bot.send_message(
                chat_id=user_id,
                text=f"Вы точно хотите взять подсказку на загадку {puzzle_id}? 💡⚠️ Вы получите лишь половину баллов при правильном ответе",
                reply_markup=InlineKeyboardMarkup(keyboard),
            )
        )
        context.user_data[f"puzzle_msg_{user_id}_{puzzle_id}"] = sent_message.message_id

    elif action == "yes":
        await clear_previous_inline_keyboard(update, context, user_id)
        log_team_action(user_id, f"взяла подсказку на обычную загадку №{puzzle_id}")
        keyboard = [[InlineKeyboardButton("Отправить ответ 🎯", callback_data=f"answer_{user_id}_{puzzle_id}{kind_suffix}")]]
        keyboard_markup = InlineKeyboardMarkup(keyboard)
        puzzle = await get_puzzle(puzzle_id, is_contributor, async_session())
        if puzzle is None:
            await _telegram_call(
                lambda: context.bot.send_message(
                    chat_id=user_id,
                    text=f"Загадка №{puzzle_id} не найдена в базе. Обратитесь к организаторам.",
                )
            )
            return

        for key in list(context.user_data.keys()):
            if key.startswith(f"puzzle_msg_{user_id}_{puzzle_id}"):
                context.user_data.pop(key, None)

        hint_photos_sent = False
        try:
            if puzzle.is_hint_contains_photo:
                photo_message_ids = await send_hint_photos(
                    context.bot,
                    user_id,
                    PUZZLE_PHOTO_PATH,
                    puzzle_id,
                    puzzle.hint_text,
                    is_contributor,
                    reply_markup=keyboard_markup,
                )
                if photo_message_ids:
                    hint_photos_sent = True
                    for message_id in photo_message_ids:
                        context.user_data[f"puzzle_msg_{user_id}_{puzzle_id}_photo_{message_id}"] = message_id
                    context.user_data[f"puzzle_msg_{user_id}_{puzzle_id}"] = photo_message_ids[-1]
                else:
                    logger.warning(
                        "Фото подсказки не найдены для загадки №%s (contributor=%s) в %s/",
                        puzzle_id,
                        is_contributor,
                        PUZZLE_PHOTO_PATH,
                    )
        except Exception:
            logger.exception(
                "Не удалось отправить фото подсказки для загадки №%s",
                puzzle_id,
            )

        if not hint_photos_sent:
            if puzzle.hint_text:
                hint_text = f"Подсказка на загадку {puzzle_id}: {puzzle.hint_text}"
            else:
                hint_text = f"Подсказка на загадку {puzzle_id} была получена"

            sent_message = await _telegram_call(
                lambda: context.bot.send_message(
                    chat_id=user_id,
                    text=hint_text,
                    reply_markup=keyboard_markup,
                )
            )
            context.user_data[f"puzzle_msg_{user_id}_{puzzle_id}"] = sent_message.message_id

        hint_kind = PUZZLE_TYPE_CONTRIBUTOR if is_contributor else PUZZLE_TYPE_STANDART
        context.user_data[_hint_key(user_id, puzzle_id, hint_kind)] = True

    elif action == "no":
        keyboard = [
            [InlineKeyboardButton("Отправить ответ", callback_data=f"answer_{user_id}_{puzzle_id}{kind_suffix}")],
            [InlineKeyboardButton("Получить подсказку 💡", callback_data=f"hint_{user_id}_{puzzle_id}{kind_suffix}")],
        ]
        sent_message = await _telegram_call(
            lambda: context.bot.send_message(
                chat_id=user_id,
                text=f"Загадка номер - {puzzle_id}",
                reply_markup=InlineKeyboardMarkup(keyboard),
            )
        )
        context.user_data[f"puzzle_msg_{user_id}_{puzzle_id}"] = sent_message.message_id

    elif action == "answer":
        await clear_previous_inline_keyboard(update, context, user_id)
        await _telegram_call(
            lambda: context.bot.send_message(
                chat_id=user_id,
                text=f"Отправьте фото с ответом на Загадку № {puzzle_id}",
            )
        )
        context.user_data[f"allow_answer_{user_id}"] = True
        context.user_data[f"puzzle_id_{user_id}"] = f"{puzzle_id}"
        # фото придёт отдельным апдейтом, поэтому вид нужно зафиксировать здесь
        if puzzle_kind in (PUZZLE_TYPE_STANDART, PUZZLE_TYPE_CONTRIBUTOR):
            context.user_data[f"puzzle_type_{user_id}"] = puzzle_kind

    elif action == "graffiti":
        await clear_previous_inline_keyboard(update, context, user_id)
        await _telegram_call(
            lambda: context.bot.send_message(
                chat_id=user_id,
                text=f"Отправьте фото граффити № {puzzle_id}",
            )
        )
        context.user_data[f"allow_answer_{user_id}"] = True
        context.user_data[f"puzzle_id_{user_id}"] = f"{puzzle_id}"
        context.user_data[f"puzzle_type_{user_id}"] = PUZZLE_TYPE_GRAFFITI

    try:
        await query.delete_message()
    except BadRequest:
        pass


@team_required
async def handle_pending_puzzle(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        text="Ответ на эту загадку уже отправлен и ждёт проверки админом ⏳. Выберите другую.",
    )


@team_required
async def handle_sent_puzzle(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(text="Вы уже сдали эту загадку ✅. Выберите другую.")


@team_required
async def button_graffiti_click(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    log_team_action(chat_id, "открыла меню граффити")
    context.user_data.pop(f"puzzle_id_{chat_id}", None)
    context.user_data.pop(f"allow_bereal_{chat_id}", None)
    context.user_data[f"puzzle_type_{chat_id}"] = PUZZLE_TYPE_GRAFFITI

    graffiti_keyboard = await _build_team_puzzle_keyboard(
        TEAMS_ID[chat_id][0],
        GRAFFITI_PUZZLE_COUNT,
        is_contributor=False,
        is_graffiti=True,
    )

    await update.message.reply_text(
        "Вот граффити — сфотографируйте каждое как на эталоне",
        reply_markup=ReplyKeyboardMarkup(graffiti_keyboard, resize_keyboard=True, one_time_keyboard=False),
    )


button_trainers_click = button_graffiti_click
