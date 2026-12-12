"""Testul de cunoștințe, partea omului — plicul 282-A (C2-P2), serviciul `raspunsuri`.

Pe baza de test; `acum` dat explicit; fiecare test se încheie cu `rollback`. Cursurile sunt
inventate (`curs-de-proba-<hex8>`, testul inventat al lui 279) sau cele 4 teste ale lui 281 unde
se cer 3 variante sau 2 corecte. Profilurile vin din fixtura existentă, cu nume inventate.
Importurile din `raspunsuri` se fac ÎN teste, ca roșul de dinainte de cod să fie din motivul
potrivit.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import text

import cunostinte_fixturi as F
from codrut.core.database import SessionLocal
from codrut.core.errors import DomainError
from codrut.modules.identity.models import UserAccountType, UserRole
from codrut.modules.identity.schemas import SessionPrincipal
from codrut.modules.identity.terms import CURRENT_TERMS_VERSION
from test_practice_session_flow import create_test_context

START = datetime(2027, 1, 12, 7, 0, tzinfo=UTC)  # 12 ian 2027, 09:00 în ora României


def Z(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def principal_pentru(email: str) -> SessionPrincipal:
    return SessionPrincipal(
        user_id=uuid.uuid4(),
        email=email,
        role=UserRole.participant,
        account_type=UserAccountType.registered,
        access_mode="account",
        consent_current=True,
        terms_accepted_at=datetime.now(UTC),
        terms_version=CURRENT_TERMS_VERSION,
        session_token=f"tok-{uuid.uuid4().hex[:8]}",
    )


async def incarca(session, d: dict) -> uuid.UUID:
    from codrut.modules.practice.teste_cunostinte import incarca_testul

    await session.run_sync(lambda s: incarca_testul(s.connection(), F.octeti(d)))
    return await id_test(session, d["curs"], d["versiune"])


async def id_test(session, curs: str, versiune: int) -> uuid.UUID:
    return (await session.execute(text(
        "select id from practice_knowledge_tests where course_key = :c and version = :v"
    ), {"c": curs, "v": versiune})).scalar_one()


def un_singur_corect(d: dict) -> dict:
    for q in d["intrebari"]:
        q["corecte"] = q["corecte"][:1]
    return d


async def proiect(
    session, *, curs: str | None = None, start: datetime | None = START, zile: int = 1,
    sase: bool = False, fixat: uuid.UUID | None = None,
):
    ctx = await create_test_context(session)
    st = ctx["program_settings"]
    st.objective_catalog = curs
    st.training_starts_at = start
    st.training_days = zile
    st.knowledge_test_six_weeks = sase
    st.knowledge_test_id = fixat
    await session.flush()
    return ctx, principal_pentru(ctx["profile"].email)


async def al_doilea_om(session, ctx, *, membru: bool = True, activ: bool = True):
    from codrut.modules.companies.models import ParticipantProfile, ProjectMembership

    marca = uuid.uuid4().hex[:8]
    p = ParticipantProfile(
        company_id=ctx["company"].id, full_name=f"Om inventat {marca}",
        email=f"om-{marca}@example.com",
    )
    session.add(p)
    await session.flush()
    if membru:
        session.add(ProjectMembership(
            company_id=ctx["company"].id, project_id=ctx["project"].id,
            participant_profile_id=p.id, active=activ,
        ))
        await session.flush()
    return p, principal_pentru(p.email)


def toate(n: int, litere: list[str] | None = None) -> list[dict]:
    return [{"nr": i, "litere": list(litere or ["b"])} for i in range(1, n + 1)]


async def numar(session, tabel: str) -> int:
    # numele tabelului vine numai din testele de aici, nu de la utilizator
    return (await session.execute(text(f"select count(*) from {tabel}"))).scalar_one()  # noqa: S608


async def cod(coro) -> str:
    with pytest.raises(DomainError) as e:
        await coro
    return e.value.code


# 1. Ferestrele la minut
@pytest.mark.asyncio
async def test_1_ferestrele_la_minut() -> None:
    from codrut.modules.practice.teste_cunostinte.raspunsuri import starea_mea

    async with SessionLocal() as s:
        try:
            curs = F.cheie_noua()
            await incarca(s, F.test_inventat(curs=curs))
            ctx, om = await proiect(s, curs=curs)
            pid = ctx["project"].id
            st = await starea_mea(s, om, pid, acum=Z("2027-01-12T06:59:00Z"))
            assert st["deschis"]["moment"] == "inainte"
            assert st["deschis"]["se_inchide_la"] == Z("2027-01-12T07:00:00Z")
            assert st["deschis"]["se_inchide_la_local"] == "2027-01-12T09:00"
            st = await starea_mea(s, om, pid, acum=Z("2027-01-12T07:00:00Z"))
            assert st["deschis"] is None
            assert st["urmatorul"]["moment"] == "dupa"
            assert st["urmatorul"]["se_deschide_la"] == Z("2027-01-12T14:00:00Z")
            assert st["urmatorul"]["se_deschide_la_local"] == "2027-01-12T16:00"
            st = await starea_mea(s, om, pid, acum=Z("2027-01-12T14:00:00Z"))
            assert st["deschis"]["moment"] == "dupa"
            # CI-282-5: „dupa” se închide la 00:00 a doua zi; pe ecran, 23:59
            assert st["deschis"]["se_inchide_la_local"] == "2027-01-19T23:59"
            st = await starea_mea(s, om, pid, acum=Z("2027-01-19T21:59:00Z"))
            assert st["deschis"]["moment"] == "dupa"
            st = await starea_mea(s, om, pid, acum=Z("2027-01-19T22:00:00Z"))
            assert st["deschis"] is None and st["urmatorul"] is None
            assert st["corectura_deschisa"] is True
            assert st["corectura_de_la_local"] == "2027-01-19T23:59"
        finally:
            await s.rollback()


# 2. Trimiterea
@pytest.mark.asyncio
async def test_2_trimiterea() -> None:
    from codrut.modules.practice.teste_cunostinte.raspunsuri import trimite

    async with SessionLocal() as s:
        try:
            curs = F.cheie_noua()
            tid = await incarca(s, F.test_inventat(curs=curs))
            ctx, om = await proiect(s, curs=curs)
            pid = ctx["project"].id
            acum = Z("2027-01-12T06:00:00Z")
            r = toate(10)
            r[2]["litere"] = ["c", "a"]  # întrebarea 3 are corecte a și c
            st = await trimite(s, om, pid, "inainte", r, acum=acum)
            assert st["trimis"] == [{"moment": "inainte", "trimis_la": acum}]
            assert st["scoruri"] == []  # după „înainte”: nimic
            rand = (await s.execute(text(
                "select id, test_id, score, question_count, submitted_at, moment "
                "from practice_knowledge_submissions where project_id = :p"
            ), {"p": pid})).mappings().one()
            assert (rand["test_id"], rand["score"], rand["question_count"]) == (tid, 10, 10)
            assert rand["submitted_at"] == acum and rand["moment"] == "inainte"
            litere = dict((await s.execute(text(
                "select q.order_index, a.letters from practice_knowledge_answers a "
                "join practice_knowledge_questions q on q.id = a.question_id "
                "where a.submission_id = :i"
            ), {"i": rand["id"]})).all())
            assert len(litere) == 10 and litere[3] == "ac" and litere[1] == "b"
            n0 = await numar(s, "practice_knowledge_answers")
            assert await cod(trimite(s, om, pid, "inainte", toate(10), acum=acum)) \
                == "knowledge_test_already_sent"
            assert await numar(s, "practice_knowledge_answers") == n0
            assert await cod(trimite(s, om, pid, "dupa", toate(10), acum=acum)) \
                == "knowledge_test_wrong_moment"
            assert await cod(trimite(s, om, pid, "inainte", toate(10),
                                     acum=Z("2027-01-12T07:00:00Z"))) == "knowledge_test_closed"
        finally:
            await s.rollback()


def _lipsa(r):
    return r[:-1]


def _in_plus(r):
    return [*r, {"nr": 11, "litere": ["b"]}]


def _repetat(r):
    return [*r[:-1], {"nr": 1, "litere": ["b"]}]


def _goale(r):
    r[0]["litere"] = []
    return r


def _trei(r):
    r[0]["litere"] = ["a", "b", "c"]
    return r


def _repetata(r):
    r[0]["litere"] = ["b", "b"]
    return r


def _mare(r):
    r[0]["litere"] = ["B"]
    return r


def _nesir(r):
    r[0]["litere"] = [1]
    return r


# 3. Forma răspunsurilor
@pytest.mark.asyncio
@pytest.mark.parametrize("strica", [_lipsa, _in_plus, _repetat, _goale, _trei, _repetata, _mare,
                                    _nesir])
async def test_3_forma_raspunsurilor(strica) -> None:
    from codrut.modules.practice.teste_cunostinte.raspunsuri import trimite

    async with SessionLocal() as s:
        try:
            curs = F.cheie_noua()
            await incarca(s, F.test_inventat(curs=curs))
            ctx, om = await proiect(s, curs=curs)
            n0 = await numar(s, "practice_knowledge_submissions")
            r = strica(toate(10))
            assert await cod(trimite(s, om, ctx["project"].id, "inainte", r,
                                     acum=Z("2027-01-12T06:00:00Z"))) \
                == "knowledge_test_bad_answers"
            assert await numar(s, "practice_knowledge_submissions") == n0
        finally:
            await s.rollback()


@pytest.mark.asyncio
async def test_3b_litera_din_afara_variantelor_intrebarii_ca_v1() -> None:
    from codrut.modules.practice.teste_cunostinte.raspunsuri import trimite

    async with SessionLocal() as s:
        try:
            v1 = await id_test(s, "comunicare-asertiva", 1)
            ctx, om = await proiect(s, curs="comunicare-asertiva", fixat=v1)
            trei = (await s.execute(text(
                "select q.order_index from practice_knowledge_questions q "
                "join practice_knowledge_options o on o.question_id = q.id "
                "where q.test_id = :t group by q.order_index having count(*) = 3 "
                "order by 1 limit 1"
            ), {"t": v1})).scalar_one()
            r = toate(20, ["a"])
            r[trei - 1]["litere"] = ["d"]
            assert await cod(trimite(s, om, ctx["project"].id, "inainte", r,
                                     acum=Z("2027-01-12T06:00:00Z"))) \
                == "knowledge_test_bad_answers"
        finally:
            await s.rollback()


# 4. Punctarea ([test-punctare])
@pytest.mark.parametrize(("bifate", "corecte", "punct"), [
    ("bd", "bd", 1), ("b", "bd", 0), ("d", "bd", 0), ("ab", "bd", 0), ("ad", "bd", 0),
    ("c", "c", 1), ("ac", "c", 0), ("a", "c", 0),
])
def test_4_punctajul(bifate: str, corecte: str, punct: int) -> None:
    from codrut.modules.practice.teste_cunostinte.raspunsuri import punctaj

    assert punctaj(bifate, corecte) == punct


@pytest.mark.asyncio
async def test_4b_scorul_e_suma_si_fiecare_rand_are_punctul_lui() -> None:
    from codrut.modules.practice.teste_cunostinte.raspunsuri import trimite

    async with SessionLocal() as s:
        try:
            curs = F.cheie_noua()
            await incarca(s, F.test_inventat(curs=curs))
            ctx, om = await proiect(s, curs=curs)
            r = toate(10)
            r[0]["litere"] = ["a"]          # greșit
            r[2]["litere"] = ["a"]          # numai una din cele două corecte
            await trimite(s, om, ctx["project"].id, "inainte", r, acum=Z("2027-01-12T06:00:00Z"))
            randuri = (await s.execute(text(
                "select s.score, q.order_index, a.is_correct from practice_knowledge_answers a "
                "join practice_knowledge_submissions s on s.id = a.submission_id "
                "join practice_knowledge_questions q on q.id = a.question_id "
                "where s.project_id = :p order by 2"
            ), {"p": ctx["project"].id})).all()
            assert randuri[0][0] == 8
            assert [x[2] for x in randuri] == [False, True, False, *([True] * 7)]
        finally:
            await s.rollback()


# 5. Testele cu un singur răspuns corect peste tot ([282-o-corecta])
@pytest.mark.asyncio
async def test_5_cel_mult_bife() -> None:
    from codrut.modules.practice.teste_cunostinte.raspunsuri import starea_mea, trimite

    async with SessionLocal() as s:
        try:
            for curs in ("comunicare-asertiva", "feedback"):
                v1 = await id_test(s, curs, 1)
                ctx, om = await proiect(s, curs=curs, fixat=v1)
                pid = ctx["project"].id
                acum = Z("2027-01-12T06:00:00Z")
                assert (await starea_mea(s, om, pid, acum=acum))["test"]["cel_mult_bife"] == 1
                r = toate(20, ["a"])
                r[0]["litere"] = ["a", "b"]
                assert await cod(trimite(s, om, pid, "inainte", r, acum=acum)) \
                    == "knowledge_test_bad_answers"
                ctx2, om2 = await proiect(s, curs=curs)  # v2, cel activ
                st = await starea_mea(s, om2, ctx2["project"].id, acum=acum)
                assert st["test"]["cel_mult_bife"] == 2 and st["test"]["n"] == 20
        finally:
            await s.rollback()


# 6. Fixarea versiunii
@pytest.mark.asyncio
async def test_6_fixarea_versiunii() -> None:
    from codrut.modules.practice.teste_cunostinte.raspunsuri import trimite

    async with SessionLocal() as s:
        try:
            curs = F.cheie_noua()
            await incarca(s, F.test_inventat(curs=curs, versiune=1))
            v2 = await incarca(s, F.test_inventat(curs=curs, versiune=2))
            ctx, om = await proiect(s, curs=curs)
            acum = Z("2027-01-12T06:00:00Z")
            await trimite(s, om, ctx["project"].id, "inainte", toate(10), acum=acum)
            st = await s.get(type(ctx["program_settings"]), ctx["program_settings"].id)
            await s.refresh(st)
            assert st.knowledge_test_id == v2
            v3 = await incarca(s, F.test_inventat(curs=curs, versiune=3))
            _, om2 = await al_doilea_om(s, ctx)
            await trimite(s, om2, ctx["project"].id, "inainte", toate(10), acum=acum)
            folosite = (await s.execute(text(
                "select distinct test_id from practice_knowledge_submissions where project_id = :p"
            ), {"p": ctx["project"].id})).scalars().all()
            assert folosite == [v2] and v3 != v2
            # proiect cu v1 ales de trainer
            v1 = await id_test(s, curs, 1)
            ctx3, om3 = await proiect(s, curs=curs, fixat=v1)
            await trimite(s, om3, ctx3["project"].id, "inainte", toate(10), acum=acum)
            assert (await s.execute(text(
                "select test_id from practice_knowledge_submissions where project_id = :p"
            ), {"p": ctx3["project"].id})).scalar_one() == v1
        finally:
            await s.rollback()


# 7. Omul în afara proiectului
@pytest.mark.asyncio
async def test_7_omul_in_afara_proiectului() -> None:
    from codrut.modules.practice.teste_cunostinte.raspunsuri import starea_mea, trimite

    async with SessionLocal() as s:
        try:
            curs = F.cheie_noua()
            await incarca(s, F.test_inventat(curs=curs))
            ctx, _ = await proiect(s, curs=curs)
            pid = ctx["project"].id
            acum = Z("2027-01-12T06:00:00Z")
            n0 = await numar(s, "practice_knowledge_submissions")
            _, strain = await al_doilea_om(s, ctx, membru=False)
            _, scos = await al_doilea_om(s, ctx, activ=False)  # CI-282-8 (a)
            fara_profil = principal_pentru(f"nimeni-{uuid.uuid4().hex[:8]}@example.com")
            for om in (strain, scos, fara_profil):
                assert await cod(trimite(s, om, pid, "inainte", toate(10), acum=acum)) \
                    == "participant_not_found"
                assert await cod(starea_mea(s, om, pid, acum=acum)) == "participant_not_found"
            assert await numar(s, "practice_knowledge_submissions") == n0
        finally:
            await s.rollback()


# 8. Fără oră de început; fără curs și fără test fixat
@pytest.mark.asyncio
async def test_8_fara_ora_si_fara_curs() -> None:
    from codrut.modules.practice.teste_cunostinte.raspunsuri import (
        intrebarile,
        starea_mea,
        trimite,
    )

    async with SessionLocal() as s:
        try:
            curs = F.cheie_noua()
            await incarca(s, F.test_inventat(curs=curs))
            acum = Z("2027-01-12T06:00:00Z")
            ctx, om = await proiect(s, curs=curs, start=None)
            st = await starea_mea(s, om, ctx["project"].id, acum=acum)
            assert st["test"] is not None
            assert st["deschis"] is None and st["urmatorul"] is None
            assert await cod(trimite(s, om, ctx["project"].id, "inainte", toate(10), acum=acum)) \
                == "knowledge_test_closed"
            assert await cod(intrebarile(s, om, ctx["project"].id, acum=acum)) \
                == "knowledge_test_closed"
            ctx2, om2 = await proiect(s, curs=None)
            st = await starea_mea(s, om2, ctx2["project"].id, acum=acum)
            assert st["test"] is None and st["deschis"] is None and st["scoruri"] == []
            assert await cod(trimite(s, om2, ctx2["project"].id, "inainte", toate(10),
                                     acum=acum)) == "knowledge_test_missing"
        finally:
            await s.rollback()


@pytest.mark.asyncio
async def test_8b_test_al_altui_curs_cartonasul_nu_apare() -> None:
    """CI-282-8 (d): `/setup` poate schimba cursul; atunci `starea_mea` întoarce `test = None`."""
    from codrut.modules.practice.teste_cunostinte.raspunsuri import starea_mea

    async with SessionLocal() as s:
        try:
            fb = await id_test(s, "feedback", 2)
            ctx, om = await proiect(s, curs="comunicare-asertiva", fixat=fb)
            st = await starea_mea(s, om, ctx["project"].id, acum=Z("2027-01-12T06:00:00Z"))
            assert st["test"] is None and st["deschis"] is None
        finally:
            await s.rollback()


# 9. Două zile, cu 6 săptămâni (valorile lui 279, CI-279-4)
@pytest.mark.asyncio
async def test_9_doua_zile_cu_sase_saptamani() -> None:
    from codrut.modules.practice.teste_cunostinte.raspunsuri import starea_mea

    async with SessionLocal() as s:
        try:
            curs = F.cheie_noua()
            await incarca(s, F.test_inventat(curs=curs))
            ctx, om = await proiect(s, curs=curs, zile=2, sase=True)
            pid = ctx["project"].id

            async def la(x):
                return await starea_mea(s, om, pid, acum=Z(x))

            assert (await la("2027-01-13T13:59:00Z"))["urmatorul"]["se_deschide_la"] \
                == Z("2027-01-13T14:00:00Z")
            assert (await la("2027-01-13T14:00:00Z"))["deschis"]["moment"] == "dupa"
            st = await la("2027-01-20T21:59:00Z")
            assert st["deschis"]["moment"] == "dupa"
            assert st["deschis"]["se_inchide_la"] == Z("2027-01-20T22:00:00Z")
            st = await la("2027-01-20T22:00:00Z")
            assert st["deschis"] is None
            assert st["urmatorul"]["moment"] == "sase_saptamani"
            assert st["urmatorul"]["se_deschide_la"] == Z("2027-02-23T22:00:00Z")
            assert st["corectura_deschisa"] is False
            st = await la("2027-02-23T22:00:00Z")
            assert st["deschis"]["moment"] == "sase_saptamani"
            assert st["deschis"]["se_inchide_la"] == Z("2027-03-02T22:00:00Z")
            assert st["deschis"]["se_inchide_la_local"] == "2027-03-02T23:59"
            st = await la("2027-03-02T22:00:00Z")
            assert st["deschis"] is None and st["corectura_deschisa"] is True
            assert st["corectura_de_la_local"] == "2027-03-02T23:59"
        finally:
            await s.rollback()


# 10. Nimic altceva atins
@pytest.mark.asyncio
async def test_10_nimic_altceva_atins() -> None:
    from codrut.modules.practice.teste_cunostinte.raspunsuri import trimite

    tabele = ("competency_scores", "practice_sessions", "practice_objective_choices",
              "practice_knowledge_tests", "practice_knowledge_questions",
              "practice_knowledge_options")
    async with SessionLocal() as s:
        try:
            curs = F.cheie_noua()
            await incarca(s, F.test_inventat(curs=curs))
            ctx, om = await proiect(s, curs=curs)
            inainte = {t: await numar(s, t) for t in tabele}
            await trimite(s, om, ctx["project"].id, "inainte", toate(10),
                          acum=Z("2027-01-12T06:00:00Z"))
            await trimite(s, om, ctx["project"].id, "dupa", toate(10),
                          acum=Z("2027-01-12T15:00:00Z"))
            assert {t: await numar(s, t) for t in tabele} == inainte
        finally:
            await s.rollback()
