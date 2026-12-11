"""Testul de cunoștințe ca date — plicul 279 (C2-P1): validarea și încărcarea fișierului aprobat.

Fiecare test folosește o cheie de curs proprie și se încheie cu `rollback` (CI-279-5): nimic nu
rămâne în bază, iar o rulare căzută nu încurcă următoarea. Numărătorile se fac pe cheile testului
sau ca diferență înainte/după.
"""

from __future__ import annotations

import hashlib
import json

import pytest
from sqlalchemy import text

import cunostinte_fixturi as F
from codrut.core.database import SessionLocal


def _incarca(session, continut: bytes):
    from codrut.modules.practice.teste_cunostinte import incarca_testul

    return session.run_sync(lambda s: incarca_testul(s.connection(), continut))


async def _numar(session, tabel: str) -> int:
    assert tabel.isidentifier()  # numele tabelelor vin numai din acest fișier
    return (await session.execute(text(f"select count(*) from {tabel}"))).scalar_one()  # noqa: S608


async def _numaratori(session) -> tuple[int, int, int]:
    return (
        await _numar(session, "practice_knowledge_tests"),
        await _numar(session, "practice_knowledge_questions"),
        await _numar(session, "practice_knowledge_options"),
    )


async def _testele(session, curs: str):
    return (await session.execute(text(
        "select id, version, title, approval_note, source_sha256, question_count, is_active "
        "from practice_knowledge_tests where course_key = :c order by version"
    ), {"c": curs})).mappings().all()


async def _intrebarile(session, test_id):
    return (await session.execute(text(
        "select id, order_index, text, explanation from practice_knowledge_questions "
        "where test_id = :t order by order_index"
    ), {"t": test_id})).mappings().all()


async def _variantele(session, question_id):
    return (await session.execute(text(
        "select letter, text, is_correct from practice_knowledge_options "
        "where question_id = :q order by letter"
    ), {"q": question_id})).mappings().all()


@pytest.mark.asyncio
async def test_1_doua_fisiere_valide_intra_octet_cu_octet() -> None:
    c10, c20 = F.cheie_noua(), F.cheie_noua()
    d10, d20 = F.test_inventat(10, curs=c10), F.test_inventat(20, curs=c20)
    async with SessionLocal() as session:
        try:
            for d in (d10, d20):
                b = F.octeti(d)
                assert await _incarca(session, b) == "nou"
            n_t = n_q = n_o = 0
            for d in (d10, d20):
                b = F.octeti(d)
                (t,) = await _testele(session, d["curs"])
                n_t += 1
                assert t["source_sha256"] == hashlib.sha256(b).hexdigest()
                assert t["question_count"] == len(d["intrebari"])
                assert t["approval_note"] == d["aprobare"]
                assert t["title"].encode("utf-8") == d["titlu"].encode("utf-8")
                assert t["is_active"] is True
                qs = await _intrebarile(session, t["id"])
                assert [q["order_index"] for q in qs] == list(range(1, len(d["intrebari"]) + 1))
                for q, qd in zip(qs, d["intrebari"], strict=True):
                    n_q += 1
                    assert q["text"].encode("utf-8") == qd["text"].encode("utf-8")
                    assert q["explanation"] == qd.get("explicatie")
                    vs = await _variantele(session, q["id"])
                    assert [v["letter"] for v in vs] == ["a", "b", "c", "d"]
                    for v in vs:
                        n_o += 1
                        assert v["text"].encode("utf-8") == qd["variante"][v["letter"]].encode(
                            "utf-8"
                        )
                        assert v["is_correct"] is (v["letter"] in qd["corecte"])
            assert (n_t, n_q, n_o) == (2, 30, 120)
            # sedila rămâne sedilă, virgula rămâne virgulă
            (t,) = await _testele(session, c10)
            q2 = (await _intrebarile(session, t["id"]))[1]
            vc = [v for v in await _variantele(session, q2["id"]) if v["letter"] == "c"][0]
            assert "ş" in vc["text"] and "ș" not in vc["text"]
            q1 = (await _intrebarile(session, t["id"]))[0]
            va = [v for v in await _variantele(session, q1["id"]) if v["letter"] == "a"][0]
            assert "ș" in va["text"] and "ş" not in va["text"]
        finally:
            await session.rollback()


