"""practice_knowledge_tests: testul de cunostinte ca date

Plicul 279 (C2-P1). Trei tabele goale si patru coloane cu valori implicite:
- practice_knowledge_tests: un test pe curs si versiune, incarcat octet cu octet din fisierul
  aprobat (amprenta lui in `source_sha256`); o singura versiune activa pe curs;
- practice_knowledge_questions / practice_knowledge_options: intrebarile si variantele a-d;
- practice_program_settings: ora de inceput a trainingului, cate zile tine, optiunea de 6
  saptamani (oprita implicit) si versiunea fixata pe proiect (goala peste tot aici).

Hotararile lui Andrei din 6 dec 2026 ([chestionar-cand] 11:06, [chestionar-intrebari-asertiv]
11:08). Migrarea nu incarca niciun test si nu importa nimic din `codrut`.

Revision ID: 0079_practice_knowledge_tests
Revises: 0078_daily_reminders
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0079_practice_knowledge_tests"
down_revision = "0078_daily_reminders"
branch_labels = None
depends_on = None

TESTE = "practice_knowledge_tests"
INTREBARI = "practice_knowledge_questions"
VARIANTE = "practice_knowledge_options"
SETARI = "practice_program_settings"
FK_SETARI = "fk_practice_program_settings_knowledge_test"


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"),
            nullable=False,
        ),
    ]


def upgrade() -> None:
    op.create_table(
        TESTE,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("course_key", sa.String(length=100), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("approval_note", sa.Text(), nullable=False),
        sa.Column("source_sha256", sa.String(length=64), nullable=False),
        sa.Column("question_count", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name="pk_practice_knowledge_tests"),
        sa.UniqueConstraint(
            "course_key", "version", name="uq_practice_knowledge_tests_course_version"
        ),
        sa.UniqueConstraint("source_sha256", name="uq_practice_knowledge_tests_source_sha256"),
        sa.CheckConstraint("version >= 1", name=op.f("ck_practice_knowledge_tests_version")),
        sa.CheckConstraint(
            "question_count BETWEEN 10 AND 20",
            name=op.f("ck_practice_knowledge_tests_question_count"),
        ),
    )
    op.create_index("ix_practice_knowledge_tests_course_key", TESTE, ["course_key"])
    op.create_index(
        "ux_practice_knowledge_tests_one_active", TESTE, ["course_key"], unique=True,
        postgresql_where=sa.text("is_active"),
    )
    op.create_table(
        INTREBARI,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("test_id", sa.Uuid(), nullable=False),
        sa.Column("order_index", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(
            ["test_id"], [f"{TESTE}.id"], ondelete="CASCADE",
            name="fk_practice_knowledge_questions_test",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_practice_knowledge_questions"),
        sa.UniqueConstraint(
            "test_id", "order_index", name="uq_practice_knowledge_questions_test_order"
        ),
    )
    op.create_index("ix_practice_knowledge_questions_test_id", INTREBARI, ["test_id"])
    op.create_table(
        VARIANTE,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("question_id", sa.Uuid(), nullable=False),
        sa.Column("letter", sa.String(length=1), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("is_correct", sa.Boolean(), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(
            ["question_id"], [f"{INTREBARI}.id"], ondelete="CASCADE",
            name="fk_practice_knowledge_options_question",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_practice_knowledge_options"),
        sa.UniqueConstraint(
            "question_id", "letter", name="uq_practice_knowledge_options_question_letter"
        ),
        sa.CheckConstraint(
            "letter IN ('a', 'b', 'c', 'd')", name=op.f("ck_practice_knowledge_options_letter")
        ),
    )
    op.create_index("ix_practice_knowledge_options_question_id", VARIANTE, ["question_id"])
    op.add_column(SETARI, sa.Column("training_starts_at", sa.DateTime(timezone=True),
                                    nullable=True))
    op.add_column(SETARI, sa.Column("training_days", sa.SmallInteger(),
                                    server_default=sa.text("1"), nullable=False))
    op.add_column(SETARI, sa.Column("knowledge_test_six_weeks", sa.Boolean(),
                                    server_default=sa.text("false"), nullable=False))
    op.add_column(SETARI, sa.Column("knowledge_test_id", sa.Uuid(), nullable=True))
    op.create_check_constraint(
        op.f("ck_practice_program_settings_training_days"), SETARI,
        "training_days BETWEEN 1 AND 5",
    )
    op.create_foreign_key(
        FK_SETARI, SETARI, TESTE, ["knowledge_test_id"], ["id"], ondelete="RESTRICT"
    )
    op.create_index(
        "ix_practice_program_settings_knowledge_test_id", SETARI, ["knowledge_test_id"]
    )


def downgrade() -> None:
    # întâi legătura și coloanele din setări, apoi variantele, întrebările și testele
    op.drop_constraint(FK_SETARI, SETARI, type_="foreignkey")
    op.drop_index("ix_practice_program_settings_knowledge_test_id", table_name=SETARI)
    op.drop_constraint(
        op.f("ck_practice_program_settings_training_days"), SETARI, type_="check"
    )
    op.drop_column(SETARI, "knowledge_test_id")
    op.drop_column(SETARI, "knowledge_test_six_weeks")
    op.drop_column(SETARI, "training_days")
    op.drop_column(SETARI, "training_starts_at")
    op.drop_index("ix_practice_knowledge_options_question_id", table_name=VARIANTE)
    op.drop_table(VARIANTE)
    op.drop_index("ix_practice_knowledge_questions_test_id", table_name=INTREBARI)
    op.drop_table(INTREBARI)
    op.drop_index("ux_practice_knowledge_tests_one_active", table_name=TESTE)
    op.drop_index("ix_practice_knowledge_tests_course_key", table_name=TESTE)
    op.drop_table(TESTE)
