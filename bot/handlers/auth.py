import logging

from telegram import ReplyKeyboardMarkup, Update
from telegram.ext import ContextTypes, ConversationHandler

from bot.keyboards.common import get_menu_buttons
from bot.repository.team_repository import change_team_status, find_team
from bot.states.fsm_states import WAITING_TEAM_PASSWORD, WAITING_TEAM_TITLE
from domain.database import async_session

logger = logging.getLogger(__name__)

TEAMS_ID: dict[int, tuple[int, str, str]] = {}
# chat_id -> (id записи team в БД, login, отображаемое имя админа)
ADMIN_ID: dict[int, tuple[int, str, str]] = {}
ADMIN_MESSAGE_ID: dict[int, list[int]] = {}
REVIEW_MESSAGES_BY_STAT_ID: dict[int, list[tuple[int, int]]] = {}


def admin_display_name(chat_id: int) -> str:
    session = ADMIN_ID.get(chat_id)
    if session is None:
        return "администратор"
    return session[2]


def is_admin_account_active(team_db_id: int, exclude_chat_id: int | None = None) -> bool:
    """Занят ли админский аккаунт другим чатом. Свой чат — это просто повторный вход."""
    return any(
        chat_id != exclude_chat_id and session[0] == team_db_id
        for chat_id, session in ADMIN_ID.items()
    )


def is_team_account_active(team_db_id: int, exclude_chat_id: int | None = None) -> bool:
    """Занята ли команда другим чатом. Свой чат — это просто повторный вход."""
    return any(
        chat_id != exclude_chat_id and session[0] == team_db_id
        for chat_id, session in TEAMS_ID.items()
    )


def find_team_chat_id(team_db_id: int) -> int | None:
    for chat_id, session in TEAMS_ID.items():
        if session[0] == team_db_id:
            return chat_id
    return None


def resolve_admin_display_name(update: Update, team_login: str) -> str:
    user = update.effective_user
    if user is None:
        return team_login
    return user.username or user.full_name or team_login


TEAM_MENU_BUTTONS = [
    ["Загадки", "Загадки от партнёров", "Граффити"],
    ["БИРИЛ"],
    ["Выйти из аккаунта команды"],
]


def log_team_action(chat_id: int, action: str) -> None:
    if chat_id in TEAMS_ID:
        team_title = TEAMS_ID[chat_id][1]
        logger.info(f'Команда "{team_title}" (chat_id={chat_id}) {action}')
    elif chat_id in ADMIN_ID:
        admin_name = admin_display_name(chat_id)
        logger.info(f'Администратор "{admin_name}" (chat_id={chat_id}) {action}')
    else:
        logger.warning(f"Неавторизованный пользователь (chat_id={chat_id}) {action}")


