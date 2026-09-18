from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import ForeignKey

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
    # Ответ команды и путь к её фото: нужны, чтобы восстановить ревью после перезапуска бота
    answer_text: Mapped[str | None] = mapped_column(default=None)
    photo_path: Mapped[str | None] = mapped_column(default=None)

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