@pytest.mark.asyncio
async def test_2_aceiasi_octeti_inca_o_data_exista() -> None:
    d = F.test_inventat(curs=F.cheie_noua())
    async with SessionLocal() as session:
        try:
            assert await _incarca(session, F.octeti(d)) == "nou"
            inainte = await _numaratori(session)
            assert await _incarca(session, F.octeti(d)) == "exista"
            assert await _numaratori(session) == inainte
        finally:
            await session.rollback()


@pytest.mark.asyncio
async def test_3_aceeasi_versiune_alt_continut_e_refuzata() -> None:
    from codrut.modules.practice.teste_cunostinte import TestInvalid

    d = F.test_inventat(curs=F.cheie_noua())
    async with SessionLocal() as session:
        try:
            assert await _incarca(session, F.octeti(d)) == "nou"
            inainte = await _numaratori(session)
            d2 = json.loads(F.octeti(d))
            d2["titlu"] = d2["titlu"] + "!"
            with pytest.raises(TestInvalid):
                await _incarca(session, F.octeti(d2))
            assert await _numaratori(session) == inainte
        finally:
            await session.rollback()


@pytest.mark.asyncio
async def test_4_versiunile_unui_curs() -> None:
    from codrut.modules.practice.teste_cunostinte import TestInvalid

    curs = F.cheie_noua()
    v1 = F.test_inventat(curs=curs, versiune=1)
    v2 = F.test_inventat(curs=curs, versiune=2, titlu="Curs de probă — versiunea a doua")
    async with SessionLocal() as session:
        try:
            assert await _incarca(session, F.octeti(v1)) == "nou"
            (t1,) = await _testele(session, curs)
            q1_inainte = await _intrebarile(session, t1["id"])
            assert await _incarca(session, F.octeti(v2)) == "nou"
            t1n, t2n = await _testele(session, curs)
            assert (t1n["version"], t1n["is_active"]) == (1, False)
            assert (t2n["version"], t2n["is_active"]) == (2, True)
            assert await _intrebarile(session, t1["id"]) == q1_inainte
            altul = F.test_inventat(curs=curs, versiune=1, titlu="Altă versiune 1")
            with pytest.raises(TestInvalid):
                await _incarca(session, F.octeti(altul))
            assert await _incarca(session, F.octeti(v1)) == "exista"
            t1n, t2n = await _testele(session, curs)
            assert t1n["is_active"] is False and t2n["is_active"] is True
        finally:
            await session.rollback()
    # o versiune mai mică decât maximul, cu conținut nou, e refuzată
    curs = F.cheie_noua()
    async with SessionLocal() as session:
        try:
            v2 = F.test_inventat(curs=curs, versiune=2)
            assert await _incarca(session, F.octeti(v2)) == "nou"
            with pytest.raises(TestInvalid):
                await _incarca(session, F.octeti(F.test_inventat(curs=curs, versiune=1)))
        finally:
            await session.rollback()


@pytest.mark.asyncio
async def test_5_doua_cursuri_au_fiecare_un_test_activ() -> None:
    c1, c2 = F.cheie_noua(), F.cheie_noua()
    async with SessionLocal() as session:
        try:
            for c in (c1, c2):
                assert await _incarca(session, F.octeti(F.test_inventat(curs=c))) == "nou"
            for c in (c1, c2):
                (t,) = await _testele(session, c)
                assert t["is_active"] is True
        finally:
            await session.rollback()


