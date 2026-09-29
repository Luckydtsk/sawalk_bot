import asyncio
from datetime import datetime, timedelta

from telegram import Update
from telegram.ext import ContextTypes, ConversationHandler

from bot.config import settings
from bot.handlers.auth import ADMIN_ID, TEAMS_ID, admin_display_name, login_required
from bot.keyboards.admin import get_admin_keyboard
from bot.services.pending_reviews import resync_pending_reviews
from bot.states.fsm_states import WAITING_ADMIN_MESSAGE, WAITING_BEREAL_CONDITIONS
from domain.database import async_session

BEREAL_DURATION = timedelta(minutes=5)
BEREAL_DEADLINE: datetime | None = None
BEREAL_RULE: str | None = None
BEREAL_EXAMPLE_FILE_ID: str | None = None
_bereal_generation = 0
_bereal_timeout_task: asyncio.Task | None = None
_PUZZLE_TYPE_BEREAL = settings.puzzle_type_bereal


def is_bereal_active() -> bool:
    deadline = BEREAL_DEADLINE
    return deadline is not None and datetime.now() < deadline


def reset_bereal_state() -> None:
    global BEREAL_DEADLINE, BEREAL_RULE, BEREAL_EXAMPLE_FILE_ID, _bereal_generation, _bereal_timeout_task
    _bereal_generation += 1
    BEREAL_DEADLINE = None
    BEREAL_RULE = None
    BEREAL_EXAMPLE_FILE_ID = None
    if _bereal_timeout_task is not None and not _bereal_timeout_task.done():
        try:
            _bereal_timeout_task.cancel()
        except RuntimeError:
            # задача осталась от предыдущего запуска, её event loop уже закрыт
            pass
    _bereal_timeout_task = None


def _reset_bereal_flags(application) -> None:
    for team_chat_id in TEAMS_ID:
        user_data = application.user_data[team_chat_id]
        user_data.pop(f"send_bereal_{team_chat_id}", None)
        user_data.pop(f"allow_bereal_{team_chat_id}", None)


def _clear_expired_bereal_flags(application) -> None:
    for _user_id, data in list(application.user_data.items()):
        for key in list(data.keys()):
            if key.startswith("send_bereal_"):
                data[key] = False
            elif key.startswith("allow_bereal_"):
                data.pop(key, None)
            elif key.startswith("puzzle_type_") and data.get(key) == _PUZZLE_TYPE_BEREAL:
                data.pop(key, None)


async def _reject_non_admin(update: Update) -> bool:
    if update.effective_chat.id in ADMIN_ID:
        return False
    if update.message:
        await update.message.reply_text("Команда только для администраторов.")
    return True


