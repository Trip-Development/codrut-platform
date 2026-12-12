"""Testul de cunoștințe, setările trainerului — plicul 282-A (C2-P2).

Trainerul alege cursul (o singură dată), testul (cel activ e ales dinainte), data și ora de
început a trainingului, câte zile ține și, dacă vrea, încă un test la 6 săptămâni. După primul
test trimis pe proiect, testul, data, ora și zilele nu se mai schimbă (fișa C2 §9.4); „6
săptămâni” se poate porni sau opri numai până se deschide testul de la final (fișa §5).

Scrie direct pe rândul `PracticeProgramSettings`; nu trece prin `setup_service`.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, time
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from codrut.core.errors import DomainError
from codrut.modules.practice.models import (
    PracticeKnowledgeSubmission,
    PracticeKnowledgeTest,
    PracticeObjective,
    PracticeProgramSettings,
)
from codrut.modules.practice.teste_cunostinte import momente
from codrut.modules.practice.teste_cunostinte.raspunsuri import (
    _local,
    _testul_sau_nimic,
    se_inchide_la_local,
)


def _acum() -> datetime:
    return datetime.now(UTC)


async def _setarile(
    session: AsyncSession, project_id: uuid.UUID, *, blocheaza: bool = False
) -> PracticeProgramSettings:
    cerere = select(PracticeProgramSettings).where(
        PracticeProgramSettings.project_id == project_id
    )
    if blocheaza:
        cerere = cerere.with_for_update()
    setari = (await session.execute(cerere)).scalar_one_or_none()
    if setari is None:
        raise DomainError(
            "Pornește întâi exersarea pe proiect.", code="practice_not_configured"
        )
    return setari


async def _cursurile(session: AsyncSession) -> list[dict[str, str]]:
    """Cursurile care se pot alege: cu test activ ȘI cu obiective active (ca la 230)."""
    cu_test = set((await session.execute(
        select(PracticeKnowledgeTest.course_key).where(PracticeKnowledgeTest.is_active.is_(True))
    )).scalars().all())
    randuri = (await session.execute(
        select(PracticeObjective.catalog, PracticeObjective.catalog_name)
        .where(PracticeObjective.is_active.is_(True))
        .order_by(PracticeObjective.catalog, PracticeObjective.order_index)
    )).all()
    vazute: dict[str, str] = {}
    for cheie, nume in randuri:
        if cheie in cu_test and cheie not in vazute:
            vazute[cheie] = nume
    return [{"cheie": k, "nume": v} for k, v in vazute.items()]


async def _numele_cursului(session: AsyncSession, curs: str | None) -> str | None:
    if not curs:
        return None
    return (await session.execute(
        select(PracticeObjective.catalog_name)
        .where(PracticeObjective.catalog == curs)
        .order_by(PracticeObjective.order_index)
        .limit(1)
    )).scalar_one_or_none()


async def _are_raspunsuri(session: AsyncSession, project_id: uuid.UUID) -> bool:
    return (await session.execute(
        select(PracticeKnowledgeSubmission.id)
        .where(PracticeKnowledgeSubmission.project_id == project_id)
        .limit(1)
    )).first() is not None


def _fereastra_dupa(
    start: datetime | None, zile: int, sase: bool
) -> momente.Fereastra | None:
    return next(
        (f for f in momente.ferestrele(start, zile, sase) if f.moment == momente.DUPA), None
    )


async def setarile(
    session: AsyncSession, project_id: uuid.UUID, acum: datetime | None = None
) -> dict[str, Any]:
    acum = acum or _acum()
    setari = await _setarile(session, project_id)
    curs = setari.objective_catalog
    teste = (await session.execute(
        select(PracticeKnowledgeTest)
        .where(PracticeKnowledgeTest.course_key == curs)
        .order_by(PracticeKnowledgeTest.version)
    )).scalars().all() if curs else []
    folosit = await _testul_sau_nimic(session, project_id)
    start = setari.training_starts_at
    local = start.astimezone(momente.FUS) if start else None
    dupa = _fereastra_dupa(start, setari.training_days, setari.knowledge_test_six_weeks)
    return {
        "curs": curs,
        "curs_nume": await _numele_cursului(session, curs),
        "cursuri": await _cursurile(session),
        "teste": [
            {"id": t.id, "titlu": t.title, "versiune": t.version, "activ": t.is_active}
            for t in teste
        ],
        "test_id": setari.knowledge_test_id,
        "test_folosit": folosit.id if folosit else None,
        "data": local.date().isoformat() if local else None,
        "ora": local.strftime("%H:%M") if local else None,
        "zile": setari.training_days,
        "sase_saptamani": setari.knowledge_test_six_weeks,
        "are_raspunsuri": await _are_raspunsuri(session, project_id),
        "sase_blocat": dupa is not None and dupa.de_la is not None and acum >= dupa.de_la,
        "ferestre": [
            {
                "moment": f.moment,
                "de_la": f.de_la,
                "pana_la": f.pana_la,
                "de_la_local": _local(f.de_la) if f.de_la else None,
                "pana_la_local": se_inchide_la_local(f),
            }
            for f in momente.ferestrele(
                start, setari.training_days, setari.knowledge_test_six_weeks
            )
        ],
    }


def _ora(ora: str) -> time:
    try:
        h, m = ora.split(":")
        if len(h) != 2 or len(m) != 2:
            raise ValueError(ora)
        return time(int(h), int(m))
    except ValueError as e:
        raise DomainError("Ora nu e scrisă corect.", code="knowledge_start_invalid") from e


async def salveaza(
    session: AsyncSession,
    project_id: uuid.UUID,
    *,
    curs: str | None,
    test_id: uuid.UUID | None,
    data: date | None,
    ora: str | None,
    zile: int,
    sase_saptamani: bool,
    acum: datetime | None = None,
) -> dict[str, Any]:
    acum = acum or _acum()
    setari = await _setarile(session, project_id, blocheaza=True)

    # cursul: o singură dată; același curs trimis din nou trece
    curs_nou = setari.objective_catalog
    if curs is not None:
        if setari.objective_catalog is None:
            if curs not in {c["cheie"] for c in await _cursurile(session)}:
                raise DomainError(
                    f"Cursul „{curs}” nu există.", code="knowledge_course_not_found"
                )
            curs_nou = curs
        elif curs != setari.objective_catalog:
            raise DomainError(
                "Cursul trainingului s-a ales deja și nu se mai schimbă.",
                code="knowledge_course_locked",
            )

    # testul: numai dintre testele cursului
    test_nou = setari.knowledge_test_id
    if test_id is not None:
        if not curs_nou:
            raise DomainError(
                "Alege întâi cursul trainingului.", code="knowledge_test_without_course"
            )
        test = await session.get(PracticeKnowledgeTest, test_id)
        if test is None:
            raise DomainError("Testul nu există.", code="knowledge_test_not_found")
        if test.course_key != curs_nou:
            raise DomainError(
                "Testul ales e al altui curs.", code="knowledge_test_course_mismatch"
            )
        test_nou = test.id

    # data și ora, în ora României
    if (data is None) != (ora is None):
        raise DomainError(
            "Pune și data, și ora de început.", code="knowledge_start_incomplete"
        )
    start_nou = (
        datetime.combine(data, _ora(ora), momente.FUS).astimezone(UTC)
        if data is not None and ora is not None else None
    )
    if not momente.ZILE_MIN <= zile <= momente.ZILE_MAX:
        raise DomainError("Trainingul ține între 1 și 5 zile.", code="knowledge_days_invalid")

    # după primul test trimis: testul, data, ora și zilele nu se mai schimbă
    if await _are_raspunsuri(session, project_id) and (
        test_nou != setari.knowledge_test_id
        or start_nou != setari.training_starts_at
        or zile != setari.training_days
    ):
        raise DomainError(
            "Cineva a trimis deja testul. Testul, data și ora nu se mai pot schimba.",
            code="knowledge_test_locked",
        )

    # 6 săptămâni: numai până se deschide testul de la final
    if sase_saptamani != setari.knowledge_test_six_weeks:
        dupa = _fereastra_dupa(
            setari.training_starts_at, setari.training_days, setari.knowledge_test_six_weeks
        )
        if dupa is not None and dupa.de_la is not None and acum >= dupa.de_la:
            raise DomainError(
                "Testul de la 6 săptămâni se poate porni sau opri numai până se deschide "
                "testul de la final.",
                code="knowledge_six_weeks_locked",
            )

    setari.objective_catalog = curs_nou
    setari.knowledge_test_id = test_nou
    setari.training_starts_at = start_nou
    setari.training_days = zile
    setari.knowledge_test_six_weeks = sase_saptamani
    await session.flush()
    return await setarile(session, project_id, acum)
