from __future__ import annotations

from pydantic import BaseModel


class LoginRequest(BaseModel):
    login: str
    password: str


class TeamOut(BaseModel):
    id: int
    title: str
    login: str
    is_admin: bool
    is_active: bool = True


class PuzzleCardOut(BaseModel):
    number: int
    kind: str
    kind_label: str
    status: str
    can_submit: bool
    has_hint: bool
    hint_available: bool
    weight: int


class AccountCreate(BaseModel):
    title: str
    login: str
    password: str
    is_admin: bool = False


class AccountUpdate(BaseModel):
    title: str | None = None
    is_active: bool | None = None
    is_admin: bool | None = None


class PasswordReset(BaseModel):
    password: str


class AnnouncementIn(BaseModel):
    text: str


class ReviewOut(BaseModel):
    statistics_id: int
    won: bool
    already_reviewed: bool
    is_true: bool | None
    verdict: str | None
    reviewed_by: str | None
    reviewed_by_login: str | None
    team_id: int
    team_title: str
    kind: str
    puzzle_number: int
