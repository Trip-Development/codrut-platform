"""Testul de cunoștințe, partea trainerului: cine l-a trimis și cu ce scor — plicul 282-B (C2-P3).

Pentru fiecare om din proiect: scorul pe fiecare moment („înainte”, „după”, „la 6 săptămâni”),
numai ca id de profil (numele le are deja ecranul trainerului). Pe grup: câți au trimis din câți
și media lor, cu o zecimală (hotărârea 10). Conturile de test apar la oameni, dar nu intră în grup
(nici în „trimis”, nici în „din”, nici în medie), ca în Cameră și în Evoluție (plicurile 173, 180).

Un singur scor pe om, fără competențe. Nimic de aici nu ajunge la model, la notele Cody
sau în jurnal.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from codrut.core.errors import DomainError
from codrut.modules.companies.models import ParticipantProfile, ProjectMembership
from codrut.modules.practice.conturi_test import fara_conturile_de_test
from codrut.modules.practice.models import PracticeKnowledgeSubmission, PracticeProgramSettings
from codrut.modules.practice.teste_cunostinte import momente
from codrut.modules.practice.teste_cunostinte.proiect import testul_proiectului

MOMENTE = (momente.INAINTE, momente.DUPA, momente.SASE_SAPTAMANI)


async def _testul_sau_nimic(session: AsyncSession, project_id: uuid.UUID):
    """Ca pe ecranul omului: o legătură greșită (alt curs, fără curs) = niciun test."""
    try:
        return await testul_proiectului(session, project_id)
    except DomainError as e:
        if e.code in ("knowledge_test_course_mismatch", "knowledge_test_without_course"):
            return None
        raise


def _scorul(trimitere: PracticeKnowledgeSubmission | None) -> dict[str, Any] | None:
    if trimitere is None:
        return None
    return {
        "x": trimitere.score, "n": trimitere.question_count, "trimis_la": trimitere.submitted_at
    }


async def rezultatele_proiectului(
    session: AsyncSession, project_id: uuid.UUID, acum: datetime | None = None
) -> dict[str, Any]:
    """Scorurile testului de cunoștințe pe proiect, pentru trainer.

    `grup` are un rând pe fiecare moment pornit în setări (fereastra lui există), oricând s-ar
    cere; `acum` e primit ca la celelalte servicii ale testului, dar socoteala nu depinde de oră.
    """
    del acum  # rezultatele nu depind de oră; parametrul ține forma serviciilor testului
    setari = (await session.execute(
        select(PracticeProgramSettings).where(PracticeProgramSettings.project_id == project_id)
    )).scalar_one_or_none()
    test = await _testul_sau_nimic(session, project_id)

    randuri = (await session.execute(
        select(ParticipantProfile, ProjectMembership)
        .join(
            ProjectMembership,
            ProjectMembership.participant_profile_id == ParticipantProfile.id,
        )
        .where(ProjectMembership.project_id == project_id)
    )).all()
    fara_test, _ = await fara_conturile_de_test(session, list(randuri))
    in_grup = {profil.id for profil, _ in fara_test}
    profiluri = sorted({profil.id for profil, _ in randuri}, key=str)

    trimiteri = (await session.execute(
        select(PracticeKnowledgeSubmission).where(
            PracticeKnowledgeSubmission.project_id == project_id,
            PracticeKnowledgeSubmission.participant_profile_id.in_(profiluri),
        )
    )).scalars().all() if profiluri else []
    pe_om: dict[uuid.UUID, dict[str, PracticeKnowledgeSubmission]] = {p: {} for p in profiluri}
    for t in trimiteri:
        pe_om[t.participant_profile_id][t.moment] = t

    oameni = [
        {
            "participant_profile_id": p,
            "inainte": _scorul(pe_om[p].get(momente.INAINTE)),
            "dupa": _scorul(pe_om[p].get(momente.DUPA)),
            "sase_saptamani": _scorul(pe_om[p].get(momente.SASE_SAPTAMANI)),
        }
        for p in profiluri
    ]

    ferestre = [] if setari is None else momente.ferestrele(
        setari.training_starts_at, setari.training_days, setari.knowledge_test_six_weeks
    )
    n_testului = test.question_count if test is not None else max(
        (t.question_count for t in trimiteri), default=0
    )
    grup = []
    for f in ferestre:
        scoruri = [
            pe_om[p][f.moment].score for p in in_grup if f.moment in pe_om.get(p, {})
        ]
        grup.append({
            "moment": f.moment,
            "trimis": len(scoruri),
            "din": len(in_grup),
            "media": round(sum(scoruri) / len(scoruri), 1) if scoruri else None,
            "n": n_testului,
        })

    return {
        "are_ora": bool(ferestre),
        "test": None if test is None else {"titlu": test.title, "versiune": test.version},
        "oameni": oameni,
        "grup": grup,
    }
