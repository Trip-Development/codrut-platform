"""Setările testului de cunoștințe, pentru trainer — plicul 282-A (C2-P2): serviciul `setari`
și rutele lui, cu paza trainerului pe proiect (`require_project_trainer`, CI-282-1).
"""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select, text

from codrut.core.database import SessionLocal
from test_cunostinte_barem import (  # noqa: F401 — curățenia CI-282AM-1, autouse
    context_cu_test,
    curata_proiectele_testului,
    ingheata,
    raspunsuri_bune,
)
from test_paza_trainerului_rute import _context_complet
from test_practice_router import make_test_client, setup_practice_context

SETARI = "/api/practice/projects/{}/test-cunostinte/setari"


async def proiect_nou() -> dict:
    async with SessionLocal() as s:
        return await setup_practice_context(s)


async def id_test(curs: str, versiune: int) -> str:
    async with SessionLocal() as s:
        return str((await s.execute(text(
            "select id from practice_knowledge_tests where course_key = :c and version = :v"
        ), {"c": curs, "v": versiune})).scalar_one())


async def setarile_din_baza(project_id) -> dict:
    async with SessionLocal() as s:
        return dict((await s.execute(text(
            "select objective_catalog, knowledge_test_id, training_starts_at, training_days, "
            "knowledge_test_six_weeks from practice_program_settings where project_id = :p"
        ), {"p": project_id})).mappings().one())


async def put(ctx, corp: dict, cine: str = "trainer"):
    async with make_test_client(ctx[cine]) as c:
        return await c.put(SETARI.format(ctx["project"].id), json=corp)


def eroare(r) -> str | None:
    return (r.json().get("error") or {}).get("code")


# 1. Cine poate: participantul nu; trainerul nealocat sau al altui proiect nu (CI-282-1)
@pytest.mark.asyncio
async def test_1_paza() -> None:
    ctx = await _context_complet()
    p = ctx["project"].id
    for cine, asteptat in (("participant", 403), ("nealocat", 403), ("strain", 403),
                           ("proprietar", 200), ("alocat", 200)):
        async with make_test_client(ctx[cine]) as c:
            r = await c.get(SETARI.format(p))
            assert r.status_code == asteptat, (cine, r.text)
            r = await c.put(SETARI.format(p), json={"zile": 1})
            assert r.status_code == asteptat, (cine, r.text)
            if cine in ("nealocat", "strain"):
                assert eroare(r) == "not_project_trainer"


# 2. Proiect fără exersare pornită
@pytest.mark.asyncio
async def test_2_fara_setari() -> None:
    ctx = await proiect_nou()
    async with SessionLocal() as s:
        await s.execute(text("delete from practice_program_settings where project_id = :p"),
                        {"p": ctx["project"].id})
        await s.commit()
    async with make_test_client(ctx["trainer"]) as c:
        r = await c.get(SETARI.format(ctx["project"].id))
    assert r.status_code == 400 and eroare(r) == "practice_not_configured"


# 3. Cursul, o singură dată
@pytest.mark.asyncio
async def test_3_cursul_o_singura_data() -> None:
    ctx = await proiect_nou()
    r = await put(ctx, {"curs": "comunicare-asertiva"})
    assert r.status_code == 200, r.text
    assert r.json()["curs"] == "comunicare-asertiva" and r.json()["curs_nume"]
    r = await put(ctx, {"curs": "feedback"})
    assert eroare(r) == "knowledge_course_locked"
    assert (await setarile_din_baza(ctx["project"].id))["objective_catalog"] == \
        "comunicare-asertiva"
    r = await put(ctx, {"curs": "comunicare-asertiva"})  # același curs, din nou: trece
    assert r.status_code == 200
    ctx2 = await proiect_nou()
    r = await put(ctx2, {"curs": f"nu-exista-{uuid.uuid4().hex[:6]}"})
    assert eroare(r) == "knowledge_course_not_found"


# 4. Testul
@pytest.mark.asyncio
async def test_4_testul() -> None:
    ctx = await proiect_nou()
    v1 = await id_test("comunicare-asertiva", 1)
    r = await put(ctx, {"curs": "comunicare-asertiva", "test_id": v1})
    assert r.status_code == 200 and r.json()["test_id"] == v1 and r.json()["test_folosit"] == v1
    r = await put(ctx, {"test_id": await id_test("feedback", 2)})
    assert eroare(r) == "knowledge_test_course_mismatch"
    ctx2 = await proiect_nou()
    r = await put(ctx2, {"test_id": v1})
    assert eroare(r) == "knowledge_test_without_course"


# 5. Ora, în ora României
@pytest.mark.asyncio
@pytest.mark.parametrize(("data", "ora", "utc"), [
    ("2027-01-12", "09:00", "2027-01-12T07:00:00+00:00"),
    ("2027-03-28", "09:00", "2027-03-28T06:00:00+00:00"),
    ("2027-10-31", "09:00", "2027-10-31T07:00:00+00:00"),
])
async def test_5_ora_in_ora_romaniei(data: str, ora: str, utc: str) -> None:
    ctx = await proiect_nou()
    r = await put(ctx, {"curs": "comunicare-asertiva", "data": data, "ora": ora})
    assert r.status_code == 200, r.text
    assert (await setarile_din_baza(ctx["project"].id))["training_starts_at"].isoformat() == utc
    assert (r.json()["data"], r.json()["ora"]) == (data, ora)


