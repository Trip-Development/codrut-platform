"""Pazele plicului 279 (C2-P1): testul de cunoștințe nu atinge datele oamenilor, modelul sau rutele.

Pct. 3 (rutele) e verde și pe bază, dinadins: plicul nu adaugă nicio rută (CI-279-6).
"""

from __future__ import annotations

import ast
import json
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
DOSAR = BACKEND / "src" / "codrut" / "modules" / "practice" / "teste_cunostinte"
INTERZISE_IMPORT = ("codrut.modules.forms", "codrut.modules.scoring", "codrut.modules.assignments",
                    "generation_provider", "motoare", "replica_zilei", "prompts", "evaluator")
INTERZISE_TEXT = ("full_name", "cody_alias", "email", "CompetencyScore", "competency_scores",
                  "TEST_IN", "TEST_OUT")


def test_1_modulul_nu_atinge_oameni_model_sau_jurnal() -> None:
    fisiere = sorted(p.name for p in DOSAR.glob("*.py"))
    assert fisiere == ["__init__.py", "momente.py", "proiect.py", "raspunsuri.py", "rezultate.py", "setari.py"]  # noqa: E501 — altfel căutarea e în gol
    for f in DOSAR.glob("*.py"):
        sursa = f.read_text(encoding="utf-8")
        arbore = ast.parse(sursa)
        for n in ast.walk(arbore):
            if isinstance(n, ast.Import):
                nume = [a.name for a in n.names]
            elif isinstance(n, ast.ImportFrom):
                nume = [n.module or ""] + [f"{n.module}.{a.name}" for a in n.names]
            else:
                continue
            for x in nume:
                assert x != "logging", f.name
                assert not any(i in x for i in INTERZISE_IMPORT), (f.name, x)
        assert "getLogger" not in sursa, f.name
        for s in INTERZISE_TEXT:
            assert s not in sursa, (f.name, s)


def test_2_coloanele_tabelelor_noi_sunt_lista_alba() -> None:
    from codrut.modules.practice.models import (
        PracticeKnowledgeOption,
        PracticeKnowledgeQuestion,
        PracticeKnowledgeTest,
    )

    def coloane(m):
        return sorted(c.name for c in m.__table__.columns)

    assert coloane(PracticeKnowledgeTest) == sorted([
        "id", "course_key", "version", "title", "approval_note", "source_sha256",
        "question_count", "is_active", "created_at", "updated_at",
    ])
    assert coloane(PracticeKnowledgeQuestion) == sorted([
        "id", "test_id", "order_index", "text", "explanation", "created_at", "updated_at",
    ])
    assert coloane(PracticeKnowledgeOption) == sorted([
        "id", "question_id", "letter", "text", "is_correct", "created_at", "updated_at",
    ])


def test_3_nicio_ruta_noua() -> None:
    from codrut.main import create_app

    instantaneu = json.loads(
        (BACKEND.parent / "docs" / "api" / "openapi.json").read_text(encoding="utf-8")
    )
    assert sorted(create_app().openapi()["paths"]) == sorted(instantaneu["paths"])
