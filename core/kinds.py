from __future__ import annotations

from enum import Enum

from core.errors import ValidationAppError


class PuzzleKind(str, Enum):
    standart = "standart"
    contributor = "contributor"
    graffiti = "graffiti"
    bereal = "bereal"


KIND_LABELS = {
    PuzzleKind.standart: "обычная",
    PuzzleKind.contributor: "партнёрская",
    PuzzleKind.graffiti: "тренажёр",
    PuzzleKind.bereal: "бирил",
}


def flags_from_kind(kind: PuzzleKind) -> dict[str, bool]:
    return {
        "is_contributor": kind == PuzzleKind.contributor,
        "is_graffiti": kind == PuzzleKind.graffiti,
        "is_bereal": kind == PuzzleKind.bereal,
    }


def kind_from_flags(*, is_contributor: bool, is_graffiti: bool, is_bereal: bool) -> PuzzleKind:
    if is_bereal:
        return PuzzleKind.bereal
    if is_graffiti:
        return PuzzleKind.graffiti
    if is_contributor:
        return PuzzleKind.contributor
    return PuzzleKind.standart


def parse_kind(value: str) -> PuzzleKind:
    try:
        return PuzzleKind(value)
    except ValueError as exc:
        raise ValidationAppError("Неизвестный тип задания") from exc