@pytest.mark.asyncio
async def test_5b_ora_gresita() -> None:
    ctx = await proiect_nou()
    for corp in ({"data": "2027-01-12", "ora": "25:00"}, {"data": "2027-02-30", "ora": "09:00"},
                 {"zile": 0}, {"zile": 6}):
        r = await put(ctx, corp)
        assert r.status_code == 422, corp
    for corp in ({"data": "2027-01-12"}, {"ora": "09:00"}):
        r = await put(ctx, corp)
        assert eroare(r) == "knowledge_start_incomplete", corp


# 6. Blocarea după primul test trimis
@pytest.mark.asyncio
async def test_6_blocarea_dupa_primul_test(monkeypatch) -> None:
    ctx = await context_cu_test(al_doilea=False)
    p = ctx["project"].id
    ingheata(monkeypatch, "2027-01-12T06:00:00Z")
    async with make_test_client(ctx["participant"]) as c:
        r = await c.post(f"/api/practice/projects/{p}/test-cunostinte",
                         json={"moment": "inainte", "raspunsuri": raspunsuri_bune()})
        assert r.status_code == 200, r.text
    inainte = await setarile_din_baza(p)
    acelasi = {"curs": "comunicare-asertiva", "test_id": str(inainte["knowledge_test_id"]),
               "data": "2027-01-12", "ora": "09:00", "zile": 1}
    for schimbare in ({"test_id": await id_test("comunicare-asertiva", 1)},
                      {"data": "2027-01-13"}, {"ora": "10:00"}, {"zile": 2}):
        r = await put(ctx, acelasi | schimbare)
        assert eroare(r) == "knowledge_test_locked", schimbare
    assert await setarile_din_baza(p) == inainte
    r = await put(ctx, acelasi)  # aceleași valori, din nou: trec
    assert r.status_code == 200, r.text
    assert r.json()["are_raspunsuri"] is True


# 7. 6 săptămâni: numai până se deschide „după”
@pytest.mark.asyncio
async def test_7_sase_saptamani(monkeypatch) -> None:
    ctx = await context_cu_test(al_doilea=False)
    corp = {"data": "2027-01-12", "ora": "09:00", "zile": 1}
    ingheata(monkeypatch, "2027-01-12T13:59:00Z")
    r = await put(ctx, corp | {"sase_saptamani": True})
    assert r.status_code == 200 and r.json()["sase_saptamani"] is True
    r = await put(ctx, corp | {"sase_saptamani": False})
    assert r.status_code == 200 and r.json()["sase_saptamani"] is False
    ingheata(monkeypatch, "2027-01-12T14:00:00Z")
    r = await put(ctx, corp | {"sase_saptamani": True})
    assert eroare(r) == "knowledge_six_weeks_locked"
    async with make_test_client(ctx["trainer"]) as c:
        r = await c.get(SETARI.format(ctx["project"].id))
    assert r.json()["sase_blocat"] is True


# 8. Ce întoarce citirea
@pytest.mark.asyncio
async def test_8_citirea(monkeypatch) -> None:
    ctx = await proiect_nou()
    ingheata(monkeypatch, "2027-01-01T10:00:00Z")
    r = await put(ctx, {"curs": "comunicare-asertiva", "data": "2027-01-12", "ora": "09:00",
                        "zile": 1, "sase_saptamani": True})
    d = r.json()
    assert d["curs"] == "comunicare-asertiva" and isinstance(d["curs_nume"], str)
    assert {c["cheie"] for c in d["cursuri"]} >= {"comunicare-asertiva", "feedback"}
    assert [(t["versiune"], t["activ"]) for t in d["teste"]] == [(1, False), (2, True)]
    assert d["test_id"] is None
    assert d["test_folosit"] == await id_test("comunicare-asertiva", 2)
    assert (d["data"], d["ora"], d["zile"], d["sase_saptamani"]) == ("2027-01-12", "09:00", 1, True)
    assert d["are_raspunsuri"] is False and d["sase_blocat"] is False
    f = {x["moment"]: x for x in d["ferestre"]}
    assert f["inainte"]["pana_la_local"] == "2027-01-12T09:00"
    assert f["inainte"]["de_la_local"] is None
    assert (f["dupa"]["de_la_local"], f["dupa"]["pana_la_local"]) == \
        ("2027-01-12T16:00", "2027-01-19T23:59")
    assert f["dupa"]["pana_la"].startswith("2027-01-19T22:00")
    assert (f["sase_saptamani"]["de_la_local"], f["sase_saptamani"]["pana_la_local"]) == \
        ("2027-02-23T00:00", "2027-03-01T23:59")


# 9. Obs. 2 a CONTROLORULUI DUPĂ 279: test fixat, curs lipsă → eroare, nu tăcere
@pytest.mark.asyncio
async def test_9_test_fixat_fara_curs() -> None:
    from codrut.core.errors import DomainError
    from codrut.modules.practice.models import PracticeProgramSettings
    from codrut.modules.practice.teste_cunostinte.proiect import testul_proiectului

    async with SessionLocal() as s:
        try:
            ctx = await setup_practice_context(s)
            st = (await s.execute(select(PracticeProgramSettings).where(
                PracticeProgramSettings.project_id == ctx["project"].id
            ))).scalar_one()
            st.objective_catalog = None
            st.knowledge_test_id = uuid.UUID(await id_test("comunicare-asertiva", 2))
            await s.flush()
            with pytest.raises(DomainError) as e:
                await testul_proiectului(s, ctx["project"].id)
            assert e.value.code == "knowledge_test_without_course"
        finally:
            await s.rollback()