async def check_user_login(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    if (chat_id not in TEAMS_ID) and (chat_id not in ADMIN_ID):
        keyboard_not_login = [["Авторизоваться"]]
        return (
            False,
            chat_id,
            "Похоже ваша команда уже авторизована или вы ещё не вошли в аккаунт комнанды. "
            "Если вы хотите использовать бота на этом устройстве, то выйдите из аккаунта команды "
            "на использованном раннее устройстве и войдите на этом 😊.\n\n"
            "Если вы уверены, что вы не заходили с другого устройства, то попробуйте зайти снова "
            "или обратитесь в поддержку 🛠️ — @denis_dtsk",
            keyboard_not_login,
        )
    return (True, chat_id, "")


async def _send_auth_message(
    context: ContextTypes.DEFAULT_TYPE,
    chat_id: int,
    text: str,
    keyboard: list | None = None,
) -> None:
    kwargs: dict = {"chat_id": chat_id, "text": text}
    if keyboard is not None:
        kwargs["reply_markup"] = ReplyKeyboardMarkup(
            keyboard=keyboard,
            resize_keyboard=True,
            one_time_keyboard=True,
        )
    await context.bot.send_message(**kwargs)


def login_required(function):
    async def checker(update: Update, context: ContextTypes.DEFAULT_TYPE):
        is_user_login: tuple = await check_user_login(update, context)
        if not is_user_login[0]:
            await _send_auth_message(
                context,
                is_user_login[1],
                is_user_login[2],
                is_user_login[3],
            )
            return ConversationHandler.END
        return await function(update, context)

    return checker


def team_required(function):
    """Только активная сессия команды, не администратор."""

    async def checker(update: Update, context: ContextTypes.DEFAULT_TYPE):
        is_user_login: tuple = await check_user_login(update, context)
        if not is_user_login[0]:
            await _send_auth_message(
                context,
                is_user_login[1],
                is_user_login[2],
                is_user_login[3],
            )
            return ConversationHandler.END
        chat_id = update.effective_chat.id
        if chat_id not in TEAMS_ID:
            await _send_auth_message(
                context,
                chat_id,
                "Это действие только для команд. Вы вошли как администратор.",
            )
            return ConversationHandler.END
        return await function(update, context)

    return checker


def clear_chat_session_data(user_data: dict, chat_id: int) -> None:
    """Сбрасывает флаги сдачи/меню этой сессии, не трогая чужие ключи."""
    prefixes = (
        f"puzzle_type_{chat_id}",
        f"puzzle_id_{chat_id}",
        f"allow_answer_{chat_id}",
        f"allow_bereal_{chat_id}",
        f"send_bereal_{chat_id}",
        f"puzzle_msg_{chat_id}_",
        f"team_{chat_id}",
    )
    for key in list(user_data.keys()):
        if key.startswith(prefixes) or (
            key.startswith(f"{chat_id}_") and key.endswith("_hint")
        ):
            user_data.pop(key, None)


def account_login_for_chat(chat_id: int) -> str | None:
    if chat_id in TEAMS_ID:
        return TEAMS_ID[chat_id][2]
    if chat_id in ADMIN_ID:
        return ADMIN_ID[chat_id][1]
    return None


async def set_account_active(login: str, is_active: bool) -> None:
    await change_team_status(login, is_active, async_session())


async def bind_chat_to_account(chat_id: int, login: str) -> None:
    """Пишет is_active в БД: старый аккаунт этого чата гасится, новый становится активным."""
    previous_login = account_login_for_chat(chat_id)
    if previous_login and previous_login != login:
        await set_account_active(previous_login, False)
    await set_account_active(login, True)


def reset_auth_state() -> None:
    TEAMS_ID.clear()
    ADMIN_ID.clear()
    ADMIN_MESSAGE_ID.clear()
    REVIEW_MESSAGES_BY_STAT_ID.clear()


async def login(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.message.reply_text("Напишите логин вашей команды 📝🔥")
    return WAITING_TEAM_TITLE


async def input_team_name(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    team_login: str = update.message.text
    chat_id = update.effective_chat.id
    team = await find_team(team_login, async_session())

    if team is None:
        await update.message.reply_text("Такой команды нет. 🔍 Попробуйте ввести логин снова! 😉")
        return WAITING_TEAM_TITLE

    context.user_data[f"team_{chat_id}"] = team
    await update.message.reply_text("Теперь введите пароль от команды 🔒")
    return WAITING_TEAM_PASSWORD


async def input_team_password(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    team_password: str = update.message.text
    chat_id = update.effective_chat.id
    team = context.user_data[f"team_{chat_id}"]

    if team_password != team.password:
        await update.message.reply_text("Неверный пароль команды. 🤔 Попробуйте снова!")
        return WAITING_TEAM_PASSWORD

    if not team.is_admin:
        if is_team_account_active(team.id, exclude_chat_id=chat_id):
            await update.message.reply_text(
                "Эта команда уже вошла в бота на другом устройстве 📱. "
                "Сначала выйдите там («Выйти из аккаунта команды») и войдите здесь снова.",
                reply_markup=get_menu_buttons([["Авторизоваться"]]),
            )
            context.user_data.pop(f"team_{chat_id}", None)
            return ConversationHandler.END

        await bind_chat_to_account(chat_id, team.login)
        ADMIN_ID.pop(chat_id, None)
        ADMIN_MESSAGE_ID.pop(chat_id, None)
        clear_chat_session_data(context.user_data, chat_id)
        TEAMS_ID[chat_id] = (team.id, team.title, team.login)
        log_team_action(chat_id, f'вошла в аккаунт команды "{team.title}"')
        await update.message.reply_text(
            f"Вы подтвердили свою команду {team.title}",
            reply_markup=get_menu_buttons(TEAM_MENU_BUTTONS),
        )
        import bot.handlers.admin as admin_handlers

        if admin_handlers.is_bereal_active() and admin_handlers.BEREAL_EXAMPLE_FILE_ID:
            rule = admin_handlers.BEREAL_RULE or ""
            await context.bot.send_photo(
                chat_id=chat_id,
                photo=admin_handlers.BEREAL_EXAMPLE_FILE_ID,
                caption=(
                    f"📸 Бирил уже идёт!\n\n{rule}\n\n"
                    "Нажмите «БИРИЛ» и пришлите фото без подписи, пока раунд не закончился."
                ),
            )
    else:
        if is_admin_account_active(team.id, exclude_chat_id=chat_id):
            await update.message.reply_text(
                "Этот администратор уже вошёл в бота с другого устройства. "
                "Сначала выйдите там (команда «Выйти из аккаунта команды») или дождитесь выхода.",
                reply_markup=get_menu_buttons([["Авторизоваться"]]),
            )
            context.user_data.pop(f"team_{chat_id}", None)
            return ConversationHandler.END

        await bind_chat_to_account(chat_id, team.login)
        TEAMS_ID.pop(chat_id, None)
        clear_chat_session_data(context.user_data, chat_id)
        display_name = resolve_admin_display_name(update, team.login)
        await update.message.reply_text(
            text=f"Вы вошли как администратор ({display_name}).",
            reply_markup=ReplyKeyboardMarkup(
                keyboard=[
                    ["Отправить бирил", "Отправить сообщение капитанам"],
                    ["Непроверенные ответы"],
                ],
                resize_keyboard=True,
                one_time_keyboard=False,
            ),
        )
        ADMIN_ID[chat_id] = (team.id, team.login, display_name)
        ADMIN_MESSAGE_ID[chat_id] = []
        log_team_action(chat_id, f'вошёл как администратор "{display_name}" (логин {team.login})')

    context.user_data.pop(f"team_{chat_id}", None)
    return ConversationHandler.END


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.message.reply_text("Отмена регистрации")
    context.user_data.pop(f"team_{update.effective_chat.id}", None)
    return ConversationHandler.END