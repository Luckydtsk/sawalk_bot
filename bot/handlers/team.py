from telegram import ReplyKeyboardMarkup, Update
from telegram.ext import ContextTypes

from bot.config import settings
import bot.handlers.admin as admin_handlers
from bot.handlers.auth import (
    ADMIN_ID,
    ADMIN_MESSAGE_ID,
    TEAMS_ID,
    account_login_for_chat,
    clear_chat_session_data,
    log_team_action,
    login_required,
    set_account_active,
    team_required,
)
from bot.keyboards.common import get_menu_buttons
from bot.handlers.puzzle import _build_team_puzzle_keyboard
from bot.keyboards.puzzle import edit_puzzle_button, puzzle_number_fits
from bot.services.chat_lock import chat_lock
from bot.services.statistics_service import add_statistics, get_next_bereal_number
from bot.services.review_dispatch import schedule_review_to_admins
from bot.services.team_answer_storage import save_team_answer_photo
from domain.database import async_session

PUZZLE_TYPE_GRAFFITI = settings.puzzle_type_graffiti
PUZZLE_TYPE_BEREAL = settings.puzzle_type_bereal
GRAFFITI_PUZZLE_COUNT = settings.graffiti_puzzle_count
COUNT_PUZZLE_IN_ROW = settings.count_puzzle_in_row

TEAM_MENU_BUTTONS = [["Загадки", "Загадки от партнёров", "Граффити"], ["БИРИЛ"], ["Выйти из аккаунта команды"]]


