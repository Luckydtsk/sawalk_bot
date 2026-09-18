from typing import Literal, Sequence

PuzzleStatus = Literal["none", "pending", "approved", "rejected"]

STATUS_MARK = {
    "none": "❌",
    "pending": "⏳",
    "approved": "✅",
    "rejected": "❌",
}


def _puzzle_cell_index(puzzle_number: int, count_puzzle_in_row: int) -> tuple[int, int]:
    return (puzzle_number - 1) // count_puzzle_in_row, (puzzle_number - 1) % count_puzzle_in_row


def puzzle_number_fits(puzzle_number: int, count_puzzle: int) -> bool:
    return 1 <= puzzle_number <= count_puzzle


def set_puzzle_cell(
    keyboard: list,
    puzzle_number: int,
    count_puzzle_in_row: int,
    status: PuzzleStatus,
) -> list:
    row, col = _puzzle_cell_index(puzzle_number, count_puzzle_in_row)
    # последняя строка — это ["Назад"], её перезаписывать нельзя
    if puzzle_number < 1 or row >= len(keyboard) - 1 or col >= len(keyboard[row]):
        return keyboard
    keyboard[row][col] = f"{puzzle_number} {STATUS_MARK[status]}"
    return keyboard


def edit_puzzle_button(puzzle_number: int, count_puzzle_in_row: int, old_keyboard: list) -> list:
    """Отмечает загадку как отправленную и ожидающую проверки."""
    return set_puzzle_cell(old_keyboard, puzzle_number, count_puzzle_in_row, "pending")


def create_keyboard_list(count_puzzle: int, count_puzzle_in_row: int) -> list:
    puzzles = [f"{i} ❌" for i in range(1, count_puzzle + 1)]
    rows = [puzzles[i : i + count_puzzle_in_row] for i in range(0, len(puzzles), count_puzzle_in_row)]
    rows.append(["Назад"])
    return rows


def apply_submission_status_to_keyboard(
    status_by_number: dict[int, PuzzleStatus],
    count_puzzle: int,
    count_puzzle_in_row: int,
    created_keyboard: list,
) -> list:
    for number in range(1, count_puzzle + 1):
        status = status_by_number.get(number, "none")
        set_puzzle_cell(created_keyboard, number, count_puzzle_in_row, status)
    return created_keyboard


def get_keyboard_after_relogin(
    completed_puzzle: Sequence[int],
    count_puzzle_in_row: int,
    created_keyboard: list,
) -> list:
    """Совместимость: список номеров считается принятыми админом."""
    for number in completed_puzzle:
        set_puzzle_cell(created_keyboard, number, count_puzzle_in_row, "approved")
    return created_keyboard


__all__ = [
    "PuzzleStatus",
    "edit_puzzle_button",
    "create_keyboard_list",
    "get_keyboard_after_relogin",
    "apply_submission_status_to_keyboard",
    "set_puzzle_cell",
    "puzzle_number_fits",
]
