import asyncio

from telegram.ext import ContextTypes

from bot.services.review_dispatch import (
    notify_admins_about_answer,
    puzzle_kind_label,
    review_message_id_for_admin,
)
from domain.models import Statistics, Team
from repositories.statistics_repository import get_pending_statistics_with_team


async def resync_pending_reviews(
    context: ContextTypes.DEFAULT_TYPE,
    async_session_factory,
    admin_chat_id: int,
) -> str:
    """
    Досылает ответы без сообщения в чате и отвечает (reply) на каждое непроверенное
    сообщение в чате текущего админа.
    """
    pending = await get_pending_statistics_with_team(async_session_factory())
    sent = 0
    skipped = 0

    resync_jobs: list = []
    for stat, team in pending:
        if review_message_id_for_admin(stat.id, admin_chat_id) is not None:
            skipped += 1
            continue
        resync_jobs.append(
            notify_admins_about_answer(
                context,
                async_session_factory,
                stat.id,
                resync=True,
                target_admin_chat_ids=[admin_chat_id],
            )
        )
        sent += 1

    if resync_jobs:
        await asyncio.gather(*resync_jobs, return_exceptions=True)

    if not pending:
        return "Непроверенных ответов нет."

    replied, missing = await _reply_to_pending_reviews(context, admin_chat_id, pending)
    summary = _format_resync_summary(sent, skipped, replied, missing)
    return summary


def _format_resync_summary(sent: int, skipped: int, replied: int, missing: int) -> str:
    parts: list[str] = []
    if sent and skipped:
        parts.append(f"Дослано новых: {sent}. Уже были в чате: {skipped}.")
    elif skipped:
        parts.append(f"Непроверенных в чате: {skipped}.")
    elif sent:
        parts.append(f"Дослано на проверку: {sent}.")

    if replied:
        parts.append(
            f"Отметил {replied} ответ(ов) — смотрите ответы бота ↩️ к сообщениям с кнопками ✅/❌."
        )
    if missing:
        parts.append(
            f"Не удалось отправить {missing} ответ(ов) на проверку — проверьте логи бота."
        )
    return "\n".join(parts) if parts else "Непроверенных ответов нет."


async def _reply_to_pending_reviews(
    context: ContextTypes.DEFAULT_TYPE,
    admin_chat_id: int,
    pending: list[tuple[Statistics, Team]],
) -> tuple[int, int]:
    replied = 0
    missing = 0

    async def _send_reply(stat: Statistics, team: Team) -> bool:
        message_id = review_message_id_for_admin(stat.id, admin_chat_id)
        if message_id is None:
            return False
        kind = puzzle_kind_label(stat)
        await context.bot.send_message(
            chat_id=admin_chat_id,
            text=f"↑ Непроверенный ответ: {team.title} — {kind} №{stat.puzzle_number}",
            reply_to_message_id=message_id,
        )
        return True

    results = await asyncio.gather(
        *(_send_reply(stat, team) for stat, team in pending),
        return_exceptions=True,
    )
    for result in results:
        if result is True:
            replied += 1
        elif result is False:
            missing += 1

    return replied, missing
