"""Migrarea `0079_practice_knowledge_tests` — plicul 279 (C2-P1).

Structura se verifică pe un `op` fals (după `test_obiective_migrare.py`), care ține minte ce s-a
cerut și în ce ordine. Numărătoarea pe baza reală se face separat, în poarta M1 a plicului.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

NUME = "0079_practice_knowledge_tests"
CALE = Path(__file__).resolve().parents[1] / "migrations" / "versions" / f"{NUME}.py"
TESTE, INTREBARI, VARIANTE = (
    "practice_knowledge_tests", "practice_knowledge_questions", "practice_knowledge_options",
)
SETARI = "practice_program_settings"
COLOANE_NOI = ["training_starts_at", "training_days", "knowledge_test_six_weeks",
               "knowledge_test_id"]


class FakeAlembicOp:
    def __init__(self) -> None:
        self.pasi: list[tuple] = []

    def create_table(self, table_name: str, *args, **kwargs) -> None:
        self.pasi.append(("create_table", table_name))
        for a in args:
            nume = getattr(a, "name", None)
            if nume and type(a).__name__.endswith("Constraint"):
                self.pasi.append(("constraint", table_name, nume))

    def create_index(self, index_name: str, table_name: str, columns, **kwargs) -> None:
        self.pasi.append(("create_index", index_name, table_name, tuple(columns),
                          bool(kwargs.get("unique")), kwargs.get("postgresql_where") is not None))

    def drop_index(self, index_name: str, **kwargs) -> None:
        self.pasi.append(("drop_index", index_name))

    def drop_table(self, table_name: str, **kwargs) -> None:
        self.pasi.append(("drop_table", table_name))

    def add_column(self, table_name: str, column, **kwargs) -> None:
        self.pasi.append(("add_column", table_name, column.name))

    def drop_column(self, table_name: str, column_name: str, **kwargs) -> None:
        self.pasi.append(("drop_column", table_name, column_name))

    def create_foreign_key(self, name, source, referent, local_cols, remote_cols, **kwargs):
        self.pasi.append(("create_foreign_key", name, source, referent, tuple(local_cols),
                          kwargs.get("ondelete")))

    def create_check_constraint(self, name, table_name, condition, **kwargs) -> None:
        self.pasi.append(("create_check_constraint", name, table_name))

    def drop_constraint(self, name, table_name, type_=None, **kwargs) -> None:
        self.pasi.append(("drop_constraint", name, table_name, type_))

    def f(self, name: str) -> str:
        return name


def _migrarea() -> ModuleType:
    spec = importlib.util.spec_from_file_location(f"migrare_{NUME}", CALE)
    assert spec is not None and spec.loader is not None, "migrarea 0079 lipsește"
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _ruleaza(monkeypatch, functie: str) -> list[tuple]:
    m = _migrarea()
    fals = FakeAlembicOp()
    monkeypatch.setattr(m, "op", fals)
    getattr(m, functie)()
    return fals.pasi


def test_revizia() -> None:
    m = _migrarea()
    assert m.revision == NUME
    assert m.down_revision == "0078_daily_reminders"


def test_upgrade_face_tabelele_indexurile_coloanele_si_constrangerile(monkeypatch) -> None:
    pasi = _ruleaza(monkeypatch, "upgrade")
    tabele = [p[1] for p in pasi if p[0] == "create_table"]
    assert tabele == [TESTE, INTREBARI, VARIANTE]
    constr = {p[2] for p in pasi if p[0] == "constraint"}
    assert {
        "uq_practice_knowledge_tests_course_version",
        "uq_practice_knowledge_tests_source_sha256",
        "ck_practice_knowledge_tests_version",
        "ck_practice_knowledge_tests_question_count",
        "ck_practice_knowledge_options_letter",
    } <= constr
    indexuri = {p[1]: p for p in pasi if p[0] == "create_index"}
    assert indexuri["ux_practice_knowledge_tests_one_active"][3:] == (("course_key",), True, True)
    for nume in ("ix_practice_knowledge_tests_course_key",
                 "ix_practice_knowledge_questions_test_id",
                 "ix_practice_knowledge_options_question_id",
                 "ix_practice_program_settings_knowledge_test_id"):
        assert nume in indexuri, nume
    assert [p[2] for p in pasi if p[0] == "add_column" and p[1] == SETARI] == COLOANE_NOI
    assert ("create_check_constraint", "ck_practice_program_settings_training_days",
            SETARI) in pasi
    assert ("create_foreign_key", "fk_practice_program_settings_knowledge_test", SETARI,
            TESTE, ("knowledge_test_id",), "RESTRICT") in pasi


def test_downgrade_scoate_totul_in_ordine(monkeypatch) -> None:
    pasi = _ruleaza(monkeypatch, "downgrade")
    i_fk = pasi.index(("drop_constraint", "fk_practice_program_settings_knowledge_test", SETARI,
                       "foreignkey"))
    coloane = [i for i, p in enumerate(pasi) if p[0] == "drop_column" and p[1] == SETARI]
    assert sorted(pasi[i][2] for i in coloane) == sorted(COLOANE_NOI)
    tabele = [(i, p[1]) for i, p in enumerate(pasi) if p[0] == "drop_table"]
    assert [t for _, t in tabele] == [VARIANTE, INTREBARI, TESTE]
    assert i_fk < min(coloane) and max(coloane) < tabele[0][0]


def test_migrarea_nu_importa_din_codrut() -> None:
    text = CALE.read_text(encoding="utf-8")
    assert "from codrut" not in text and "import codrut" not in text
