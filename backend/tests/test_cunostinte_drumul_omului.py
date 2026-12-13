"""Drumul omului, cap-coadă, prin rute — plicul 282-A (regula 14.6).

Trainerul pune cursul, testul, data și ora; omul face testul de la început, apoi pe cel de la
final, își vede scorul, iar răspunsurile corecte numai după ce s-a închis testul. Ceasul e înghețat
(`raspunsuri._acum`, `setari._acum`). Același drum și cu testul vechi (CA v1): 3 variante unde
sunt 3, o singură bifă.
"""

from __future__ import annotations

import pytest
from sqlalchemy import text

from codrut.core.database import SessionLocal
from test_cunostinte_barem import (  # noqa: F401 — curățenia CI-282AM-1, autouse
    curata_proiectele_testului,
    ingheata,
)
from test_practice_router import make_test_client, setup_practice_context


async def _id(curs: str, versiune: int) -> str:
    async with SessionLocal() as s:
        return str((await s.execute(text(
            "select id from practice_knowledge_tests where course_key = :c and version = :v"
        ), {"c": curs, "v": versiune})).scalar_one())


@pytest.mark.asyncio
@pytest.mark.parametrize(("versiune", "bife", "cu_trei"), [(2, 2, 0), (1, 1, 12)])
async def test_drumul_omului_cap_coada(monkeypatch, versiune: int, bife: int,
                                       cu_trei: int) -> None:
    async with SessionLocal() as s:
        ctx = await setup_practice_context(s)
    p = ctx["project"].id
    baza = f"/api/practice/projects/{p}/test-cunostinte"
    test_id = await _id("comunicare-asertiva", versiune)
    ingheata(monkeypatch, "2027-01-05T10:00:00Z")
    async with make_test_client(ctx["trainer"]) as tr, make_test_client(ctx["participant"]) as om:
        r = await tr.put(f"{baza}/setari", json={
            "curs": "comunicare-asertiva", "test_id": test_id, "data": "2027-01-12",
            "ora": "09:00", "zile": 1, "sase_saptamani": False,
        })
        assert r.status_code == 200, r.text
        ingheata(monkeypatch, "2027-01-12T06:00:00Z")
        st = (await om.get(baza)).json()
        assert st["deschis"]["moment"] == "inainte"
        assert st["test"]["n"] == 20 and st["test"]["cel_mult_bife"] == bife
        r = await om.get(f"{baza}/intrebari")
        assert r.status_code == 200, r.text
        intrebari = r.json()["intrebari"]
        assert len(intrebari) == 20
        assert sum(1 for q in intrebari if len(q["variante"]) == 3) == cu_trei
        assert all(len(q["variante"]) in (3, 4) for q in intrebari)
        raspunsuri = [{"nr": q["nr"], "litere": ["a"]} for q in intrebari]
        r = await om.post(baza, json={"moment": "inainte", "raspunsuri": raspunsuri})
        assert r.status_code == 200, r.text
        assert [x["moment"] for x in r.json()["trimis"]] == ["inainte"]
        assert r.json()["scoruri"] == []
        ingheata(monkeypatch, "2027-01-12T08:00:00Z")
        r = await om.get(f"{baza}/intrebari")
        assert r.json()["error"]["code"] == "knowledge_test_closed"
        ingheata(monkeypatch, "2027-01-12T14:30:00Z")
        st = (await om.get(baza)).json()
        assert st["deschis"]["moment"] == "dupa"
        r = await om.post(baza, json={"moment": "dupa", "raspunsuri": raspunsuri})
        assert r.status_code == 200, r.text
        assert [x["moment"] for x in r.json()["scoruri"]] == ["inainte", "dupa"]
        r = await om.get(f"{baza}/corectura")
        assert r.json()["error"]["code"] == "knowledge_test_answers_not_yet"
        ingheata(monkeypatch, "2027-01-19T22:00:00Z")
        r = await om.get(f"{baza}/corectura")
        assert r.status_code == 200, r.text
        cor = r.json()["intrebari"]
        assert len(cor) == 20 and all(q["bifate"] == "a" for q in cor)
        assert all(any(v["corecta"] for v in q["variante"]) for q in cor)
        r = await tr.get(f"{baza}/setari")
        assert r.json()["are_raspunsuri"] is True
        r = await tr.put(f"{baza}/setari", json={
            "curs": "comunicare-asertiva", "test_id": test_id, "data": "2027-01-12",
            "ora": "10:00", "zile": 1, "sase_saptamani": False,
        })
        assert r.json()["error"]["code"] == "knowledge_test_locked"