def _cazul(nume: str) -> bytes:  # noqa: C901 — tabelul refuzurilor, un caz pe ramură
    curs = F.cheie_noua()
    d = F.test_inventat(curs=curs)
    q = d["intrebari"]
    if nume == "9 intrebari":
        d = F.test_inventat(9, curs=curs)
    elif nume == "21 intrebari":
        d = F.test_inventat(21, curs=curs)
    elif nume == "nr cu gol":
        q[4]["nr"] = 7
    elif nume == "nr in alta ordine":
        q[0]["nr"], q[1]["nr"] = 2, 1
    elif nume == "variante a b d":
        del q[0]["variante"]["c"]
    elif nume == "2 variante":
        del q[0]["variante"]["c"]
        del q[0]["variante"]["d"]
    elif nume == "corecta in afara variantelor":
        del q[0]["variante"]["d"]
        q[0]["corecte"] = ["d"]
    elif nume == "5 variante":
        q[0]["variante"]["e"] = "A cincea."
    elif nume == "variante b a c d":
        v = q[0]["variante"]
        q[0]["variante"] = {"b": v["b"], "a": v["a"], "c": v["c"], "d": v["d"]}
    elif nume == "varianta goala":
        q[0]["variante"]["a"] = ""
    elif nume == "variante identice":
        q[0]["variante"]["b"] = q[0]["variante"]["a"]
    elif nume == "corecte gol":
        q[0]["corecte"] = []
    elif nume == "corecte 3":
        q[0]["corecte"] = ["a", "b", "c"]
    elif nume == "corecte e":
        q[0]["corecte"] = ["e"]
    elif nume == "corecte a a":
        q[0]["corecte"] = ["a", "a"]
    elif nume == "corecte c a":
        q[0]["corecte"] = ["c", "a"]
    elif nume == "cheie in plus sus":
        d["autor"] = "cineva"
    elif nume == "cheie in plus la intrebare":
        q[0]["indiciu"] = "x"
    elif nume == "fara aprobare":
        del d["aprobare"]
    elif nume == "versiune 0":
        d["versiune"] = 0
    elif nume == "versiune sir":
        d["versiune"] = "1"
    elif nume == "versiune true":
        d["versiune"] = True
    elif nume == "versiune 1.0":
        d["versiune"] = 1.0
    elif nume == "nr true":
        q[0]["nr"] = True
    elif nume == "curs cu spatiu si majuscule":
        d["curs"] = "Curs Nou"
    elif nume == "curs cu newline":
        d["curs"] = "curs-de-proba\n"
    elif nume == "text cu spatiu la inceput":
        q[0]["text"] = " " + q[0]["text"]
    elif nume == "text gol":
        q[0]["text"] = ""
    elif nume == "explicatie goala":
        q[0]["explicatie"] = ""
    elif nume == "nu e utf-8":
        return F.octeti(d).replace("Întrebarea 1".encode(), b"\xff\xfeIntrebarea 1", 1)
    elif nume == "bom":
        return b"\xef\xbb\xbf" + F.octeti(d)
    elif nume == "json invalid":
        return F.octeti(d)[:-5]
    elif nume == "lista":
        return json.dumps([d], ensure_ascii=False).encode("utf-8")
    elif nume == "cheie repetata sus":
        s = F.octeti(d).decode("utf-8")
        linie = f'  "curs": "{curs}",\n'
        assert s.count(linie) == 1
        return s.replace(linie, linie + linie, 1).encode("utf-8")
    elif nume == "cheie repetata la variante":
        s = F.octeti(d).decode("utf-8")
        linie = '        "a": "Varianta a la întrebarea 1, cu ș și ț.",\n'
        assert s.count(linie) == 1
        return s.replace(linie, linie + linie, 1).encode("utf-8")
    else:
        raise AssertionError(nume)
    return F.octeti(d)


CAZURI = [
    "9 intrebari", "21 intrebari", "nr cu gol", "nr in alta ordine", "variante a b d", "5 variante",
    "variante b a c d", "varianta goala", "variante identice", "corecte gol", "corecte 3",
    "corecte e", "corecte a a", "corecte c a", "cheie in plus sus", "cheie in plus la intrebare",
    "fara aprobare", "versiune 0", "versiune sir", "versiune true", "curs cu spatiu si majuscule",
    "text cu spatiu la inceput", "text gol", "explicatie goala", "nu e utf-8", "bom",
    "json invalid", "lista",
    # CI-279-3 (d)
    "cheie repetata la variante", "cheie repetata sus", "curs cu newline", "nr true",
    "versiune 1.0",
    # plicul 281
    "2 variante", "corecta in afara variantelor",
]


@pytest.mark.asyncio
@pytest.mark.parametrize("nume", CAZURI)
async def test_6_refuzurile(nume: str) -> None:
    from codrut.modules.practice.teste_cunostinte import TestInvalid

    continut = _cazul(nume)
    async with SessionLocal() as session:
        try:
            inainte = await _numaratori(session)
            with pytest.raises(TestInvalid):
                await _incarca(session, continut)
            assert await _numaratori(session) == inainte
        finally:
            await session.rollback()


@pytest.mark.asyncio
async def test_7_incarcarea_scrie_numai_in_cele_trei_tabele() -> None:
    alte = ("practice_program_settings", "practice_objectives", "competency_scores",
            "practice_sessions")
    async with SessionLocal() as session:
        try:
            inainte = [await _numar(session, t) for t in alte]
            assert await _incarca(session, F.octeti(F.test_inventat(curs=F.cheie_noua()))) == "nou"
            assert [await _numar(session, t) for t in alte] == inainte
        finally:
            await session.rollback()
