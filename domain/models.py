from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, UniqueConstraint, func, text
from sqlalchemy.orm import Mapped, mapped_column

from domain.database import Base


class Puzzle(Base):
    """_summary_
    Модель таблицы загадка
    Args:
        Base (_type_): Базовый класс для модели из SQLalchemy
    """
    __tablename__ = 'puzzle'
    # Атрибуты сущности
    id: Mapped[int] = mapped_column(primary_key=True)
    text: Mapped[str]
    answer: Mapped[str]
    hint_text: Mapped[str]
    puzzle_number: Mapped[int]
    is_hint_contains_photo: Mapped[bool]
    is_hint_contains_text: Mapped[bool]
    is_contributor: Mapped[bool]
    is_graffiti: Mapped[bool]
    is_bereal: Mapped[bool]
    weight: Mapped[int]


class Statistics(Base):
    """_summary_
    Модель таблицы статистика
    Args:
        Base (_type_): Базовый класс для модели из SQLalchemy
    """
    __tablename__ = 'statistics'
    # Атрибуты сущности
    id: Mapped[int] = mapped_column(primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey('team.id', ondelete="CASCADE"), index=True)
    puzzle_number: Mapped[int] = mapped_column(index=True)
    is_true: Mapped[bool]
    is_hint: Mapped[bool]
    is_contributor: Mapped[bool]
    is_graffiti: Mapped[bool]
    is_checked: Mapped[bool] = mapped_column(default=False)
    is_bereal: Mapped[bool] = mapped_column(default=False)
    answer_text: Mapped[str | None] = mapped_column(default=None)
    photo_path: Mapped[str | None] = mapped_column(default=None)
    reviewed_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("team.id", ondelete="SET NULL"),
        default=None,
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=True,
    )


class Team(Base):
    """_summary_
    Модель таблицы команда
    Args:
        Base (_type_): Базовый класс для модели из SQLalchemy
    """
    __tablename__ = 'team'
    # Атрибуты сущности
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str]
    login: Mapped[str]
    password: Mapped[str]
    is_admin: Mapped[bool]
    is_active: Mapped[bool] # Активна ли в данный момент команда. Чтобы вдруг команда участников забудет выйти из аккаунта, 
    # если у них случится какая-то жесткая проблема


class TeamHint(Base):
    __tablename__ = "team_hint"
    __table_args__ = (
        UniqueConstraint(
            "team_id",
            "puzzle_number",
            "is_contributor",
            "is_graffiti",
            name="uq_team_hint_puzzle",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("team.id", ondelete="CASCADE"), index=True)
    puzzle_number: Mapped[int]
    is_contributor: Mapped[bool] = mapped_column(default=False)
    is_graffiti: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )


class BerealRound(Base):
    __tablename__ = "bereal_round"

    id: Mapped[int] = mapped_column(primary_key=True)
    condition_text: Mapped[str]
    reference_photo_path: Mapped[str]
    duration_seconds: Mapped[int]
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    created_by_id: Mapped[int] = mapped_column(ForeignKey("team.id"))
    is_closed: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("team.id", ondelete="SET NULL"), default=None)
    action: Mapped[str]
    details: Mapped[str] = mapped_column(default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        index=True,
    )


class Announcement(Base):
    __tablename__ = "announcement"

    id: Mapped[int] = mapped_column(primary_key=True)
    text: Mapped[str]
    created_by_id: Mapped[int] = mapped_column(ForeignKey("team.id"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )
