from telegram import Update
from telegram.ext import ContextTypes

from bot.services.health import get_health_text

async def health(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message:
        await update.message.reply_text(text=get_health_text())