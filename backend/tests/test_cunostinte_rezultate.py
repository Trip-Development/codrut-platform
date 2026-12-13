"""Scorurile testului de cunoștințe, pentru trainer — plicul 282-B (C2-P3), §B4.

Ruta `GET …/test-cunostinte/rezultate` (paza trainerului pe proiect, CI-282-1), serviciul
`rezultate.rezultatele_proiectului` și coloana „a făcut testul de intrare” de la invitații,
luată acum din trimiterile testului. Numai oameni inventați; contul de test e cel din cod.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import select, text

from codrut.core.database import SessionLocal
from codrut.modules.companies.models import Company, ParticipantProfile, ProjectMembership
from codrut.modules.practice.conturi_test import CONTURI_DE_TEST
from codrut.modules.practice.models import PracticeKnowledgeSubmission, PracticeProgramSettings
from codrut.modules.practice.room_service import PracticeInvitationsService
from test_cunostinte_barem import (  # noqa: F401 — curățenia CI-282AM-1, autouse
    START,
    curata_proiectele_testului,
)
from test_paza_trainerului_rute import _context_complet
from test_practice_router import make_test_client, setup_practice_context

REZULTATE = "/api/practice/projects/{}/test-cunostinte/rezultate"
ADRESA_TEST = next(iter(CONTURI_DE_TEST))
TRIMIS = datetime(2027, 1, 12, 6, 30, tzinfo=UTC)
CHEI_INTERZISE = {"full_name", "email", "name", "text", "letters", "litere"}


async def _id_test(s, curs: str = "comunicare-asertiva", versiune: int = 2) -> uuid.UUID:
    return (await s.execute(text(
        "select id from practice_knowledge_tests where course_key = :c and version = :v"
    ), {"c": curs, "v": versiune})).scalar_one()


async def _cu_ora(s, project_id, *, sase: bool = False, ora: bool = True) -> uuid.UUID:
    st = (await s.execute(select(PracticeProgramSettings).where(
        PracticeProgramSettings.project_id == project_id
    ))).scalar_one()
    st.objective_catalog = "comunicare-asertiva"
    st.knowledge_test_id = await _id_test(s)
    st.training_starts_at = START if ora else None
    st.training_days = 1
    st.knowledge_test_six_weeks = sase
    return st.knowledge_test_id


async def _om(s, ctx, eticheta: str, email: str | None = None) -> ParticipantProfile:
    marca = uuid.uuid4().hex[:8]
    p = ParticipantProfile(company_id=ctx["company"].id, full_name=f"Om {eticheta} {marca}",
                           email=email or f"om-{eticheta.lower()}-{marca}@example.com")
    s.add(p)
    await s.flush()
    s.add(ProjectMembership(company_id=ctx["company"].id, project_id=ctx["project"].id,
                            participant_profile_id=p.id, active=True))
    return p


def _trimite(project_id, profil_id, test_id, moment: str, x: int) -> PracticeKnowledgeSubmission:
    return PracticeKnowledgeSubmission(
        project_id=project_id, participant_profile_id=profil_id, test_id=test_id,
        moment=moment, question_count=20, score=x, submitted_at=TRIMIS,
    )


async def _proiectul_cu_trei_oameni() -> dict:
    """A: „înainte” 12/20 și „după” 16/20; B: numai „după” 15/20; C: nimic; contul de test:
    „după” 20/20; un om din altă firmă, cu o trimitere pe proiect, dar fără loc în proiect."""
    async with SessionLocal() as s:
        ctx = await setup_practice_context(s)
        p = ctx["project"].id
        test_id = await _cu_ora(s, p)
        a = ctx["profile"]
        b = await _om(s, ctx, "B")
        c = await _om(s, ctx, "C")
        t = await _om(s, ctx, "T", email=ADRESA_TEST)
        alta = Company(name=f"Alta firma {uuid.uuid4().hex[:8]}")
        s.add(alta)
        await s.flush()
        strain = ParticipantProfile(company_id=alta.id, full_name="Om strain",
                                    email=f"strain-{uuid.uuid4().hex[:8]}@example.com")
        s.add(strain)
        await s.flush()
        s.add_all([
            _trimite(p, a.id, test_id, "inainte", 12),
            _trimite(p, a.id, test_id, "dupa", 16),
            _trimite(p, b.id, test_id, "dupa", 15),
            _trimite(p, t.id, test_id, "dupa", 20),
            _trimite(p, strain.id, test_id, "dupa", 3),
        ])
        await s.commit()
        ctx.update(a=a.id, b=b.id, c=c.id, t=t.id, strain=strain.id)
    return ctx


def _chei(x) -> set[str]:
    if isinstance(x, dict):
        return set(x) | set().union(*(_chei(v) for v in x.values()))
    if isinstance(x, list):
        return set().union(*(_chei(v) for v in x)) if x else set()
    return set()


# 1. Cine poate: participantul nu; trainerul nealocat sau al altui proiect nu (CI-282-1)
@pytest.mark.asyncio
async def test_1_paza() -> None:
    ctx = await _context_complet()
    p = ctx["project"].id
    for cine, asteptat in (("participant", 403), ("nealocat", 403), ("strain", 403),
                           ("proprietar", 200), ("alocat", 200)):
        async with make_test_client(ctx[cine]) as c:
            r = await c.get(REZULTATE.format(p))
        assert r.status_code == asteptat, (cine, r.text)
        if cine in ("nealocat", "strain"):
            assert (r.json().get("error") or {}).get("code") == "not_project_trainer"


# 2. Trei oameni, contul de test și un om din altă firmă — prin rută, cap-coadă
@pytest.mark.asyncio
async def test_2_oameni_si_grup() -> None:
    ctx = await _proiectul_cu_trei_oameni()
    async with make_test_client(ctx["trainer"]) as c:
        r = await c.get(REZULTATE.format(ctx["project"].id))
    assert r.status_code == 200, r.text
    d = r.json()
    oameni = {o["participant_profile_id"]: o for o in d["oameni"]}
    assert set(oameni) == {str(ctx[k]) for k in ("a", "b", "c", "t")}
    a, b, c, t = (oameni[str(ctx[k])] for k in ("a", "b", "c", "t"))
    assert (a["inainte"]["x"], a["inainte"]["n"], a["dupa"]["x"]) == (12, 20, 16)
    assert a["sase_saptamani"] is None and a["inainte"]["trimis_la"]
    assert b["inainte"] is None and b["dupa"]["x"] == 15
    assert c["inainte"] is None and c["dupa"] is None
    assert t["dupa"]["x"] == 20
    assert d["are_ora"] is True and d["test"]["versiune"] == 2 and d["test"]["titlu"]
    assert d["grup"] == [
        {"moment": "inainte", "trimis": 1, "din": 3, "media": 12.0, "n": 20},
        {"moment": "dupa", "trimis": 2, "din": 3, "media": 15.5, "n": 20},
    ]


# 3. Fără oră: grup gol; cu 6 săptămâni pornite: trei rânduri
@pytest.mark.asyncio
async def test_3_fara_ora_si_sase_saptamani() -> None:
    from codrut.modules.practice.teste_cunostinte.rezultate import rezultatele_proiectului

    async with SessionLocal() as s:
        ctx = await setup_practice_context(s)
        await _cu_ora(s, ctx["project"].id, ora=False)
        await s.commit()
        d = await rezultatele_proiectului(s, ctx["project"].id)
        assert d["are_ora"] is False and d["grup"] == []
        assert [o["inainte"] for o in d["oameni"]] == [None]
        ctx2 = await setup_practice_context(s)
        await _cu_ora(s, ctx2["project"].id, sase=True)
        await s.commit()
        d = await rezultatele_proiectului(s, ctx2["project"].id)
        assert d["are_ora"] is True
        assert [g["moment"] for g in d["grup"]] == ["inainte", "dupa", "sase_saptamani"]
        assert all(g["trimis"] == 0 and g["din"] == 1 and g["media"] is None for g in d["grup"])


# 4. Răspunsul nu are nume, adrese sau texte de întrebări
@pytest.mark.asyncio
async def test_4_nimic_pe_nume() -> None:
    ctx = await _proiectul_cu_trei_oameni()
    async with make_test_client(ctx["trainer"]) as c:
        d = (await c.get(REZULTATE.format(ctx["project"].id))).json()
    assert d["oameni"] and not (_chei(d) & CHEI_INTERZISE)


# 5. Invitațiile: „a făcut testul de intrare” vine din trimiterile „înainte”
@pytest.mark.asyncio
async def test_5_invitatiile() -> None:
    ctx = await _proiectul_cu_trei_oameni()
    async with SessionLocal() as s:
        randuri = await PracticeInvitationsService(s).statuses(ctx["project"].id)
    pe_om = {r["participant_profile_id"]: r["has_test_in"] for r in randuri}
    assert pe_om[ctx["a"]] is True
    assert pe_om[ctx["b"]] is False and pe_om[ctx["c"]] is False