@login_required
async def resync_pending_answers(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if await _reject_non_admin(update):
        return

    admin_chat_id = update.effective_chat.id
    await update.message.reply_text("Синхронизация непроверенных ответов…", reply_markup=get_admin_keyboard())
    text = await resync_pending_reviews(context, async_session, admin_chat_id)

    await update.message.reply_text(text, reply_markup=get_admin_keyboard())


@login_required
async def send_message_to_captain(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if await _reject_non_admin(update):
        return ConversationHandler.END
    await update.message.reply_text("Напишите сообщение, которое хотите отправить командам")
    return WAITING_ADMIN_MESSAGE


async def input_admin_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if await _reject_non_admin(update):
        return ConversationHandler.END
    admin_message = update.message.text
    sender_chat_id = update.effective_chat.id
    sender_name = admin_display_name(sender_chat_id)

    await asyncio.gather(
        *(
            context.bot.send_message(chat_id=team_chat_id, text=admin_message)
            for team_chat_id in TEAMS_ID
        ),
        return_exceptions=True,
    )

    await update.message.reply_text(text="Ваше сообщение отправлено командам")
    await asyncio.gather(
        *(
            context.bot.send_message(
                chat_id=admin_chat_id,
                text=f"Админ {sender_name} отправил командам следующее сообщение: {admin_message}",
            )
            for admin_chat_id in ADMIN_ID
            if admin_chat_id != sender_chat_id
        ),
        return_exceptions=True,
    )
    return ConversationHandler.END


async def cancel_admin_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.message.reply_text(
        text="Отмена отправки сообщения командам",
        reply_markup=get_admin_keyboard(),
    )
    return ConversationHandler.END


@login_required
async def input_bereal_conditions(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if await _reject_non_admin(update):
        return ConversationHandler.END
    await update.message.reply_text(
        "Отправьте одним сообщением: фото-пример и подпись с правилом бирила.\n"
        "Если прислать только фото или только текст — бирил не уйдёт."
    )
    return WAITING_BEREAL_CONDITIONS


async def bereal_need_photo_and_caption(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if await _reject_non_admin(update):
        return ConversationHandler.END
    await update.message.reply_text(
        "Нужно одним сообщением: фото из галереи и подпись с правилом.\n"
        "Не как файл и не двумя сообщениями."
    )
    return WAITING_BEREAL_CONDITIONS


async def send_bereal_to_captain(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if await _reject_non_admin(update):
        return ConversationHandler.END
    global BEREAL_DEADLINE, BEREAL_RULE, BEREAL_EXAMPLE_FILE_ID, _bereal_generation, _bereal_timeout_task

    photo_bereal = update.message.photo[-1]
    bereal_condition = (update.message.caption or "").strip()
    if not bereal_condition:
        await update.message.reply_text("Подпись пустая. Добавьте правило бирила к фото и отправьте снова.")
        return WAITING_BEREAL_CONDITIONS

    photo_file_id = photo_bereal.file_id
    caption = (
        f"📸 Бирил! Бирил! Бирил!\n\n{bereal_condition}\n\n"
        "У вас есть 5 минут, чтобы отправить свой ответ!"
    )

    _bereal_generation += 1
    generation = _bereal_generation
    if _bereal_timeout_task is not None and not _bereal_timeout_task.done():
        _bereal_timeout_task.cancel()
        _bereal_timeout_task = None

    _reset_bereal_flags(context.application)
    deadline = datetime.now() + BEREAL_DURATION
    BEREAL_DEADLINE = deadline
    BEREAL_RULE = bereal_condition
    BEREAL_EXAMPLE_FILE_ID = photo_file_id

    sender_chat_id = update.effective_chat.id
    sender_name = admin_display_name(sender_chat_id)
    admin_notice = f"Админ {sender_name} отправил бирил командам.\n\nПравило:\n{bereal_condition}"

    if not TEAMS_ID:
        await update.message.reply_text(
            "Сейчас нет залогиненных команд — бирил всё равно запущен на 5 минут. "
            "Команды, которые войдут позже, смогут нажать «БИРИЛ», но фото-задание они не получат.",
            reply_markup=get_admin_keyboard(),
        )
    else:
        await asyncio.gather(
            *(
                context.bot.send_photo(chat_id=team_chat_id, photo=photo_file_id, caption=caption)
                for team_chat_id in TEAMS_ID
            ),
            return_exceptions=True,
        )
        await update.message.reply_text("Бирил отправлен командам. У них есть 5 минут ⏰")

    await asyncio.gather(
        *(
            context.bot.send_photo(chat_id=admin_chat_id, photo=photo_file_id, caption=admin_notice)
            for admin_chat_id in ADMIN_ID
            if admin_chat_id != sender_chat_id
        ),
        return_exceptions=True,
    )
    _bereal_timeout_task = context.application.create_task(
        stop_bereal_after_timeout(context, generation, deadline)
    )
    return ConversationHandler.END


async def stop_bereal_after_timeout(
    context: ContextTypes.DEFAULT_TYPE,
    generation: int,
    deadline: datetime,
):
    global BEREAL_DEADLINE, BEREAL_RULE, BEREAL_EXAMPLE_FILE_ID, _bereal_timeout_task
    remaining = (deadline - datetime.now()).total_seconds()
    if remaining > 0:
        await asyncio.sleep(remaining)

    if generation != _bereal_generation:
        return
    BEREAL_DEADLINE = None
    BEREAL_RULE = None
    BEREAL_EXAMPLE_FILE_ID = None
    _bereal_timeout_task = None

    await asyncio.gather(
        *(
            context.bot.send_message(chat_id=team_chat_id, text="⏰ Время на отправку бирила вышло!")
            for team_chat_id in TEAMS_ID
        ),
        *(
            context.bot.send_message(
                chat_id=admin_chat_id,
                text="⏰ Бирил завершён. Команды больше не могут отправлять фото.",
            )
            for admin_chat_id in ADMIN_ID
        ),
        return_exceptions=True,
    )
    _clear_expired_bereal_flags(context.application)


async def cancel_bereal(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        text="Отмена отправления бирила",
        reply_markup=get_admin_keyboard(),
    )
    return ConversationHandler.END
