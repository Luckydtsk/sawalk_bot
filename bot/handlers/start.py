from telegram import Update
from telegram.ext import ContextTypes

from bot.keyboards.team import get_keyboard_after_login_logout
from bot.services.greeting import get_greeting_text


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message:
        await update.message.reply_text(
            text=get_greeting_text(),
            reply_markup=get_keyboard_after_login_logout(),
        )
