"""Сетка баллов САВОК: данные из БД, галочки ИСТИНА/ЛОЖЬ, формула Excel."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from sqlalchemy import create_engine, select
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker

from bot.config import settings
from domain.models import Puzzle, Statistics, Team

YES = "ИСТИНА"
NO = "ЛОЖЬ"
LIST_SHEET = "Списки"

HEADER_FILL = PatternFill("solid", fgColor="1F4E79")
WEIGHT_FILL = PatternFill("solid", fgColor="D6EAF8")
SCORE_FILL = PatternFill("solid", fgColor="FFF2CC")
TEAM_FILL = PatternFill("solid", fgColor="F2F2F2")
SECTION_FILL = PatternFill("solid", fgColor="2E75B6")
TRUE_FILL = PatternFill("solid", fgColor="C6EFCE")
FALSE_FILL = PatternFill("solid", fgColor="F2F2F2")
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


@dataclass
class TeamMarks:
    title: str
    regular: dict[int, tuple[bool, bool]] = field(default_factory=dict)
    partner: dict[int, bool] = field(default_factory=dict)
    graffiti: dict[int, bool] = field(default_factory=dict)
    bereal: int = 0
    db_total: int = 0


@dataclass
class ScoreGridData:
    regular: list[tuple[int, int]]
    partner: list[tuple[int, int]]
    graffiti: list[tuple[int, int]]
    teams: list[TeamMarks]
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


def _puzzles_of(session, *, contributor: bool, graffiti: bool) -> list[tuple[int, int]]:
    rows = session.execute(
        select(Puzzle)
        .where(
            Puzzle.is_contributor.is_(contributor),
            Puzzle.is_graffiti.is_(graffiti),
            Puzzle.is_bereal.is_(False),
        )
        .order_by(Puzzle.puzzle_number)
    ).scalars().all()
    return [(puzzle.puzzle_number, int(puzzle.weight)) for puzzle in rows]


def _best_stat(rows: list[Statistics]) -> dict[tuple[str, int], Statistics]:
    best: dict[tuple[str, int], Statistics] = {}
    for stat in rows:
        if stat.is_bereal:
            kind = "bereal"
        elif stat.is_graffiti:
            kind = "graffiti"
        elif stat.is_contributor:
            kind = "partner"
        else:
            kind = "regular"
        key = (kind, stat.puzzle_number)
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
    return best


def grid_total(team: TeamMarks, data: ScoreGridData) -> int:
    """Та же логика, что в формуле Excel и в calculate_statistics."""
    total = 0
    for number, weight in data.regular:
        solved, hint = team.regular.get(number, (False, False))
        if solved:
            total += int(weight * 0.5) if hint else weight
    for number, weight in data.partner:
        if team.partner.get(number):
            total += weight
    for number, weight in data.graffiti:
        if team.graffiti.get(number):
            total += weight
    return total + team.bereal


def _flag(value: bool) -> str:
    return YES if value else NO


def load_score_grid() -> ScoreGridData:
    from calculate_statistics import calculate_team_scores

    engine = _engine()
    SessionLocal = sessionmaker(bind=engine)
    with SessionLocal() as session:
        regular = _puzzles_of(session, contributor=False, graffiti=False)
        partner = _puzzles_of(session, contributor=True, graffiti=False)
        graffiti = _puzzles_of(session, contributor=False, graffiti=True)
        teams = session.execute(
            select(Team).where(Team.is_admin.is_(False)).order_by(Team.title)
        ).scalars().all()
        db_totals = {item.team_id: item.total for item in calculate_team_scores(session)}

        marks: list[TeamMarks] = []
        for team in teams:
            stats = session.execute(
                select(Statistics).where(Statistics.team_id == team.id)
            ).scalars().all()
            best = _best_stat(stats)
            team_marks = TeamMarks(title=team.title, db_total=db_totals.get(team.id, 0))
            for (kind, number), stat in best.items():
                solved = bool(stat.is_checked and stat.is_true)
                if kind == "regular":
                    team_marks.regular[number] = (solved, bool(stat.is_hint))
                elif kind == "partner":
                    team_marks.partner[number] = solved
                elif kind == "graffiti":
                    team_marks.graffiti[number] = solved
            team_marks.bereal = sum(
                1 for stat in stats if stat.is_bereal and stat.is_checked and stat.is_true
            )
            marks.append(team_marks)

    return ScoreGridData(
        regular=regular,
        partner=partner,
        graffiti=graffiti,
        teams=marks,
        updated_at=datetime.now(),
    )


def _col(index: int) -> str:
    return get_column_letter(index)


def _is_yes(cell: str) -> str:
    return f'OR({cell}="{YES}";{cell}=TRUE;{cell}=1)'


def _regular_formula(solved: str, hint: str, weight: str) -> str:
    return f"IF({_is_yes(solved)};IF({_is_yes(hint)};INT({weight}/2);{weight});0)"


def _flag_formula(flag: str, weight: str) -> str:
    return f"IF({_is_yes(flag)};{weight};0)"


def _score_formula(
    row: int,
    *,
    regular: list[tuple[int, int]],
    partner: list[tuple[int, int]],
    graffiti: list[tuple[int, int]],
    weight_row: int,
) -> str:
    parts: list[str] = []
    column = 2
    for _number, _weight in regular:
        solved = f"{_col(column)}{row}"
        hint = f"{_col(column + 1)}{row}"
        weight = f"{_col(column)}${weight_row}"
        parts.append(_regular_formula(solved, hint, weight))
        column += 2
    for group in (partner, graffiti):
        for _number, _weight in group:
            flag = f"{_col(column)}{row}"
            weight = f"{_col(column)}${weight_row}"
            parts.append(_flag_formula(flag, weight))
            column += 1
    bereal = f"{_col(column)}{row}"
    parts.append(f"N({bereal})")
    return "=" + "+".join(parts) if parts else "=0"


def _style_header(cell, fill=HEADER_FILL) -> None:
    cell.font = WHITE_FONT
    cell.fill = fill
    cell.alignment = CENTER
    cell.border = THIN


def write_score_xlsx(data: ScoreGridData, output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Баллы"

    lists = workbook.create_sheet(LIST_SHEET)
    lists["A1"] = YES
    lists["A2"] = NO
    lists.sheet_state = "hidden"

    header_row = 1
    kind_row = 2
    weight_row = 3
    first_data_row = 4
    last_data_row = first_data_row + max(len(data.teams) - 1, 0)

    sheet.cell(header_row, 1, "Команда")
    sheet.cell(kind_row, 1, "")
    _style_header(sheet.cell(header_row, 1))
    _style_header(sheet.cell(kind_row, 1))
    weight_title = sheet.cell(weight_row, 1, "Вес")
    weight_title.font = BOLD
    weight_title.fill = WEIGHT_FILL
    weight_title.alignment = CENTER
    weight_title.border = THIN

    column = 2
    for number, weight in data.regular:
        solved_col = column
        hint_col = column + 1
        sheet.merge_cells(
            start_row=header_row,
            start_column=solved_col,
            end_row=header_row,
            end_column=hint_col,
        )
        _style_header(sheet.cell(header_row, solved_col, f"№{number}"))
        _style_header(sheet.cell(header_row, hint_col))
        _style_header(sheet.cell(kind_row, solved_col, "верно"))
        _style_header(sheet.cell(kind_row, hint_col, "подсказка"))
        for col, value in ((solved_col, weight), (hint_col, None)):
            cell = sheet.cell(weight_row, col, value)
            cell.fill = WEIGHT_FILL
            cell.font = BOLD
            cell.alignment = CENTER
            cell.border = THIN
        column += 2

    def add_flag_section(title: str, puzzles: list[tuple[int, int]]) -> None:
        nonlocal column
        start = column
        for number, weight in puzzles:
            _style_header(
                sheet.cell(header_row, column, title if column == start else ""),
                SECTION_FILL,
            )
            _style_header(sheet.cell(kind_row, column, f"№{number}"))
            cell = sheet.cell(weight_row, column, weight)
            cell.fill = WEIGHT_FILL
            cell.font = BOLD
            cell.alignment = CENTER
            cell.border = THIN
            column += 1
        if puzzles and column - 1 > start:
            sheet.merge_cells(
                start_row=header_row,
                start_column=start,
                end_row=header_row,
                end_column=column - 1,
            )
            sheet.cell(header_row, start, title)

    add_flag_section("Партнёры", data.partner)
    add_flag_section("Граффити", data.graffiti)

    bereal_col = column
    last_flag_col = bereal_col - 1
    _style_header(sheet.cell(header_row, bereal_col, "Бирил"), SECTION_FILL)
    _style_header(sheet.cell(kind_row, bereal_col, "шт"))
    bereal_weight = sheet.cell(weight_row, bereal_col, 1)
    bereal_weight.fill = WEIGHT_FILL
    bereal_weight.font = BOLD
    bereal_weight.alignment = CENTER
    bereal_weight.border = THIN
    column += 1

    score_col = column
    _style_header(sheet.cell(header_row, score_col, "Баллы"))
    _style_header(sheet.cell(kind_row, score_col, data.updated_at.strftime("%d.%m %H:%M")))
    score_weight = sheet.cell(weight_row, score_col)
    score_weight.fill = WEIGHT_FILL
    score_weight.border = THIN
    db_col = column + 1
    _style_header(sheet.cell(header_row, db_col, "Из БД"))
    _style_header(sheet.cell(kind_row, db_col, "контроль"))
    db_weight = sheet.cell(weight_row, db_col)
    db_weight.fill = WEIGHT_FILL
    db_weight.border = THIN
    last_col = db_col

    for offset, team in enumerate(data.teams):
        row = first_data_row + offset
        name = sheet.cell(row, 1, team.title)
        name.alignment = LEFT
        name.fill = TEAM_FILL
        name.border = THIN
        name.font = BOLD

        column = 2
        for number, _weight in data.regular:
            solved, hint = team.regular.get(number, (False, False))
            for col, value in ((column, _flag(solved)), (column + 1, _flag(hint))):
                cell = sheet.cell(row, col, value)
                cell.alignment = CENTER
                cell.border = THIN
            column += 2
        for number, _weight in data.partner:
            cell = sheet.cell(row, column, _flag(team.partner.get(number, False)))
            cell.alignment = CENTER
            cell.border = THIN
            column += 1
        for number, _weight in data.graffiti:
            cell = sheet.cell(row, column, _flag(team.graffiti.get(number, False)))
            cell.alignment = CENTER
            cell.border = THIN
            column += 1
        bereal_cell = sheet.cell(row, bereal_col, team.bereal)
        bereal_cell.alignment = CENTER
        bereal_cell.border = THIN
        score_cell = sheet.cell(
            row,
            score_col,
            _score_formula(
                row,
                regular=data.regular,
                partner=data.partner,
                graffiti=data.graffiti,
                weight_row=weight_row,
            ),
        )
        score_cell.alignment = CENTER
        score_cell.fill = SCORE_FILL
        score_cell.font = BOLD
        score_cell.border = THIN
        db_cell = sheet.cell(row, db_col, team.db_total)
        db_cell.alignment = CENTER
        db_cell.fill = SCORE_FILL
        db_cell.font = BOLD
        db_cell.border = THIN

    if data.teams and last_flag_col >= 2:
        flag_range = f"B{first_data_row}:{_col(last_flag_col)}{last_data_row}"
        sheet.conditional_formatting.add(
            flag_range,
            CellIsRule(operator="equal", formula=[f'"{YES}"'], fill=TRUE_FILL),
        )
        sheet.conditional_formatting.add(
            flag_range,
            CellIsRule(operator="equal", formula=[f'"{NO}"'], fill=FALSE_FILL),
        )
        dv = DataValidation(
            type="list",
            formula1=f"{LIST_SHEET}!$A$1:$A$2",
            allow_blank=False,
            showDropDown=False,
            showErrorMessage=True,
            errorTitle="Нужна галочка",
            error="Выбери ИСТИНА или ЛОЖЬ из списка",
            promptTitle="Галочка",
            prompt="Кликни ячейку и выбери ИСТИНА или ЛОЖЬ",
            showInputMessage=True,
        )
        dv.errorStyle = "stop"
        sheet.add_data_validation(dv)
        dv.add(flag_range)

    sheet.freeze_panes = "B4"
    sheet.column_dimensions["A"].width = 28
    for col in range(2, last_col + 1):
        sheet.column_dimensions[_col(col)].width = 12 if col >= score_col else 11
    sheet.row_dimensions[header_row].height = 22
    sheet.row_dimensions[kind_row].height = 22
    sheet.sheet_view.showGridLines = False
    sheet.print_title_rows = "1:3"

    note = workbook.create_sheet("Как считать")
    note["A1"] = (
        "Галочки — ИСТИНА / ЛОЖЬ. Кликни ячейку и выбери значение из списка.\n"
        "ИСТИНА в колонке «верно» = ответ засчитан (is_checked и is_true в БД).\n"
        "ИСТИНА в колонке «подсказка» = на обычной загадке баллы делятся пополам.\n"
        "Партнёры, граффити и бирил подсказкой не режутся.\n"
        "Колонка «Баллы» — живая формула Excel (можно править галочки и веса).\n"
        "Колонка «Из БД» — контрольная сумма из PostgreSQL на момент выгрузки."
    )
    note["A1"].alignment = Alignment(wrap_text=True, vertical="top")
    note.merge_cells("A1:G10")
    note.column_dimensions["A"].width = 22

    workbook.save(output_path)
    return output_path


def export_score_grid(output_path: Path) -> Path:
    path = Path(output_path).expanduser()
    if not path.is_absolute():
        path = Path(__file__).resolve().parents[2] / path
    data = load_score_grid()
    mismatches = [
        team.title
        for team in data.teams
        if grid_total(team, data) != team.db_total
    ]
    if mismatches:
        raise RuntimeError(
            "Сетка и calculate_statistics разошлись для: " + ", ".join(mismatches)
        )
    return write_score_xlsx(data, path)
