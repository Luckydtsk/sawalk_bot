"""
Подсчёт итоговых баллов команд после мероприятия.

Запуск из корня проекта:
  python calculate_statistics.py
  python calculate_statistics.py --details          # разбивка по заданиям
  python calculate_statistics.py --team "Пятка"     # одна команда
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field

from sqlalchemy import create_engine, select
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session, sessionmaker

from bot.config import settings
from domain.models import Puzzle, Statistics, Team

WITH_HINT_MULTIPLIER = 0.5
BEREAL_POINTS = 1


@dataclass
class TaskScore:
    kind: str
    puzzle_number: int
    points: int
    with_hint: bool


@dataclass
class TeamScore:
    team_id: int
    title: str
    login: str
    total: int = 0
    tasks: list[TaskScore] = field(default_factory=list)


def _puzzle_kind(stat: Statistics) -> str:
    if stat.is_bereal:
        return "бирил"
    if stat.is_graffiti:
        return "тренажёр"
    if stat.is_contributor:
        return "партнёрская"
    return "обычная"


def _find_puzzle_weight(session: Session, stat: Statistics) -> int:
    if stat.is_bereal:
        return BEREAL_POINTS

    puzzle = session.execute(
        select(Puzzle.weight).where(
            Puzzle.puzzle_number == stat.puzzle_number,
            Puzzle.is_contributor == stat.is_contributor,
            Puzzle.is_graffiti == stat.is_graffiti,
            Puzzle.is_bereal == stat.is_bereal,
        )
    ).scalar_one_or_none()

    return puzzle if puzzle is not None else 0


def _score_for_answer(stat: Statistics, weight: int) -> int:
    if not stat.is_checked or not stat.is_true:
        return 0

    if (
        stat.is_hint
        and not stat.is_contributor
        and not stat.is_graffiti
        and not stat.is_bereal
    ):
        return int(weight * WITH_HINT_MULTIPLIER)

    return weight


def _load_teams(session: Session, team_filter: str | None) -> list[Team]:
    query = select(Team).where(Team.is_admin.is_(False)).order_by(Team.title)
    teams = list(session.execute(query).scalars().all())
    if team_filter:
        needle = team_filter.casefold()
        teams = [t for t in teams if needle in t.title.casefold() or needle in t.login.casefold()]
    return teams


def calculate_team_scores(session: Session, team_filter: str | None = None) -> list[TeamScore]:
    results: list[TeamScore] = []

    for team in _load_teams(session, team_filter):
        team_score = TeamScore(team_id=team.id, title=team.title, login=team.login)

        stats = session.execute(
            select(Statistics)
            .where(Statistics.team_id == team.id)
            .where(Statistics.is_checked.is_(True))
            .order_by(
                Statistics.is_bereal,
                Statistics.is_graffiti.desc(),
                Statistics.is_contributor,
                Statistics.puzzle_number,
            )
        ).scalars().all()

        for stat in stats:
            weight = _find_puzzle_weight(session, stat)
            points = _score_for_answer(stat, weight)
            if points <= 0:
                continue

            team_score.tasks.append(
                TaskScore(
                    kind=_puzzle_kind(stat),
                    puzzle_number=stat.puzzle_number,
                    points=points,
                    with_hint=stat.is_hint,
                )
            )
            team_score.total += points

        results.append(team_score)

    results.sort(key=lambda item: (-item.total, item.title.casefold()))
    return results


def _print_leaderboard(scores: list[TeamScore]) -> None:
    if not scores:
        print("Команды не найдены.")
        return

    print()
    print(f"{'Место':<6} {'Баллы':<6} {'Команда':<35} {'Логин'}")
    print("-" * 70)
    for place, team in enumerate(scores, start=1):
        print(f"{place:<6} {team.total:<6} {team.title:<35} {team.login}")
    print("-" * 70)
    print(f"Всего команд: {len(scores)}")


def _print_details(scores: list[TeamScore]) -> None:
    for team in scores:
        print()
        print(f"=== {team.title} ({team.login}) — {team.total} балл(ов) ===")
        if not team.tasks:
            print("  (нет принятых ответов)")
            continue
        for task in team.tasks:
            hint = ", с подсказкой" if task.with_hint else ""
            print(f"  • {task.kind} №{task.puzzle_number}: +{task.points}{hint}")


def _create_session() -> Session:
    url = URL.create(
        drivername="postgresql+psycopg2",
        username=settings.db_user,
        password=settings.db_pass,
        host=settings.db_host,
        port=int(settings.db_port),
        database=settings.db_name,
    )
    engine = create_engine(url)
    SessionLocal = sessionmaker(bind=engine)
    return SessionLocal()


def main() -> None:
    parser = argparse.ArgumentParser(description="Итоговая таблица баллов команд САВОК")
    parser.add_argument(
        "--details",
        action="store_true",
        help="Показать разбивку по заданиям для каждой команды",
    )
    parser.add_argument(
        "--team",
        help="Фильтр по названию или логину команды (подстрока)",
    )
    args = parser.parse_args()

    with _create_session() as session:
        scores = calculate_team_scores(session, team_filter=args.team)

    _print_leaderboard(scores)
    if args.details:
        _print_details(scores)


if __name__ == "__main__":
    main()
