"""statistics.answer_text и statistics.photo_path

Ответ команды и путь к её фото нужны, чтобы восстановить ревью после перезапуска бота.

На текущей прод-базе эти колонки уже созданы вручную, поэтому миграция идемпотентна
(IF NOT EXISTS) и безопасна для любого окружения.

Revision ID: a3f5c81b7e04
Revises: f1638213b691
Create Date: 2026-09-18 21:10:00.000000

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'a3f5c81b7e04'
down_revision: Union[str, Sequence[str], None] = 'f1638213b691'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("ALTER TABLE statistics ADD COLUMN IF NOT EXISTS answer_text VARCHAR")
    op.execute("ALTER TABLE statistics ADD COLUMN IF NOT EXISTS photo_path VARCHAR")


def downgrade() -> None:
    """Downgrade schema."""
    op.execute("ALTER TABLE statistics DROP COLUMN IF EXISTS photo_path")
    op.execute("ALTER TABLE statistics DROP COLUMN IF EXISTS answer_text")
