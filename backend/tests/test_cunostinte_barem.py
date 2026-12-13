"""Paza baremului și a scorului, la nivel de rută — plicul 282-A (C2-P2).

Clientul de test, fixtura de rută existentă și ceasul înghețat prin `raspunsuri._acum`. Testul
folosit e setul nou de comunicare asertivă (v2, 20 de întrebări), încărcat de migrarea 0080.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import select, text

from codrut.core.database import SessionLocal
from test_cunostinte_raspunsuri import Z, principal_pentru
from test_practice_router import make_test_client, setup_practice_context

START = datetime(2027, 1, 12, 7, 0, tzinfo=UTC)
CHEI_INTERZISE = {"is_correct", "corecte", "corect", "explicatie", "explanation", "correct"}
BACKEND = Path(__file__).resolve().parents[1]


async def context_cu_test(*, sase: bool = False, al_doilea: bool = True) -> dict:
    """Proiectul fixturii, cu cursul de comunicare asertivă, ora și (dacă se cere) încă un om."""
    from codrut.modules.companies.models import ParticipantProfile, ProjectMembership
    from codrut.modules.practice.models import PracticeProgramSettings

    async with SessionLocal() as s:
        ctx = await setup_practice_context(s)
        st = (await s.execute(select(PracticeProgramSettings).where(
            PracticeProgramSettings.project_id == ctx["project"].id
        ))).scalar_one()
        st.objective_catalog = "comunicare-asertiva"
        st.training_starts_at = START
        st.training_days = 1
        st.knowledge_test_six_weeks = sase
        if al_doilea:
            marca = uuid.uuid4().hex[:8]
            p = ParticipantProfile(company_id=ctx["company"].id, full_name=f"Om B {marca}",
                                   email=f"om-b-{marca}@example.com")
            s.add(p)
            await s.flush()
            s.add(ProjectMembership(company_id=ctx["company"].id, project_id=ctx["project"].id,
                                    participant_profile_id=p.id, active=True))
            ctx["om_b"] = principal_pentru(p.email)
        await s.commit()
    return ctx


_PROIECTE_CU_URME = (
    "select project_id from practice_knowledge_submissions union "
    "select project_id from practice_program_settings where knowledge_test_id is not null"
)


async def _proiecte_cu_urme() -> set:
    async with SessionLocal() as s:
        return set((await s.execute(text(_PROIECTE_CU_URME))).scalars().all())


@pytest.fixture(autouse=True)
async def curata_proiectele_testului():
    """CI-282AM-1: testele de rută salvează în bază; la final (în `finally`), pentru proiectele
    create de test, se șterg trimiterile și se scoate testul ales din setări. Altfel bifele
    rămase opresc coborârea lui 0080 (`fk_pk_answers_question`), după ordinea rulării."""
    inainte = await _proiecte_cu_urme()
    try:
        yield
    finally:
        noi = await _proiecte_cu_urme() - inainte
        async with SessionLocal() as s:
            for p in noi:
                await s.execute(text(
                    "delete from practice_knowledge_submissions where project_id = :p"
                ), {"p": p})
                await s.execute(text(
                    "update practice_program_settings set knowledge_test_id = null "
                    "where project_id = :p"
                ), {"p": p})
            await s.commit()


def ingheata(monkeypatch, cand: str) -> None:
    from codrut.modules.practice.teste_cunostinte import raspunsuri, setari

    monkeypatch.setattr(raspunsuri, "_acum", lambda: Z(cand))
    monkeypatch.setattr(setari, "_acum", lambda: Z(cand))


def raspunsuri_bune(n: int = 20, litere: list[str] | None = None) -> list[dict]:
    return [{"nr": i, "litere": list(litere or ["a"])} for i in range(1, n + 1)]


def chei(x) -> set[str]:
    if isinstance(x, dict):
        return set(x) | set().union(*(chei(v) for v in x.values()))
    if isinstance(x, list):
        return set().union(*(chei(v) for v in x)) if x else set()
    return set()


def valori(x) -> list[str]:
    if isinstance(x, dict):
        return [v for y in x.values() for v in valori(y)]
    if isinstance(x, list):
        return [v for y in x for v in valori(y)]
    return [x] if isinstance(x, str) else []


async def explicatiile(curs: str = "comunicare-asertiva", versiune: int = 2) -> set[str]:
    async with SessionLocal() as s:
        return set((await s.execute(text(
            "select q.explanation from practice_knowledge_questions q "
            "join practice_knowledge_tests t on t.id = q.test_id "
            "where t.course_key = :c and t.version = :v and q.explanation is not null"
        ), {"c": curs, "v": versiune})).scalars().all())


def _rute_api(cale: str) -> str:
    return f"/api/practice/projects/{cale}"


# 0. Pază verde și pe bază: nicio schemă a omului nu are barem (azi nu există niciuna)
def test_0_nicio_schema_a_omului_nu_are_barem() -> None:
    from codrut.main import create_app

    scheme = create_app().openapi()["components"]["schemas"]
    ale_omului = [n for n in scheme if n.startswith("PracticeKnowledge")
                  and "Review" not in n and "Settings" not in n and "Window" not in n
                  and "Course" not in n and n != "PracticeKnowledgeTestItem"]
    for n in ale_omului:
        assert not CHEI_INTERZISE & set(scheme[n].get("properties", {})), n


# 1 + 2 + 3: nicio cheie de barem; scorurile apar numai când trebuie
@pytest.mark.asyncio
async def test_1_2_3_nimic_din_barem_si_scorurile_la_vreme(monkeypatch) -> None:
    ctx = await context_cu_test()
    p = ctx["project"].id
    expl = await explicatiile()
    om_a, om_b = ctx["participant"], ctx["om_b"]
    raspunsuri_vazute = []
    async with make_test_client(om_a) as c, make_test_client(om_b) as cb:
        ingheata(monkeypatch, "2027-01-12T06:00:00Z")
        r = await c.get(_rute_api(f"{p}/test-cunostinte"))
        assert r.status_code == 200, r.text
        raspunsuri_vazute.append(r.json())
        r = await c.get(_rute_api(f"{p}/test-cunostinte/intrebari"))
        assert r.status_code == 200, r.text
        raspunsuri_vazute.append(r.json())
        r = await c.post(_rute_api(f"{p}/test-cunostinte"),
                         json={"moment": "inainte", "raspunsuri": raspunsuri_bune()})
        assert r.status_code == 200, r.text
        raspunsuri_vazute.append(r.json())
        assert r.json()["scoruri"] == []  # 2. după „înainte”: niciun scor
        r = await cb.post(_rute_api(f"{p}/test-cunostinte"),
                          json={"moment": "inainte", "raspunsuri": raspunsuri_bune()})
        assert r.status_code == 200, r.text
        r = await c.get(_rute_api(f"{p}/test-cunostinte/corectura"))
        assert r.status_code == 400
        assert r.json()["error"]["code"] == "knowledge_test_answers_not_yet"
        raspunsuri_vazute.append(r.json())
        # 3. „după”, același om: scorul „dupa” și „inainte”
        ingheata(monkeypatch, "2027-01-12T15:00:00Z")
        r = await c.post(_rute_api(f"{p}/test-cunostinte"),
                         json={"moment": "dupa", "raspunsuri": raspunsuri_bune()})
        assert r.status_code == 200, r.text
        raspunsuri_vazute.append(r.json())
        scoruri = {x["moment"]: (x["x"], x["n"]) for x in r.json()["scoruri"]}
        assert set(scoruri) == {"inainte", "dupa"} and scoruri["dupa"][1] == 20
        # CI-282-6: omul B n-a dat „după” → nu primește un scor singur, nici după închidere
        for cand in ("2027-01-12T15:00:00Z", "2027-01-19T22:00:00Z", "2027-02-01T10:00:00Z"):
            ingheata(monkeypatch, cand)
            r = await cb.get(_rute_api(f"{p}/test-cunostinte"))
            assert r.status_code == 200 and r.json()["scoruri"] == [], cand
            raspunsuri_vazute.append(r.json())
    for corp in raspunsuri_vazute:
        assert not CHEI_INTERZISE & chei(corp), corp
        assert not expl & set(valori(corp))


# 4. Corectura: numai după ultima fereastră pornită
@pytest.mark.asyncio
async def test_4_corectura_dupa_ultima_fereastra(monkeypatch) -> None:
    ctx = await context_cu_test(sase=True, al_doilea=False)
    p = ctx["project"].id
    async with make_test_client(ctx["participant"]) as c:
        ingheata(monkeypatch, "2027-01-12T06:00:00Z")
        r = await c.post(_rute_api(f"{p}/test-cunostinte"),
                         json={"moment": "inainte", "raspunsuri": raspunsuri_bune()})
        assert r.status_code == 200, r.text
        for cand in ("2027-01-19T22:00:00Z", "2027-03-01T10:00:00Z"):  # „dupa” închis, 6 săpt. nu
            ingheata(monkeypatch, cand)
            r = await c.get(_rute_api(f"{p}/test-cunostinte/corectura"))
            assert r.json()["error"]["code"] == "knowledge_test_answers_not_yet", cand
        ingheata(monkeypatch, "2027-03-02T22:00:00Z")
        r = await c.get(_rute_api(f"{p}/test-cunostinte/corectura"))
        assert r.status_code == 200, r.text
        intrebari = r.json()["intrebari"]
        assert len(intrebari) == 20
        assert all(q["bifate"] == "a" for q in intrebari)  # cele de la „înainte”
        assert all(any(v["corecta"] for v in q["variante"]) for q in intrebari)
    async with SessionLocal() as s:
        expl = dict((await s.execute(text(
            "select q.order_index, q.explanation from practice_knowledge_questions q "
            "join practice_knowledge_tests t on t.id = q.test_id "
            "where t.course_key = 'comunicare-asertiva' and t.version = 2"
        ))).all())
    assert {q["nr"]: q["explicatie"] for q in intrebari} == expl


# 5. Un om nu vede trimiterea, scorul sau bifele altuia
@pytest.mark.asyncio
async def test_5_un_om_nu_vede_ce_e_al_altuia(monkeypatch) -> None:
    ctx = await context_cu_test()
    p = ctx["project"].id
    async with make_test_client(ctx["participant"]) as c, make_test_client(ctx["om_b"]) as cb:
        ingheata(monkeypatch, "2027-01-12T06:00:00Z")
        await c.post(_rute_api(f"{p}/test-cunostinte"),
                     json={"moment": "inainte", "raspunsuri": raspunsuri_bune()})
        ingheata(monkeypatch, "2027-01-12T15:00:00Z")
        await c.post(_rute_api(f"{p}/test-cunostinte"),
                     json={"moment": "dupa", "raspunsuri": raspunsuri_bune(litere=["b"])})
        a = (await c.get(_rute_api(f"{p}/test-cunostinte"))).json()
        b = (await cb.get(_rute_api(f"{p}/test-cunostinte"))).json()
        assert [x["moment"] for x in a["trimis"]] == ["inainte", "dupa"]
        assert b["trimis"] == [] and b["scoruri"] == []
        assert {k: v for k, v in a.items() if k not in ("trimis", "scoruri")} == \
            {k: v for k, v in b.items() if k not in ("trimis", "scoruri")}
        # B poate da încă testul de la final; întrebările lui sunt aceleași, fără bifele lui A
        r = await cb.get(_rute_api(f"{p}/test-cunostinte/intrebari"))
        assert r.status_code == 200 and "bifate" not in chei(r.json())
        ingheata(monkeypatch, "2027-01-19T22:00:00Z")
        rb = (await cb.get(_rute_api(f"{p}/test-cunostinte/corectura"))).json()
        assert all(q["bifate"] is None for q in rb["intrebari"])


# 6. Nimic spre model
def test_6_nimic_spre_model() -> None:
    practica = BACKEND / "src" / "codrut" / "modules" / "practice"
    fisiere = [*sorted((practica / "prompts").rglob("*.py"))] + [
        practica / f for f in ("service.py", "evaluator.py", "generation_provider.py",
                               "replica_zilei.py", "scoring.py")
    ]
    assert len(fisiere) > 5
    for f in fisiere:
        sursa = f.read_text(encoding="utf-8")
        for s in ("practice_knowledge", "teste_cunostinte", "KnowledgeSubmission"):
            assert s not in sursa, (f.name, s)


# 7. Coloanele celor două tabele noi = exact lista din §A3
def test_7_coloanele_tabelelor_noi() -> None:
    from codrut.modules.practice.models import PracticeKnowledgeAnswer, PracticeKnowledgeSubmission

    def coloane(m):
        return sorted(c.name for c in m.__table__.columns)

    assert coloane(PracticeKnowledgeSubmission) == sorted([
        "id", "project_id", "participant_profile_id", "test_id", "moment", "question_count",
        "score", "submitted_at", "created_at", "updated_at",
    ])
    assert coloane(PracticeKnowledgeAnswer) == sorted([
        "id", "submission_id", "question_id", "letters", "is_correct", "created_at", "updated_at",
    ])
