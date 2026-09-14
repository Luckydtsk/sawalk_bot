import logging
import time

from telegram.error import InvalidToken

from bot.app import run
from bot.config import settings
from bot.logging import configure_logging

logger = logging.getLogger(__name__)


def main() -> None:
    configure_logging(settings.log_dir)
    while True:
        try:
            logger.info("🔄 Запуск бота...")
            run()
            logger.info("Бот остановлен.")
            break
        except InvalidToken:
            logger.exception("Токен отклонён Telegram. Перезапуск бесполезен, останавливаюсь.")
            break
        except Exception as error:
            logger.exception("❌ Ошибка в работе бота: %s", error)
            logger.info("🔄 Перезапуск через 5 секунд...")
            time.sleep(5)


if __name__ == "__main__":
    main()
