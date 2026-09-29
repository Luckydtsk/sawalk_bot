from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from domain.models import Statistics, Team


async def add_statistics(team_id: int,
                         puzzle_number: int,
                         is_true: bool,
                         is_hint: bool,
                         is_contributor: bool,
                         is_checked: bool,
                         is_graffiti: bool,
                         is_bereal: bool,
                         async_session: AsyncSession,
                         *,
                         answer_text: str | None = None):
    """_summary_
    Метод для добавления ответа команды в таблицу
    Args:
        team_id (int): Айди команды в БД
        puzzle_number (int): Номер загадки
        is_true (bool): Правильный ответ
        is_hint (bool): Брали подсказку
        is_contributor (bool): Загадка партнёра
        async_session (AsyncSession): Асинхронная сессия БД
        answer_text (str | None): Подпись команды к фото, нужна для ревью после перезапуска
    """
    async with async_session as session:
        await session.execute(
            delete(Statistics)
            .where(Statistics.team_id == team_id)
            .where(Statistics.puzzle_number == puzzle_number)
            .where(Statistics.is_contributor == is_contributor)
            .where(Statistics.is_graffiti == is_graffiti)
            .where(Statistics.is_bereal == is_bereal)
            .where(Statistics.is_checked.is_(False))
        )
        statistics = Statistics(team_id=team_id, 
                                puzzle_number=puzzle_number,
                                is_true=is_true,
                                is_hint=is_hint,
                                is_contributor=is_contributor,
                                is_graffiti=is_graffiti,
                                is_bereal=is_bereal,
                                is_checked=is_checked,
                                answer_text=answer_text)
        session.add(statistics)
        await session.commit()
        await session.refresh(statistics)
        return statistics.id


async def set_statistics_photo_path(
    statistics_id: int,
    photo_path: str,
    async_session: AsyncSession,
) -> None:
    """Запоминает, куда лёг файл ответа, чтобы resync не искал его перебором по диску."""
    async with async_session as session:
        await session.execute(
            update(Statistics)
            .where(Statistics.id == statistics_id)
            .values(photo_path=photo_path)
        )
        await session.commit()

async def update_statistics(statistics_id: int, is_true: bool, async_session: AsyncSession) -> bool:
    """Atomically update statistics entry after admin review.

    Returns:
        bool: True if current admin set verdict first, False if already checked.
    """
    async with async_session as session:
        result = await session.execute(
            update(Statistics).
            where(Statistics.id == statistics_id).
            where(Statistics.is_checked.is_(False)).
            values(is_true=is_true, is_checked=True)
        )
        await session.commit()
        return (result.rowcount or 0) > 0


async def get_statistics_by_id(statistics_id: int, async_session: AsyncSession) -> Statistics | None:
    async with async_session as session:
        result = await session.execute(
            select(Statistics).where(Statistics.id == statistics_id)
        )
        return result.scalars().first()


async def get_statistics_with_team(
    statistics_id: int,
    async_session: AsyncSession,
) -> tuple[Statistics, Team] | None:
    async with async_session as session:
        result = await session.execute(
            select(Statistics, Team)
            .join(Team, Team.id == Statistics.team_id)
            .where(Statistics.id == statistics_id)
        )
        row = result.first()
        if row is None:
            return None
        return row[0], row[1]


async def get_pending_statistics_with_team(
    async_session: AsyncSession,
) -> list[tuple[Statistics, Team]]:
    async with async_session as session:
        result = await session.execute(
            select(Statistics, Team)
            .join(Team, Team.id == Statistics.team_id)
            .where(Statistics.is_checked.is_(False))
            .where(Team.is_admin.is_(False))
            .order_by(Statistics.id)
        )
        return list(result.all())


async def get_puzzle_submission_status(
    team_id: int,
    is_contributor: bool,
    is_graffiti: bool,
    is_bereal: bool,
    async_session: AsyncSession,
) -> dict[int, str]:
    """Последний статус по каждой загадке: pending (на проверке) | approved (оценён, без вердикта команде)."""
    async with async_session as session:
        result = await session.execute(
            select(Statistics)
            .where(Statistics.team_id == team_id)
            .where(Statistics.is_contributor == is_contributor)
            .where(Statistics.is_graffiti == is_graffiti)
            .where(Statistics.is_bereal == is_bereal)
            .order_by(Statistics.puzzle_number, Statistics.id)
        )
        status_by_number: dict[int, str] = {}
        for row in result.scalars().all():
            if row.is_checked:
                status_by_number[row.puzzle_number] = "approved"
            else:
                status_by_number[row.puzzle_number] = "pending"
        return status_by_number


async def get_sent_puzzle(team_id: int, is_contributor: bool, is_graffiti: bool, is_bereal: bool, async_session: AsyncSession):
    """_summary_
    Метод для получения отправленных загадок
    Args:
        team_id (int): Айди команды в БД
        is_contributor (bool): Загадка партнёра
        async_session (AsyncSession): Асинхронная сессия БД

    Returns:
        _type_: Загадка
    """
    async with async_session as session:
        result = await session.execute(
            select(Statistics.puzzle_number).
            where(Statistics.team_id == team_id).
            where(Statistics.is_contributor == is_contributor).
            where(Statistics.is_graffiti == is_graffiti).
            where(Statistics.is_bereal == is_bereal).
            where(Statistics.is_checked.is_(True)).
            order_by(Statistics.puzzle_number)
        )
        return list(result.scalars().all())

async def get_bereal_count(team_id: int, async_session: AsyncSession):
    async with async_session as session:
        result = await session.execute(
            select(func.count())
            .select_from(Statistics)
            .where(
                Statistics.team_id == team_id,
                Statistics.is_bereal.is_(True)
            )
        )
        return result.scalar() or 0


async def get_next_bereal_number(team_id: int, async_session: AsyncSession) -> int:
    """Следующий номер бирила: max(puzzle_number)+1, а не count+1 (дыры в номерах не должны давать коллизию)."""
    async with async_session as session:
        result = await session.execute(
            select(func.max(Statistics.puzzle_number)).where(
                Statistics.team_id == team_id,
                Statistics.is_bereal.is_(True),
            )
        )
        return (result.scalar() or 0) + 1
