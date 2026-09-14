import logging

from telegram import ReplyKeyboardMarkup, Update
from telegram.ext import ContextTypes, ConversationHandler

from bot.keyboards.common import get_menu_buttons
from bot.repository.team_repository import find_team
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


def is_admin_account_active(team_db_id: int) -> bool:
    return any(session[0] == team_db_id for session in ADMIN_ID.values())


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
    ["Загадки", "Загадки от партнёров", "Тренажеры"],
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
            "или обратитесь в поддержку 🛠️ — @hse_perm_studactive",
            keyboard_not_login,
        )
    return (True, chat_id, "")


def login_required(function):
    async def checker(update: Update, context: ContextTypes.DEFAULT_TYPE):
        is_user_login: tuple = await check_user_login(update, context)
        if not is_user_login[0]:
            await context.bot.send_message(
                chat_id=is_user_login[1],
                text=is_user_login[2],
                reply_markup=ReplyKeyboardMarkup(
                    keyboard=is_user_login[3],
                    resize_keyboard=True,
                    one_time_keyboard=True,
                ),
            )
            return ConversationHandler.END
        return await function(update, context)

    return checker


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
        is_active = any(t[0] == team.id for t in TEAMS_ID.values())
        if is_active:
            await update.message.reply_text("Команда уже активна в боте ✅🤖")
            context.user_data.pop(f"team_{chat_id}", None)
            return ConversationHandler.END

        log_team_action(chat_id, f'вошла в аккаунт команды "{team.title}"')
        TEAMS_ID[chat_id] = (team.id, team.title, team.login)
        await update.message.reply_text(
            f"Вы подтвердили свою команду {team.title}",
            reply_markup=get_menu_buttons(TEAM_MENU_BUTTONS),
        )
    else:
        if is_admin_account_active(team.id):
            await update.message.reply_text(
                "Этот администратор уже вошёл в бота с другого устройства. "
                "Сначала выйдите там (команда «Выйти из аккаунта команды») или дождитесь выхода."
            )
            context.user_data.pop(f"team_{chat_id}", None)
            return ConversationHandler.END

        admin_keyboard = [
            ["Отправить бирил", "Отправить сообщение капитанам"],
            ["Непроверенные ответы"],
        ]
        display_name = resolve_admin_display_name(update, team.login)
        await update.message.reply_text(
            text=f"Вы вошли как администратор ({display_name}).",
            reply_markup=ReplyKeyboardMarkup(
                keyboard=admin_keyboard,
                resize_keyboard=True,
                one_time_keyboard=False,
            ),
        )
        ADMIN_ID[chat_id] = (team.id, team.login, display_name)
        ADMIN_MESSAGE_ID[chat_id] = []
        log_team_action(chat_id, f'вошёл как администратор "{display_name}" (логин {team.login})')

    context.user_data.pop(f"team_{chat_id}")
    return ConversationHandler.END


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.message.reply_text("Отмена регистрации")
    if "current_team" in context.user_data:
        context.user_data.pop(f"team_{update.effective_chat.id}", None)
    return ConversationHandler.END