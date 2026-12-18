"""Migrarea de date `0080_teste_cunostinte_ca` — plicul 281 (C2-P1b).

Patru teste aprobate de Andrei intră în bază prin migrare, cu textele ÎNGHEȚATE în ea: la
comunicare asertivă și la feedback, câte o versiune 1 (testele vechi, opțiune) și o versiune 2
(setul nou din 6 dec, activ). Testele de mai jos verifică textele (amprentele), ce e în baza de
test după `alembic upgrade head`, coborârea și urcarea pe baza reală (tranzacție întoarsă) și
că nu se atinge nimic altceva. Constantele sunt scrise aici, din tabelul plicului.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
from types import ModuleType

import pytest
from sqlalchemy import text

import cunostinte_fixturi as F
from codrut.core.database import SessionLocal

NUME = "0080_teste_cunostinte_ca"
VERSIUNI = Path(__file__).resolve().parents[1] / "migrations" / "versions"
CALE = VERSIUNI / f"{NUME}.py"

AMPRENTA_CA_V1 = "c34bca4d2387cdfaa27b094770cf4c0c759a11ad917ba822b9fc6c07e34f1cf1"
AMPRENTA_CA_V2 = "5da7f6c8026fe022e38f4c5917ae560a8cc73e7b0d230a267f34cdfd782186bd"
AMPRENTA_FB_V1 = "3af761321a8f51ffd04c35987764247b4909f51c05c631f22a545b6923538bbb"
AMPRENTA_FB_V2 = "89131de988c2d7ee676bb3cf83cb0fcb1adf7137265e26defd3875db4a5bad81"
CURSURI = ("comunicare-asertiva", "feedback")
FB_V1_Q5_NOUA = "Exemplu → Efect → Schimbare"
FB_V1_Q5_VECHE = "Eveniment sau comportament → Efectul produs → Ce vrei să se schimbe"
ALTE_TABELE = ("practice_program_settings", "practice_objectives", "competency_scores",
               "practice_sessions")


def _migrarea() -> ModuleType:
    assert CALE.exists(), "migrarea 0080 lipsește"
    spec = importlib.util.spec_from_file_location(f"migrare_{NUME}", CALE)
    assert spec is not None and spec.loader is not None, "migrarea 0080 lipsește"
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def _texte(modul: ModuleType) -> dict[str, tuple[str, str]]:
    return {
        "CA_V1": (modul.CA_V1, AMPRENTA_CA_V1),
        "CA_V2": (modul.CA_V2, AMPRENTA_CA_V2),
        "FB_V1": (modul.FB_V1, AMPRENTA_FB_V1),
        "FB_V2": (modul.FB_V2, AMPRENTA_FB_V2),
    }


def _cu_op(conexiune, functie) -> None:
    from alembic.operations import Operations
    from alembic.runtime.migration import MigrationContext

    with Operations.context(MigrationContext.configure(conexiune)):
        functie()


async def _numar(session, tabel: str) -> int:
    assert tabel.isidentifier()  # numele tabelelor vin numai din acest fișier
    return (await session.execute(text(f"select count(*) from {tabel}"))).scalar_one()  # noqa: S608


async def _numaratori_cursuri(session) -> tuple[int, int, int]:
    teste = (await session.execute(text(
        "select count(*) from practice_knowledge_tests "
        "where course_key in ('comunicare-asertiva', 'feedback')"
    ))).scalar_one()
    intrebari = (await session.execute(text(
        "select count(*) from practice_knowledge_questions q join practice_knowledge_tests t "
        "on t.id = q.test_id where t.course_key in ('comunicare-asertiva', 'feedback')"
    ))).scalar_one()
    variante = (await session.execute(text(
        "select count(*) from practice_knowledge_options o "
        "join practice_knowledge_questions q on q.id = o.question_id "
        "join practice_knowledge_tests t on t.id = q.test_id "
        "where t.course_key in ('comunicare-asertiva', 'feedback')"
    ))).scalar_one()
    return teste, intrebari, variante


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


async def _verifica_cele_patru(session, modul: ModuleType) -> None:
    """Punctul 4: exact cele patru teste, octet cu octet față de textele înghețate."""
    asteptat = {
        "comunicare-asertiva": [
            (modul.CA_V1, AMPRENTA_CA_V1, False, "Comunicarea asertivă — TEST IN", 68, 20),
            (modul.CA_V2, AMPRENTA_CA_V2, True, None, 80, 30),
        ],
        "feedback": [
            (modul.FB_V1, AMPRENTA_FB_V1, False, "Feedback like a PRO — TEST IN", 67, 20),
            (modul.FB_V2, AMPRENTA_FB_V2, True, "Feedback — testul de cunoștințe", 80, 30),
        ],
    }
    total_variante = 0
    for curs, randuri in asteptat.items():
        teste = await _testele(session, curs)
        assert [t["version"] for t in teste] == [1, 2], curs
        for t, (sursa, amprenta, activ, titlu, n_var, n_cor) in zip(teste, randuri, strict=True):
            d = json.loads(sursa)
            assert t["source_sha256"] == amprenta
            assert t["is_active"] is activ
            assert t["question_count"] == 20
            assert t["approval_note"] == d["aprobare"]
            assert t["title"].encode("utf-8") == d["titlu"].encode("utf-8")
            if titlu is not None:
                assert t["title"] == titlu
            qs = await _intrebarile(session, t["id"])
            assert [q["order_index"] for q in qs] == [q["nr"] for q in d["intrebari"]]
            variante = corecte = 0
            for rand, q in zip(qs, d["intrebari"], strict=True):
                assert rand["text"].encode("utf-8") == q["text"].encode("utf-8")
                assert rand["explanation"] == q.get("explicatie")
                vs = await _variantele(session, rand["id"])
                assert [v["letter"] for v in vs] == list(q["variante"])
                for v in vs:
                    assert v["text"].encode("utf-8") == q["variante"][v["letter"]].encode("utf-8")
                    assert v["is_correct"] is (v["letter"] in q["corecte"])
                variante += len(vs)
                corecte += sum(1 for v in vs if v["is_correct"])
            assert (variante, corecte) == (n_var, n_cor), (curs, t["version"])
            total_variante += variante
    assert total_variante == 295
    assert (await session.execute(text(
        "select count(*) from practice_knowledge_tests "
        "where course_key in ('comunicare-asertiva', 'feedback')"
    ))).scalar_one() == 4


# 1. Revizia
def test_1_revizia() -> None:
    modul = _migrarea()
    assert modul.revision == NUME and len(NUME) == 24 <= 32
    assert modul.down_revision == "0079_practice_knowledge_tests"
    urmasi = sorted(
        p.name for p in VERSIUNI.glob("*.py")
        if f'down_revision = "{NUME}"' in p.read_text(encoding="utf-8")
    )
    assert urmasi == ["0081_knowledge_test_answers.py"]


# 2. Textele înghețate sunt cele aprobate
def test_2_textele_inghetate_sunt_cele_aprobate() -> None:
    modul = _migrarea()
    for nume, (sursa, amprenta) in _texte(modul).items():
        assert hashlib.sha256(sursa.encode("utf-8")).hexdigest() == amprenta, nume
        assert getattr(modul, f"AMPRENTA_{nume}") == amprenta, nume
    assert modul.FISIERE == (
        (modul.CA_V1, AMPRENTA_CA_V1),
        (modul.CA_V2, AMPRENTA_CA_V2),
        (modul.FB_V1, AMPRENTA_FB_V1),
        (modul.FB_V2, AMPRENTA_FB_V2),
    )
    assert modul.CURSURI == CURSURI
    assert not hasattr(modul, "CURS")


# 3. Trec §2 (cu regula 6 nouă: 3 sau 4 variante)
def test_3_trec_validarea() -> None:
    from codrut.modules.practice.teste_cunostinte import valideaza_testul

    modul = _migrarea()
    ca1 = valideaza_testul(modul.CA_V1.encode("utf-8"))
    ca2 = valideaza_testul(modul.CA_V2.encode("utf-8"))
    fb1 = valideaza_testul(modul.FB_V1.encode("utf-8"))
    fb2 = valideaza_testul(modul.FB_V2.encode("utf-8"))

    assert (ca1["curs"], ca1["versiune"]) == ("comunicare-asertiva", 1)
    assert "".join(str(len(q["variante"])) for q in ca1["intrebari"]) == "34444433433333434333"
    assert "".join("".join(q["corecte"]) for q in ca1["intrebari"]) == "abdcbdcbdcbacadadcab"

    assert (fb1["curs"], fb1["versiune"]) == ("feedback", 1)
    assert "".join(str(len(q["variante"])) for q in fb1["intrebari"]) == "34333434343433334334"
    assert "".join("".join(q["corecte"]) for q in fb1["intrebari"]) == "bdbacaadbbcdacabdccd"
    assert fb1["intrebari"][4]["variante"]["c"] == FB_V1_Q5_NOUA
    assert FB_V1_Q5_VECHE not in modul.FB_V1

    for d, curs in ((ca2, "comunicare-asertiva"), (fb2, "feedback")):
        assert (d["curs"], d["versiune"]) == (curs, 2)
        assert len(d["intrebari"]) == 20
        assert all(len(q["variante"]) == 4 for q in d["intrebari"])


# 4. Ce e în baza de test după `alembic upgrade head`
@pytest.mark.asyncio
async def test_4_baza_de_test_are_cele_patru_teste() -> None:
    modul = _migrarea()
    async with SessionLocal() as session:
        try:
            await _verifica_cele_patru(session, modul)
            assert await _numaratori_cursuri(session) == (4, 80, 295)
        finally:
            await session.rollback()


# 5. Aceiași octeți prin funcția lui 279 → „exista”
@pytest.mark.asyncio
async def test_5_aceiasi_octeti_prin_functie_exista() -> None:
    from codrut.modules.practice.teste_cunostinte import incarca_testul

    modul = _migrarea()
    async with SessionLocal() as session:
        try:
            inainte = await _numaratori_cursuri(session)
            toate = (
                await _numar(session, "practice_knowledge_tests"),
                await _numar(session, "practice_knowledge_questions"),
                await _numar(session, "practice_knowledge_options"),
            )
            for nume, (sursa, _) in _texte(modul).items():
                continut = sursa.encode("utf-8")
                rezultat = await session.run_sync(
                    lambda s, b=continut: incarca_testul(s.connection(), b)
                )
                assert rezultat == "exista", nume
            assert await _numaratori_cursuri(session) == inainte
            assert (
                await _numar(session, "practice_knowledge_tests"),
                await _numar(session, "practice_knowledge_questions"),
                await _numar(session, "practice_knowledge_options"),
            ) == toate
        finally:
            await session.rollback()


# 6. Coborârea și urcarea, pe baza reală, într-o tranzacție întoarsă
@pytest.mark.asyncio
async def test_6_coborarea_si_urcarea() -> None:
    modul = _migrarea()
    async with SessionLocal() as session:
        try:
            alte = [await _numar(session, t) for t in ALTE_TABELE]
            await session.run_sync(lambda s: _cu_op(s.connection(), modul.downgrade))
            assert await _numaratori_cursuri(session) == (0, 0, 0)
            await session.run_sync(lambda s: _cu_op(s.connection(), modul.upgrade))
            await _verifica_cele_patru(session, modul)
            assert await _numaratori_cursuri(session) == (4, 80, 295)
            await session.run_sync(lambda s: _cu_op(s.connection(), modul.upgrade))
            assert await _numaratori_cursuri(session) == (4, 80, 295)
            assert [await _numar(session, t) for t in ALTE_TABELE] == alte
        finally:
            await session.rollback()


# 7. Coborârea refuză când cursurile au și alte teste
@pytest.mark.asyncio
@pytest.mark.parametrize("curs", CURSURI)
async def test_7_coborarea_refuza_cand_nu_e_singura(curs: str) -> None:
    from codrut.modules.practice.teste_cunostinte import incarca_testul

    modul = _migrarea()
    continut = F.octeti(F.test_inventat(curs=curs, versiune=3))
    async with SessionLocal() as session:
        try:
            rezultat = await session.run_sync(lambda s: incarca_testul(s.connection(), continut))
            assert rezultat == "nou"
            inainte = await _numaratori_cursuri(session)
            assert inainte[0] == 5
            with pytest.raises(RuntimeError):
                await session.run_sync(lambda s: _cu_op(s.connection(), modul.downgrade))
            assert await _numaratori_cursuri(session) == inainte
        finally:
            await session.rollback()


# 8. Upgrade-ul refuză un text schimbat
@pytest.mark.asyncio
@pytest.mark.parametrize("nume", ["CA_V1", "FB_V1"])
async def test_8_upgrade_refuza_un_text_schimbat(monkeypatch, nume: str) -> None:
    modul = _migrarea()
    sursa, amprenta = _texte(modul)[nume]
    monkeypatch.setattr(modul, "FISIERE", ((sursa + " ", amprenta),))
    async with SessionLocal() as session:
        try:
            inainte = await _numaratori_cursuri(session)
            with pytest.raises(RuntimeError, match="amprenta aprobată"):
                await session.run_sync(lambda s: _cu_op(s.connection(), modul.upgrade))
            assert await _numaratori_cursuri(session) == inainte
        finally:
            await session.rollback()


# 9. Trei variante prin funcția lui 279
@pytest.mark.asyncio
async def test_9_trei_variante_prin_functie() -> None:
    from codrut.modules.practice.teste_cunostinte import incarca_testul

    curs = F.cheie_noua()
    d = F.test_inventat(curs=curs)
    del d["intrebari"][0]["variante"]["d"]
    d["intrebari"][0]["corecte"] = ["b"]
    continut = F.octeti(d)
    async with SessionLocal() as session:
        try:
            rezultat = await session.run_sync(lambda s: incarca_testul(s.connection(), continut))
            assert rezultat == "nou"
            (t,) = await _testele(session, curs)
            qs = await _intrebarile(session, t["id"])
            numar = [len(await _variantele(session, q["id"])) for q in qs]
            assert numar[0] == 3 and set(numar[1:]) == {4}
            assert [v["letter"] for v in await _variantele(session, qs[0]["id"])] == ["a", "b", "c"]
        finally:
            await session.rollback()


# 10. Nimic altceva atins
@pytest.mark.asyncio
async def test_10_nimic_altceva_atins() -> None:
    modul = _migrarea()
    async with SessionLocal() as session:
        try:
            inainte = [await _numar(session, t) for t in ALTE_TABELE]
            await session.run_sync(lambda s: _cu_op(s.connection(), modul.downgrade))
            await session.run_sync(lambda s: _cu_op(s.connection(), modul.upgrade))
            await session.run_sync(lambda s: _cu_op(s.connection(), modul.upgrade))
            assert [await _numar(session, t) for t in ALTE_TABELE] == inainte
            assert (await session.execute(text(
                "select count(*) from practice_program_settings where knowledge_test_id is not null"
            ))).scalar_one() == 0
        finally:
            await session.rollback()
