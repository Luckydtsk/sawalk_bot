"""Сетка баллов: команды × обычные загадки, галки и формула Excel/Google."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from sqlalchemy import create_engine, select
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker

from bot.config import settings
from domain.models import Puzzle, Statistics, Team

CHECK = "✓"
HEADER_FILL = PatternFill("solid", fgColor="1F4E79")
WEIGHT_FILL = PatternFill("solid", fgColor="D6EAF8")
SCORE_FILL = PatternFill("solid", fgColor="FFF2CC")
TEAM_FILL = PatternFill("solid", fgColor="F2F2F2")
WHITE_FONT = Font(color="FFFFFF", bold=True)
BOLD = Font(bold=True)
CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
LEFT = Alignment(horizontal="left", vertical="center")
THIN = Border(
    left=Side(style="thin", color="B0B0B0"),
    right=Side(style="thin", color="B0B0B0"),
    top=Side(style="thin", color="B0B0B0"),
    bottom=Side(style="thin", color="B0B0B0"),
)


@dataclass(frozen=True)
class ScoreGridData:
    puzzles: list[tuple[int, int]]
    teams: list[tuple[str, dict[int, tuple[bool, bool]]]]
    updated_at: datetime


def _engine():
    url = URL.create(
        drivername="postgresql+psycopg2",
        username=settings.db_user,
        password=settings.db_pass,
        host=settings.db_host,
        port=int(settings.db_port),
        database=settings.db_name,
    )
    return create_engine(url)


def _puzzle_numbers_and_weights(session) -> list[tuple[int, int]]:
    puzzles = session.execute(
        select(Puzzle)
        .where(
            Puzzle.is_contributor.is_(False),
            Puzzle.is_graffiti.is_(False),
            Puzzle.is_bereal.is_(False),
        )
        .order_by(Puzzle.puzzle_number)
    ).scalars().all()
    weights = {puzzle.puzzle_number: puzzle.weight for puzzle in puzzles}
    count = max(
        [settings.standart_puzzle_count, *weights.keys()],
        default=settings.standart_puzzle_count,
    )
    return [(number, int(weights.get(number) or 0)) for number in range(1, count + 1)]


def _accepted_by_team(session) -> dict[int, dict[int, tuple[bool, bool]]]:
    best: dict[tuple[int, int], Statistics] = {}
    rows = session.execute(
        select(Statistics).where(
            Statistics.is_contributor.is_(False),
            Statistics.is_graffiti.is_(False),
            Statistics.is_bereal.is_(False),
        )
    ).scalars().all()
    for stat in rows:
        key = (stat.team_id, stat.puzzle_number)
        previous = best.get(key)
        rank = (bool(stat.is_checked and stat.is_true), bool(stat.is_checked), stat.id)
        if previous is None:
            best[key] = stat
            continue
        previous_rank = (
            bool(previous.is_checked and previous.is_true),
            bool(previous.is_checked),
            previous.id,
        )
        if rank > previous_rank:
            best[key] = stat

    result: dict[int, dict[int, tuple[bool, bool]]] = {}
    for (team_id, number), stat in best.items():
        solved = bool(stat.is_checked and stat.is_true)
        result.setdefault(team_id, {})[number] = (
            solved,
            bool(stat.is_hint) if solved else False,
        )
    return result


def load_score_grid() -> ScoreGridData:
    engine = _engine()
    SessionLocal = sessionmaker(bind=engine)
    with SessionLocal() as session:
        puzzles = _puzzle_numbers_and_weights(session)
        accepted = _accepted_by_team(session)
        teams = session.execute(
            select(Team).where(Team.is_admin.is_(False)).order_by(Team.title)
        ).scalars().all()
    return ScoreGridData(
        puzzles=puzzles,
        teams=[(team.title, accepted.get(team.id, {})) for team in teams],
        updated_at=datetime.now(),
    )


def _mark(flag: bool) -> str:
    return CHECK if flag else ""


def _solved_formula(solved_cell: str, hint_cell: str, weight_cell: str) -> str:
    solved = f'OR({solved_cell}="✓",{solved_cell}=1,{solved_cell}=TRUE,{solved_cell}="да")'
    hinted = f'OR({hint_cell}="✓",{hint_cell}=1,{hint_cell}=TRUE,{hint_cell}="да")'
    return f"IF({solved},IF({hinted},INT({weight_cell}*0.5),{weight_cell}),0)"


def score_formula(row: int, puzzle_count: int) -> str:
    parts = [
        _solved_formula(
            f"{get_column_letter(2 + index * 2)}{row}",
            f"{get_column_letter(3 + index * 2)}{row}",
            f"{get_column_letter(2 + index * 2)}$2",
        )
        for index in range(puzzle_count)
    ]
    return "=" + "+".join(parts) if parts else "=0"


def grid_values(data: ScoreGridData) -> list[list[object]]:
    puzzle_count = len(data.puzzles)
    header = ["Команда"]
    for number, _weight in data.puzzles:
        header.extend([f"№{number}", "подсказка"])
    header.append("Баллы")

    weights: list[object] = ["Вес"]
    for _number, weight in data.puzzles:
        weights.extend([weight, ""])
    weights.append(data.updated_at.strftime("обновлено %d.%m %H:%M"))

    rows: list[list[object]] = [header, weights]
    for offset, (title, marks) in enumerate(data.teams):
        row_number = 3 + offset
        row: list[object] = [title]
        for number, _weight in data.puzzles:
            solved, hint = marks.get(number, (False, False))
            row.append(_mark(solved))
            row.append(_mark(hint and solved))
        row.append(score_formula(row_number, puzzle_count))
        rows.append(row)
    return rows


def write_score_xlsx(data: ScoreGridData, output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    puzzle_count = len(data.puzzles)
    score_col = 2 + puzzle_count * 2
    last_col = get_column_letter(score_col)
    values = grid_values(data)

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Баллы"

    for row_index, row in enumerate(values, start=1):
        for column_index, value in enumerate(row, start=1):
            cell = sheet.cell(row=row_index, column=column_index, value=value if value != "" else None)
            cell.border = THIN
            if row_index == 1:
                cell.font = WHITE_FONT
                cell.fill = HEADER_FILL
                cell.alignment = CENTER
            elif row_index == 2:
                cell.font = BOLD
                cell.fill = WEIGHT_FILL
                cell.alignment = CENTER
            elif column_index == 1:
                cell.alignment = LEFT
                cell.fill = TEAM_FILL
            elif column_index == score_col:
                cell.alignment = CENTER
                cell.fill = SCORE_FILL
                cell.font = BOLD
            else:
                cell.alignment = CENTER

    sheet.freeze_panes = "B3"
    last_row = max(2, len(values))
    sheet.auto_filter.ref = f"A1:{last_col}{last_row}"
    sheet.column_dimensions["A"].width = 28
    for column in range(2, score_col):
        sheet.column_dimensions[get_column_letter(column)].width = 12
    sheet.column_dimensions[last_col].width = 18
    sheet.row_dimensions[1].height = 22
    sheet.sheet_view.showGridLines = False

    note = workbook.create_sheet("Как считать")
    note["A1"] = (
        "Галки можно менять руками: ✓, да, 1 или TRUE. "
        "Пустая ячейка — загадка не засчитана. "
        "Баллы справа — формула: без подсказки весь вес, с подсказкой половина. "
        "В сетке только обычные загадки."
    )
    note["A1"].alignment = Alignment(wrap_text=True, vertical="top")
    note.merge_cells("A1:F8")
    note.column_dimensions["A"].width = 20

    workbook.save(output_path)
    return output_path


def export_score_grid(output_path: Path) -> Path:
    path = Path(output_path).expanduser()
    if not path.is_absolute():
        path = Path(__file__).resolve().parents[2] / path
    return write_score_xlsx(load_score_grid(), path)
