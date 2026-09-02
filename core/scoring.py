from __future__ import annotations

from dataclasses import dataclass, field

from domain.models import Puzzle, Statistics

WITH_HINT_MULTIPLIER = 0.5
BEREAL_POINTS = 1


@dataclass
class CellScore:
    puzzle_number: int
    points: int | None
    status: str
    with_hint: bool = False


@dataclass
class TeamScore:
    team_id: int
    title: str
    login: str
    standart: list[CellScore] = field(default_factory=list)
    contributor: list[CellScore] = field(default_factory=list)
    graffiti: list[CellScore] = field(default_factory=list)
    bereal: list[CellScore] = field(default_factory=list)
    total: int = 0


def puzzle_key(puzzle_number: int, is_contributor: bool, is_graffiti: bool, is_bereal: bool) -> tuple:
    return puzzle_number, is_contributor, is_graffiti, is_bereal


def score_for_answer(stat: Statistics, weight: int) -> int:
    if not stat.is_checked or not stat.is_true:
        return 0
    if stat.is_bereal:
        return BEREAL_POINTS
    if (
        stat.is_hint
        and not stat.is_contributor
        and not stat.is_graffiti
        and not stat.is_bereal
    ):
        return int(weight * WITH_HINT_MULTIPLIER)
    return weight


def _status_of(stat: Statistics) -> str:
    if not stat.is_checked:
        return "pending"
    return "approved" if stat.is_true else "rejected"


def _latest_by_puzzle(stats: list[Statistics]) -> dict[tuple, Statistics]:
    latest: dict[tuple, Statistics] = {}
    for stat in stats:
        key = puzzle_key(stat.puzzle_number, stat.is_contributor, stat.is_graffiti, stat.is_bereal)
        previous = latest.get(key)
        if previous is None or stat.id > previous.id:
            latest[key] = stat
    return latest


def build_team_score(
    team_id: int,
    title: str,
    login: str,
    stats: list[Statistics],
    puzzles: list[Puzzle],
) -> TeamScore:
    weights: dict[tuple, int] = {
        puzzle_key(p.puzzle_number, p.is_contributor, p.is_graffiti, p.is_bereal): p.weight
        for p in puzzles
    }
    latest = _latest_by_puzzle(stats)
    result = TeamScore(team_id=team_id, title=title, login=login)

    scored_keys: set[tuple] = set()
    for key, stat in latest.items():
        weight = BEREAL_POINTS if stat.is_bereal else weights.get(key, 0)
        points = score_for_answer(stat, weight)
        cell = CellScore(
            puzzle_number=stat.puzzle_number,
            points=points if stat.is_checked and stat.is_true else None,
            status=_status_of(stat),
            with_hint=stat.is_hint,
        )
        if stat.is_bereal:
            result.bereal.append(cell)
        elif stat.is_graffiti:
            result.graffiti.append(cell)
        elif stat.is_contributor:
            result.contributor.append(cell)
        else:
            result.standart.append(cell)
        if points > 0 and key not in scored_keys:
            result.total += points
            scored_keys.add(key)

    result.standart.sort(key=lambda item: item.puzzle_number)
    result.contributor.sort(key=lambda item: item.puzzle_number)
    result.graffiti.sort(key=lambda item: item.puzzle_number)
    result.bereal.sort(key=lambda item: item.puzzle_number)
    return result