@team_required
async def handle_photo_without_caption(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id

    async with chat_lock(chat_id):
        puzzle_type = context.user_data.get(f"puzzle_type_{chat_id}")

        if puzzle_type == PUZZLE_TYPE_BEREAL:
            if not admin_handlers.is_bereal_active():
                await update.message.reply_text(text="Неизвестное фото. Возможно вы прислали его по ошибке")
                log_team_action(chat_id, "отправила фото по ошибке")
                return

            allow_team_bereal = context.user_data.get(f"allow_bereal_{chat_id}")
            is_team_send_bereal = context.user_data.get(f"send_bereal_{chat_id}")
            if is_team_send_bereal is True:
                await update.message.reply_text(text="Вы уже отправили бирил")
                log_team_action(chat_id, "пытается отправить бирил непервый раз")
                return
            if not allow_team_bereal:
                await update.message.reply_text(
                    text="Сначала нажмите «БИРИЛ» в меню, потом пришлите фото без подписи."
                )
                log_team_action(chat_id, "отправила бирил, не нажав кнопку")
                return

            message = update.effective_message
            if message is None or not message.photo:
                return

            context.user_data.pop(f"allow_bereal_{chat_id}", None)
            context.user_data[f"send_bereal_{chat_id}"] = True
            photo = message.photo[-1]
            photo_file_id = photo.file_id

            try:
                bereal_number = await get_next_bereal_number(TEAMS_ID[chat_id][0], async_session())
                statistics_id = await add_statistics(
                    TEAMS_ID[chat_id][0],
                    bereal_number,
                    False,
                    False,
                    False,
                    False,
                    False,
                    True,
                    async_session(),
                    answer_text=admin_handlers.BEREAL_RULE,
                )
            except Exception:
                context.user_data.pop(f"send_bereal_{chat_id}", None)
                context.user_data[f"allow_bereal_{chat_id}"] = True
                raise

            await update.message.reply_text("Ваш бирил отправлен!", reply_markup=get_menu_buttons(TEAM_MENU_BUTTONS))
            log_team_action(chat_id, "отправила бирил")

            async def _save_bereal_photo():
                file = await photo.get_file()
                return await save_team_answer_photo(
                    file,
                    TEAMS_ID[chat_id][2],
                    PUZZLE_TYPE_BEREAL,
                    bereal_number,
                )

            schedule_review_to_admins(
                context,
                async_session,
                statistics_id,
                photo_file_id=photo_file_id,
                save_photo_job=_save_bereal_photo,
            )
            return

        if puzzle_type == PUZZLE_TYPE_GRAFFITI:
            message = update.effective_message
            if message is None or not message.photo:
                return
            photo = message.photo[-1]
            puzzle_id_by_chat_id = context.user_data.get(f"puzzle_id_{chat_id}")
            allow_answer = context.user_data.get(f"allow_answer_{chat_id}", False)
            if puzzle_id_by_chat_id is None or not allow_answer:
                await context.bot.send_message(chat_id=chat_id, text="Похоже вы отправили ответ 🧐, не выбрав опцию загадки 👀")
                return

            context.user_data.pop(f"allow_answer_{chat_id}", None)
            context.user_data.pop(f"puzzle_id_{chat_id}", None)
            puzzle_number = int(puzzle_id_by_chat_id)

            if not puzzle_number_fits(puzzle_number, GRAFFITI_PUZZLE_COUNT):
                await context.bot.send_message(
                    chat_id=chat_id,
                    text=(
                        f"Граффити №{puzzle_number} нет в списке 🤔. "
                        "Откройте меню «Граффити» и выберите номер заново."
                    ),
                )
                log_team_action(chat_id, f"отправила фото граффити №{puzzle_number} — номера нет в этом меню")
                return

            try:
                empty_keyboard = await _build_team_puzzle_keyboard(
                    TEAMS_ID[chat_id][0],
                    GRAFFITI_PUZZLE_COUNT,
                    is_contributor=False,
                    is_graffiti=True,
                )
                statistics_id = await add_statistics(
                    TEAMS_ID[chat_id][0],
                    puzzle_number,
                    False,
                    False,  # у граффити нет подсказок
                    False,
                    False,
                    True,
                    False,
                    async_session(),
                )
            except Exception:
                context.user_data[f"allow_answer_{chat_id}"] = True
                context.user_data[f"puzzle_id_{chat_id}"] = puzzle_id_by_chat_id
                raise

            log_team_action(chat_id, f"отправила фото граффити №{puzzle_number}")
            keyboard_with_new_answer = edit_puzzle_button(puzzle_number, COUNT_PUZZLE_IN_ROW, empty_keyboard)
            await context.bot.send_message(
                chat_id=chat_id,
                text=f"Ваше фото граффити №{puzzle_number} принято!",
                reply_markup=ReplyKeyboardMarkup(keyboard_with_new_answer, resize_keyboard=True, one_time_keyboard=False),
            )

            async def _save_graffiti_photo():
                return await _save_graffiti_photo_for_team(
                    photo,
                    TEAMS_ID[chat_id][2],
                    puzzle_number,
                )

            schedule_review_to_admins(
                context,
                async_session,
                statistics_id,
                photo_file_id=photo.file_id,
                save_photo_job=_save_graffiti_photo,
            )
            return

        await update.message.reply_text("Похоже вы прислали фото без ответа 🧐. Попробуйте снова!")


async def _save_graffiti_photo_for_team(photo, team_login: str, puzzle_number: int):
    file = await photo.get_file()
    return await save_team_answer_photo(file, team_login, PUZZLE_TYPE_GRAFFITI, puzzle_number)


@login_required
async def logout(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard_login_logout = [["Авторизоваться"]]
    chat_id = update.effective_chat.id
    login = account_login_for_chat(chat_id)
    clear_chat_session_data(context.user_data, chat_id)

    if login:
        await set_account_active(login, False)

    log_team_action(chat_id, "вышла из аккаунта")

    if chat_id in TEAMS_ID:
        TEAMS_ID.pop(chat_id)
        await update.message.reply_text(
            text="Вы вышли из бота",
            reply_markup=ReplyKeyboardMarkup(keyboard=keyboard_login_logout, resize_keyboard=True, one_time_keyboard=False),
        )
    elif chat_id in ADMIN_ID:
        ADMIN_ID.pop(chat_id)
        ADMIN_MESSAGE_ID.pop(chat_id, None)
        await update.message.reply_text(
            text="Администратор вышел из бота",
            reply_markup=ReplyKeyboardMarkup(keyboard=keyboard_login_logout, resize_keyboard=True, one_time_keyboard=False),
        )
    else:
        await update.message.reply_text("Вы не авторизованы")


@team_required
async def send_bereal_from_team(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    is_team_send_bereal = context.user_data.get(f"send_bereal_{chat_id}")
    if not admin_handlers.is_bereal_active():
        await update.message.reply_text("⏰ Время на отправку бирила истекло или ещё не наступило!", reply_markup=get_menu_buttons(TEAM_MENU_BUTTONS))
        return

    if is_team_send_bereal:
        await update.message.reply_text("Вы уже отправили бирил", reply_markup=get_menu_buttons(TEAM_MENU_BUTTONS))
        return

    await update.message.reply_text("📸 Пришлите фото для бирила (без подписи)")
    context.user_data.pop(f"allow_answer_{chat_id}", None)
    context.user_data.pop(f"puzzle_id_{chat_id}", None)
    context.user_data[f"allow_bereal_{chat_id}"] = True
    context.user_data[f"puzzle_type_{chat_id}"] = PUZZLE_TYPE_BEREAL
