import logging
import time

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
        except Exception as error:
            logger.error(f"❌ Ошибка в работе бота: {error}")
            logger.info("🔄 Перезапуск через 5 секунд...")
            time.sleep(5)


if __name__ == "__main__":
    main()
