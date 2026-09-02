from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from core.repositories.puzzle import list_all_puzzles
from core.repositories.statistics import list_all_non_admin_statistics
from core.repositories.team import list_teams
from core.scoring import TeamScore, build_team_score


async def leaderboard(session: AsyncSession) -> list[TeamScore]:
    teams = await list_teams(session, admins=False)
    puzzles = await list_all_puzzles(session)
    stats = await list_all_non_admin_statistics(session)
    stats_by_team: dict[int, list] = {}
    for stat in stats:
        stats_by_team.setdefault(stat.team_id, []).append(stat)

    scores = [
        build_team_score(
            team.id,
            team.title,
            team.login,
            stats_by_team.get(team.id, []),
            puzzles,
        )
        for team in teams
    ]
    scores.sort(key=lambda item: (-item.total, item.title.casefold()))
    return scores
