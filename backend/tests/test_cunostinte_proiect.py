"""Testul de cunoștințe pe proiect — plicul 279 (C2-P1): coloanele noi și testul proiectului.

Fixtura de proiect e cea de la `test_practice_session_flow.py`; fiecare test se încheie cu
`rollback`, iar după `IntegrityError` sesiunea face `rollback` înainte de orice altă citire
(CI-279-5).
"""

from __future__ import annotations

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

import cunostinte_fixturi as F
from codrut.core.database import SessionLocal
from test_practice_session_flow import create_test_context


def _incarca(session, continut: bytes):
    from codrut.modules.practice.teste_cunostinte import incarca_testul

    return session.run_sync(lambda s: incarca_testul(s.connection(), continut))


async def _id_test(session, curs: str, versiune: int):
    return (await session.execute(text(
        "select id from practice_knowledge_tests where course_key = :c and version = :v"
    ), {"c": curs, "v": versiune})).scalar_one()


@pytest.mark.asyncio
async def test_1_coloanele_noi_pe_un_proiect_nou() -> None:
    async with SessionLocal() as session:
        try:
            ctx = await create_test_context(session)
            st = ctx["program_settings"]
            await session.refresh(st)
            assert st.training_starts_at is None
            assert st.training_days == 1
            assert st.knowledge_test_six_weeks is False
            assert st.knowledge_test_id is None
            sid = st.id
        finally:
            await session.rollback()
    for zile in (0, 6):
        async with SessionLocal() as session:
            try:
                ctx = await create_test_context(session)
                sid = ctx["program_settings"].id
                with pytest.raises(IntegrityError):
                    await session.execute(text(
                        "update practice_program_settings set training_days = :z where id = :i"
                    ), {"z": zile, "i": sid})
            finally:
                await session.rollback()


@pytest.mark.asyncio
async def test_2_testul_proiectului() -> None:
    import uuid

    from codrut.modules.practice.teste_cunostinte.proiect import testul_proiectului

    async with SessionLocal() as session:
        try:
            assert await testul_proiectului(session, uuid.uuid4()) is None  # fără setări
            ctx = await create_test_context(session)
            st, pid = ctx["program_settings"], ctx["project"].id
            st.objective_catalog = None
            await session.flush()
            assert await testul_proiectului(session, pid) is None  # fără catalog
            curs = F.cheie_noua()
            st.objective_catalog = curs
            await session.flush()
            assert await testul_proiectului(session, pid) is None  # catalog fără test
            await _incarca(session, F.octeti(F.test_inventat(curs=curs, versiune=1)))
            t = await testul_proiectului(session, pid)
            assert (t.course_key, t.version) == (curs, 1)
            await _incarca(session, F.octeti(F.test_inventat(curs=curs, versiune=2)))
            session.expire_all()
            t = await testul_proiectului(session, pid)
            assert (t.course_key, t.version) == (curs, 2)
            st = await session.get(type(st), st.id)
            st.knowledge_test_id = await _id_test(session, curs, 1)  # versiunea fixată
            await session.flush()
            t = await testul_proiectului(session, pid)
            assert (t.course_key, t.version) == (curs, 1)
        finally:
            await session.rollback()


@pytest.mark.asyncio
async def test_3_legatura_spre_alt_curs_nu_trece_pe_tacute() -> None:
    from codrut.modules.practice.teste_cunostinte.proiect import testul_proiectului

    from codrut.core.errors import DomainError

    async with SessionLocal() as session:
        try:
            ctx = await create_test_context(session)
            st, pid = ctx["program_settings"], ctx["project"].id
            curs, alt = F.cheie_noua(), F.cheie_noua()
            await _incarca(session, F.octeti(F.test_inventat(curs=alt)))
            st.objective_catalog = curs
            st.knowledge_test_id = await _id_test(session, alt, 1)
            await session.flush()
            with pytest.raises(DomainError) as e:
                await testul_proiectului(session, pid)
            assert e.value.code == "knowledge_test_course_mismatch"
        finally:
            await session.rollback()


@pytest.mark.asyncio
async def test_4_un_test_fixat_pe_proiect_nu_se_poate_sterge() -> None:
    async with SessionLocal() as session:
        try:
            ctx = await create_test_context(session)
            st = ctx["program_settings"]
            curs = F.cheie_noua()
            await _incarca(session, F.octeti(F.test_inventat(curs=curs)))
            tid = await _id_test(session, curs, 1)
            st.objective_catalog = curs
            st.knowledge_test_id = tid
            await session.flush()
            with pytest.raises(IntegrityError):
                await session.execute(
                    text("delete from practice_knowledge_tests where id = :i"), {"i": tid}
                )
        finally:
            await session.rollback()
