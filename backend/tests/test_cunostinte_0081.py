"""Migrarea `0081_knowledge_test_answers` — plicul 282-A (C2-P2).

Structura se verifică pe un `op` fals (după `test_cunostinte_migrare.py` al lui 279). Numărătoarea
pe baza reală se face separat, în poarta M1 a plicului.
"""

from __future__ import annotations

import ast
import importlib.util
from pathlib import Path
from types import ModuleType

NUME = "0081_knowledge_test_answers"
CALE = Path(__file__).resolve().parents[1] / "migrations" / "versions" / f"{NUME}.py"
TRIMITERI, RASPUNSURI = "practice_knowledge_submissions", "practice_knowledge_answers"


class FakeAlembicOp:
    def __init__(self) -> None:
        self.pasi: list[tuple] = []

    def create_table(self, table_name: str, *args, **kwargs) -> None:
        self.pasi.append(("create_table", table_name))
        for a in args:
            nume = getattr(a, "name", None)
            if nume and type(a).__name__.endswith("Constraint"):
                self.pasi.append(("constraint", table_name, nume))
            if type(a).__name__ == "ForeignKeyConstraint":
                self.pasi.append(("fk", table_name, a.name, a.ondelete))

    def create_index(self, index_name: str, table_name: str, columns, **kwargs) -> None:
        self.pasi.append(("create_index", index_name, table_name, tuple(columns)))

    def drop_index(self, index_name: str, **kwargs) -> None:
        self.pasi.append(("drop_index", index_name))

    def drop_table(self, table_name: str, **kwargs) -> None:
        self.pasi.append(("drop_table", table_name))

    def f(self, name: str) -> str:
        return name


def _migrarea(op: FakeAlembicOp | None = None) -> ModuleType:
    spec = importlib.util.spec_from_file_location(NUME, CALE)
    modul = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(modul)
    if op is not None:
        modul.op = op
    return modul


def test_1_revizia() -> None:
    m = _migrarea()
    assert m.revision == NUME and len(NUME) == 27 <= 32
    assert m.down_revision == "0080_teste_cunostinte_ca"


def test_2_upgrade_face_tabelele_cheile_indexurile_si_constrangerile() -> None:
    op = FakeAlembicOp()
    _migrarea(op).upgrade()
    assert [p[1] for p in op.pasi if p[0] == "create_table"] == [TRIMITERI, RASPUNSURI]
    fk = {p[2]: p[3] for p in op.pasi if p[0] == "fk"}
    assert fk == {
        "fk_pk_submissions_project": "CASCADE",
        "fk_pk_submissions_profile": "CASCADE",
        "fk_pk_submissions_test": "RESTRICT",
        "fk_pk_answers_submission": "CASCADE",
        "fk_pk_answers_question": "RESTRICT",
    }
    nume = {p[2] for p in op.pasi if p[0] == "constraint"}
    for n in ("uq_practice_knowledge_submissions_once",
              "ck_practice_knowledge_submissions_moment",
              "ck_practice_knowledge_submissions_score",
              "uq_practice_knowledge_answers_question",
              "ck_practice_knowledge_answers_letters",
              "pk_practice_knowledge_submissions", "pk_practice_knowledge_answers"):
        assert n in nume, n
    assert all(len(n) <= 63 for n in nume)
    assert {p[1] for p in op.pasi if p[0] == "create_index"} == {
        "ix_practice_knowledge_submissions_project_id",
        "ix_practice_knowledge_submissions_participant_profile_id",
        "ix_practice_knowledge_submissions_test_id",
        "ix_practice_knowledge_answers_submission_id",
        "ix_practice_knowledge_answers_question_id",
    }


def test_3_downgrade_scoate_intai_bifele() -> None:
    op = FakeAlembicOp()
    _migrarea(op).downgrade()
    assert [p[1] for p in op.pasi if p[0] == "drop_table"] == [RASPUNSURI, TRIMITERI]
    assert len([p for p in op.pasi if p[0] == "drop_index"]) == 5


def test_4_migrarea_nu_importa_din_codrut() -> None:
    arbore = ast.parse(CALE.read_text(encoding="utf-8"))
    for n in ast.walk(arbore):
        if isinstance(n, ast.Import):
            assert all(not a.name.startswith("codrut") for a in n.names)
        if isinstance(n, ast.ImportFrom):
            assert not (n.module or "").startswith("codrut")
