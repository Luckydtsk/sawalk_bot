"""web app tables, review metadata and unique answer constraints

Revision ID: b7c1e4a90d12
Revises: f1638213b691
Create Date: 2026-09-02 23:50:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b7c1e4a90d12"
down_revision: Union[str, Sequence[str], None] = "f1638213b691"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("statistics", sa.Column("answer_text", sa.String(), nullable=True))
    op.add_column("statistics", sa.Column("photo_path", sa.String(), nullable=True))
    op.add_column("statistics", sa.Column("reviewed_by_id", sa.Integer(), nullable=True))
    op.add_column(
        "statistics",
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "statistics",
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
    )
    op.create_foreign_key(
        "fk_statistics_reviewed_by_id",
        "statistics",
        "team",
        ["reviewed_by_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.execute(
        """
        DELETE FROM statistics a
        USING statistics b
        WHERE a.id < b.id
          AND a.team_id = b.team_id
          AND a.puzzle_number = b.puzzle_number
          AND a.is_contributor = b.is_contributor
          AND a.is_graffiti = b.is_graffiti
          AND a.is_bereal = b.is_bereal
          AND a.is_checked IS FALSE
          AND b.is_checked IS FALSE
        """
    )
    op.execute(
        """
        DELETE FROM statistics a
        USING statistics b
        WHERE a.id < b.id
          AND a.team_id = b.team_id
          AND a.puzzle_number = b.puzzle_number
          AND a.is_contributor = b.is_contributor
          AND a.is_graffiti = b.is_graffiti
          AND a.is_bereal = b.is_bereal
          AND a.is_checked IS TRUE AND a.is_true IS TRUE
          AND b.is_checked IS TRUE AND b.is_true IS TRUE
        """
    )

    op.create_index(
        "uq_statistics_pending",
        "statistics",
        ["team_id", "puzzle_number", "is_contributor", "is_graffiti", "is_bereal"],
        unique=True,
        postgresql_where=sa.text("is_checked IS FALSE"),
    )
    op.create_index(
        "uq_statistics_accepted",
        "statistics",
        ["team_id", "puzzle_number", "is_contributor", "is_graffiti", "is_bereal"],
        unique=True,
        postgresql_where=sa.text("is_checked IS TRUE AND is_true IS TRUE"),
    )

    op.create_table(
        "team_hint",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("team_id", sa.Integer(), sa.ForeignKey("team.id", ondelete="CASCADE"), nullable=False),
        sa.Column("puzzle_number", sa.Integer(), nullable=False),
        sa.Column("is_contributor", sa.Boolean(), nullable=False),
        sa.Column("is_graffiti", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint(
            "team_id",
            "puzzle_number",
            "is_contributor",
            "is_graffiti",
            name="uq_team_hint_puzzle",
        ),
    )
    op.create_index("ix_team_hint_team_id", "team_hint", ["team_id"])

    op.create_table(
        "bereal_round",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("condition_text", sa.String(), nullable=False),
        sa.Column("reference_photo_path", sa.String(), nullable=False),
        sa.Column("duration_seconds", sa.Integer(), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("team.id"), nullable=False),
        sa.Column("is_closed", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.create_index("ix_bereal_round_ends_at", "bereal_round", ["ends_at"])

    op.create_table(
        "audit_log",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("actor_id", sa.Integer(), sa.ForeignKey("team.id", ondelete="SET NULL"), nullable=True),
        sa.Column("action", sa.String(), nullable=False),
        sa.Column("details", sa.String(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_audit_log_created_at", "audit_log", ["created_at"])

    op.create_table(
        "announcement",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("text", sa.String(), nullable=False),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("team.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.execute(
        """
        UPDATE team SET login = login || '_' || id
        WHERE id NOT IN (
            SELECT MIN(id) FROM team GROUP BY login
        )
        """
    )
    op.create_unique_constraint("uq_team_login", "team", ["login"])


def downgrade() -> None:
    op.drop_constraint("uq_team_login", "team", type_="unique")
    op.drop_table("announcement")
    op.drop_index("ix_audit_log_created_at", table_name="audit_log")
    op.drop_table("audit_log")
    op.drop_index("ix_bereal_round_ends_at", table_name="bereal_round")
    op.drop_table("bereal_round")
    op.drop_index("ix_team_hint_team_id", table_name="team_hint")
    op.drop_table("team_hint")
    op.drop_index("uq_statistics_accepted", table_name="statistics")
    op.drop_index("uq_statistics_pending", table_name="statistics")
    op.drop_constraint("fk_statistics_reviewed_by_id", "statistics", type_="foreignkey")
    op.drop_column("statistics", "created_at")
    op.drop_column("statistics", "reviewed_at")
    op.drop_column("statistics", "reviewed_by_id")
    op.drop_column("statistics", "photo_path")
    op.drop_column("statistics", "answer_text")
