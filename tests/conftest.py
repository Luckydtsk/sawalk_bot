from __future__ import annotations

import os

os.environ.setdefault("DISABLE_WATCHDOG", "true")
os.environ.setdefault("SESSION_SECRET", "test-secret")

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from core.security import hash_password
from domain.database import Base
from domain.models import Puzzle, Team
from web.deps import get_session
from web.main import app
import web.deps as deps

JPEG_BYTES = b"\xff\xd8\xff\xe0" + b"\x00" * 256


@pytest_asyncio.fixture
async def engine():
    engine = create_async_engine(
        "sqlite+aiosqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.execute(
            text(
                """
                CREATE UNIQUE INDEX IF NOT EXISTS uq_statistics_pending
                ON statistics (team_id, puzzle_number, is_contributor, is_graffiti, is_bereal)
                WHERE is_checked = 0
                """
            )
        )
        await conn.execute(
            text(
                """
                CREATE UNIQUE INDEX IF NOT EXISTS uq_statistics_accepted
                ON statistics (team_id, puzzle_number, is_contributor, is_graffiti, is_bereal)
                WHERE is_checked = 1 AND is_true = 1
                """
            )
        )
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture
async def session_maker(engine):
    maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    original = deps.session_factory
    deps.session_factory = maker
    yield maker
    deps.session_factory = original


@pytest_asyncio.fixture
async def seed(session_maker, tmp_path, monkeypatch):
    from core import config, files

    monkeypatch.setattr(config.web_settings, "team_answers_dir", str(tmp_path / "answers"))
    monkeypatch.setattr(config.web_settings, "bereal_photo_path", str(tmp_path / "bereal"))
    monkeypatch.setattr(config.web_settings, "puzzle_photo_path", str(tmp_path / "hints"))
    monkeypatch.setattr(config.web_settings, "puzzle_answer_photo_path", str(tmp_path / "refs"))
    monkeypatch.setattr(files.web_settings, "team_answers_dir", str(tmp_path / "answers"))
    monkeypatch.setattr(files.web_settings, "bereal_photo_path", str(tmp_path / "bereal"))
    monkeypatch.setattr(files.web_settings, "max_upload_mb", 8)

    async with session_maker() as session:
        team = Team(
            title="Альфа",
            login="alpha",
            password="plain-pass",
            is_admin=False,
            is_active=True,
        )
        admin = Team(
            title="Оргкомитет",
            login="admin",
            password=hash_password("admin-pass"),
            is_admin=True,
            is_active=True,
        )
        admin2 = Team(
            title="Второй админ",
            login="admin2",
            password=hash_password("admin-pass"),
            is_admin=True,
            is_active=True,
        )
        session.add_all([team, admin, admin2])
        session.add_all(
            [
                Puzzle(
                    text="Столица",
                    answer="Пермь",
                    hint_text="Город на Каме",
                    puzzle_number=1,
                    is_hint_contains_photo=False,
                    is_hint_contains_text=True,
                    is_contributor=False,
                    is_graffiti=False,
                    is_bereal=False,
                    weight=10,
                ),
                Puzzle(
                    text="Партнёр",
                    answer="кофе",
                    hint_text="",
                    puzzle_number=1,
                    is_hint_contains_photo=False,
                    is_hint_contains_text=False,
                    is_contributor=True,
                    is_graffiti=False,
                    is_bereal=False,
                    weight=5,
                ),
                Puzzle(
                    text="Тренажёр",
                    answer="",
                    hint_text="",
                    puzzle_number=1,
                    is_hint_contains_photo=False,
                    is_hint_contains_text=False,
                    is_contributor=False,
                    is_graffiti=True,
                    is_bereal=False,
                    weight=3,
                ),
            ]
        )
        await session.commit()
        await session.refresh(team)
        await session.refresh(admin)
        await session.refresh(admin2)
        return {"team": team, "admin": admin, "admin2": admin2}


@pytest_asyncio.fixture
async def client(session_maker, seed):
    async def _override_session():
        async with session_maker() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    app.dependency_overrides[get_session] = _override_session
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()


async def login(client: AsyncClient, login: str, password: str) -> AsyncClient:
    response = await client.post("/api/auth/login", json={"login": login, "password": password})
    assert response.status_code == 200, response.text
    return client
