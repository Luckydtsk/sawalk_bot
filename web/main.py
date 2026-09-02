from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.sessions import SessionMiddleware

from core.config import web_settings
from core.errors import AppError
from core.events import broker
from core.repositories.game import close_expired_rounds
from domain.database import async_session
from web.routers.admin import router as admin_router
from web.routers.auth import router as auth_router
from web.routers.events import router as events_router
from web.routers.media import router as media_router
from web.routers.team import router as team_router

logger = logging.getLogger("sawalk.web")


async def _bereal_watchdog() -> None:
    while True:
        await asyncio.sleep(1)
        session = async_session()
        try:
            closed = await close_expired_rounds(session)
            await session.commit()
            for round_ in closed:
                await broker.publish("bereal.ended", {"round_id": round_.id})
        except Exception:
            await session.rollback()
            logger.exception("Ошибка watchdog бирила")
        finally:
            await session.close()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    logging.getLogger().setLevel(logging.INFO)
    logger.info("Запуск веб-приложения САВОК")
    if web_settings.session_secret in {"dev-insecure-change-me", "test-secret"}:
        logger.warning("SESSION_SECRET не задан надёжно, задайте его в .env")
    task: asyncio.Task | None = None
    if not web_settings.disable_watchdog:
        task = asyncio.create_task(_bereal_watchdog())
    try:
        yield
    finally:
        if task is not None:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass


app = FastAPI(title="САВОК", lifespan=lifespan)

app.add_middleware(
    SessionMiddleware,
    secret_key=web_settings.session_secret,
    session_cookie="sawalk_session",
    max_age=web_settings.session_max_age,
    same_site=web_settings.cookie_samesite,
    https_only=web_settings.cookie_secure,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in web_settings.cors_origins.split(",") if origin.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(team_router)
app.include_router(admin_router)
app.include_router(media_router)
app.include_router(events_router)


@app.exception_handler(AppError)
async def app_error_handler(_request: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": exc.code, "message": exc.message},
    )


@app.exception_handler(Exception)
async def unhandled_error_handler(_request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Необработанная ошибка API: %s", exc)
    return JSONResponse(
        status_code=500,
        content={"error": "server_error", "message": "Внутренняя ошибка сервера"},
    )


@app.get("/api/health")
async def health():
    return {"ok": True, "service": "sawalk-web"}
