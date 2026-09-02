"""Один раз создаёт таблицы puzzle, team, statistics в PostgreSQL."""
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import OperationalError

from bot.config import settings
from domain.database import Base
from domain import models  # noqa: F401


def _sync_engine():
    url = URL.create(
        drivername="postgresql+psycopg2",
        username=settings.db_user,
        password=settings.db_pass,
        host=settings.db_host,
        port=int(settings.db_port),
        database=settings.db_name,
    )
    return create_engine(url)


def main() -> None:
    engine = _sync_engine()
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except UnicodeDecodeError as exc:
        raise SystemExit(
            "PostgreSQL вернул сообщение не в UTF-8 (типично на Windows).\n"
            f"Проверьте, что база '{settings.db_name}' существует в pgAdmin "
            f"(Query Tool: CREATE DATABASE {settings.db_name};).\n"
            f"Детали: {exc}"
        ) from exc
    except OperationalError as exc:
        raise SystemExit(
            f"Не удалось подключиться к '{settings.db_name}' "
            f"на {settings.db_host}:{settings.db_port}: {exc}"
        ) from exc

    Base.metadata.create_all(engine)
    print("Таблицы созданы.")


if __name__ == "__main__":
    main()
