"""practice_knowledge_submissions / _answers: bifele omului la testul de cunostinte

Plicul 282-A (C2-P2). Doua tabele goale:
- practice_knowledge_submissions: o trimitere = un om, un proiect, un moment ("inainte", "dupa",
  "sase_saptamani"); scorul calculat la trimitere, dupa [test-punctare] (6 dec 11:43);
- practice_knowledge_answers: literele bifate la fiecare intrebare (pastrate, ca scorul sa se poata
  recalcula daca regula de punctare se schimba; fisa C2 §6).

Numai id-ul profilului, niciun nume, nicio adresa, niciun text liber. Migrarea nu importa nimic din
`codrut` si nu citeste fisiere (paza 235).

Revision ID: 0081_knowledge_test_answers
Revises: 0080_teste_cunostinte_ca
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0081_knowledge_test_answers"
down_revision = "0080_teste_cunostinte_ca"
branch_labels = None
depends_on = None

TRIMITERI = "practice_knowledge_submissions"
RASPUNSURI = "practice_knowledge_answers"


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
        TRIMITERI,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("participant_profile_id", sa.Uuid(), nullable=False),
        sa.Column("test_id", sa.Uuid(), nullable=False),
        sa.Column("moment", sa.String(length=20), nullable=False),
        sa.Column("question_count", sa.SmallInteger(), nullable=False),
        sa.Column("score", sa.SmallInteger(), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(
            ["project_id"], ["company_projects.id"], ondelete="CASCADE",
            name="fk_pk_submissions_project",
        ),
        sa.ForeignKeyConstraint(
            ["participant_profile_id"], ["participant_profiles.id"], ondelete="CASCADE",
            name="fk_pk_submissions_profile",
        ),
        sa.ForeignKeyConstraint(
            ["test_id"], ["practice_knowledge_tests.id"], ondelete="RESTRICT",
            name="fk_pk_submissions_test",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_practice_knowledge_submissions"),
        sa.UniqueConstraint(
            "project_id", "participant_profile_id", "moment",
            name="uq_practice_knowledge_submissions_once",
        ),
        sa.CheckConstraint(
            "moment IN ('inainte', 'dupa', 'sase_saptamani')",
            name=op.f("ck_practice_knowledge_submissions_moment"),
        ),
        sa.CheckConstraint(
            "score >= 0 AND score <= question_count",
            name=op.f("ck_practice_knowledge_submissions_score"),
        ),
    )
    op.create_index("ix_practice_knowledge_submissions_project_id", TRIMITERI, ["project_id"])
    op.create_index(
        "ix_practice_knowledge_submissions_participant_profile_id", TRIMITERI,
        ["participant_profile_id"],
    )
    op.create_index("ix_practice_knowledge_submissions_test_id", TRIMITERI, ["test_id"])
    op.create_table(
        RASPUNSURI,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("submission_id", sa.Uuid(), nullable=False),
        sa.Column("question_id", sa.Uuid(), nullable=False),
        sa.Column("letters", sa.String(length=2), nullable=False),
        sa.Column("is_correct", sa.Boolean(), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(
            ["submission_id"], [f"{TRIMITERI}.id"], ondelete="CASCADE",
            name="fk_pk_answers_submission",
        ),
        sa.ForeignKeyConstraint(
            ["question_id"], ["practice_knowledge_questions.id"], ondelete="RESTRICT",
            name="fk_pk_answers_question",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_practice_knowledge_answers"),
        sa.UniqueConstraint(
            "submission_id", "question_id", name="uq_practice_knowledge_answers_question"
        ),
        sa.CheckConstraint(
            "letters IN ('a', 'b', 'c', 'd', 'ab', 'ac', 'ad', 'bc', 'bd', 'cd')",
            name=op.f("ck_practice_knowledge_answers_letters"),
        ),
    )
    op.create_index(
        "ix_practice_knowledge_answers_submission_id", RASPUNSURI, ["submission_id"]
    )
    op.create_index("ix_practice_knowledge_answers_question_id", RASPUNSURI, ["question_id"])


def downgrade() -> None:
    # întâi bifele, apoi trimiterile
    op.drop_index("ix_practice_knowledge_answers_question_id", table_name=RASPUNSURI)
    op.drop_index("ix_practice_knowledge_answers_submission_id", table_name=RASPUNSURI)
    op.drop_table(RASPUNSURI)
    op.drop_index("ix_practice_knowledge_submissions_test_id", table_name=TRIMITERI)
    op.drop_index(
        "ix_practice_knowledge_submissions_participant_profile_id", table_name=TRIMITERI
    )
    op.drop_index("ix_practice_knowledge_submissions_project_id", table_name=TRIMITERI)
    op.drop_table(TRIMITERI)
