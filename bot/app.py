import asyncio
import logging

from telegram.ext import Application, ApplicationBuilder, ContextTypes
from telegram.error import NetworkError, RetryAfter, TimedOut

from bot.config import settings
from bot.handlers import register_handlers

logger = logging.getLogger(__name__)


async def _log_bot_error(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    error = context.error
    if isinstance(error, (TimedOut, NetworkError, RetryAfter)):
        logger.warning("Сетевая ошибка Telegram: %s", error)
        return
    logger.exception("Необработанная ошибка бота", exc_info=error)


async def _reset_persisted_sessions(_application: Application) -> None:
    from bot.repository.team_repository import deactivate_all_teams
    from domain.database import async_session

    await deactivate_all_teams(async_session())
    logger.info("Сброшен is_active у всех аккаунтов")


def create_application():
    app = (
        ApplicationBuilder()
        .token(settings.token)
        .concurrent_updates(True)
        .connect_timeout(30)
        .read_timeout(30)
        .write_timeout(60)
        .post_init(_reset_persisted_sessions)
        .build()
    )
    app.add_error_handler(_log_bot_error)
    register_handlers(app)
    return app


def run() -> None:
    from bot.handlers.admin import reset_bereal_state
    from bot.handlers.auth import reset_auth_state
    from bot.services.chat_lock import reset_chat_locks

    reset_auth_state()
    reset_bereal_state()
    reset_chat_locks()

    # PTB при close_loop=True закрывает loop, но оставляет его текущим в политике asyncio,
    # поэтому при повторном запуске из main.py нужен свежий loop.
    asyncio.set_event_loop(asyncio.new_event_loop())

    app = create_application()
    app.run_polling(
        poll_interval=settings.poll_interval,
        timeout=settings.poll_timeout,
        drop_pending_updates=settings.drop_pending_updates,
        close_loop=settings.close_loop,
    )
