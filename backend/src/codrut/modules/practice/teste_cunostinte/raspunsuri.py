"""Testul de cunoștințe, partea omului — plicul 282-A (C2-P2).

Omul își vede starea (ce test e deschis, ce a trimis, scorurile pe care are voie să le vadă),
primește întrebările fără barem, trimite testul o singură dată pe moment și, după ce s-a închis
ultima fereastră, vede răspunsurile corecte.

Hotărârile lui Andrei din 6 dec: [test-punctare] (1 punct numai pentru exact variantele corecte),
[test-scor-om] (scorul „după” imediat; cel de la început NUMAI împreună cu cel de la final,
CI-282-6; răspunsurile corecte după ultima fereastră). [282-o-corecta] (chatul aplicației, 8 dec):
la testele unde fiecare întrebare are un singur răspuns corect, omul bifează o singură variantă.

Nimic de aici nu ajunge la model, la notele Cody, la puncte sau la serie.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from codrut.core.errors import DomainError
from codrut.modules.companies.models import ProjectMembership
from codrut.modules.identity.schemas import SessionPrincipal
from codrut.modules.practice.acord import profilul_in_proiect
from codrut.modules.practice.models import (
    PracticeKnowledgeAnswer,
    PracticeKnowledgeOption,
    PracticeKnowledgeQuestion,
    PracticeKnowledgeSubmission,
    PracticeKnowledgeTest,
    PracticeProgramSettings,
)
from codrut.modules.practice.teste_cunostinte import momente
from codrut.modules.practice.teste_cunostinte.proiect import testul_proiectului

MOMENTE = (momente.INAINTE, momente.DUPA, momente.SASE_SAPTAMANI)
LITERE = ("a", "b", "c", "d")
# cine a trimis testul „înainte” își vede scorul de acolo numai lângă unul de la final (CI-282-6)
MOMENTE_DE_FINAL = (momente.DUPA, momente.SASE_SAPTAMANI)
_UN_MINUT = timedelta(minutes=1)


def _acum() -> datetime:
    return datetime.now(UTC)


def _local(x: datetime) -> str:
    """Ora României, ca șir „YYYY-MM-DDTHH:MM” (ecranul nu mai socotește fusuri)."""
    return x.astimezone(momente.FUS).strftime("%Y-%m-%dT%H:%M")


def se_inchide_la_local(f: momente.Fereastra) -> str:
    """Ce scrie pe ecran: „înainte” la ora exactă de început; celelalte la 23:59 (CI-282-5)."""
    if f.moment == momente.INAINTE:
        return _local(f.pana_la)
    return _local(f.pana_la - _UN_MINUT)


def punctaj(bifate: str, corecte: str) -> int:
    """[test-punctare]: 1 dacă literele bifate sunt exact cele corecte, altfel 0."""
    return 1 if sorted(bifate) == sorted(corecte) else 0


async def _intrebarile_testului(
    session: AsyncSession, test_id: uuid.UUID
) -> list[tuple[PracticeKnowledgeQuestion, list[PracticeKnowledgeOption]]]:
    intrebari = (await session.execute(
        select(PracticeKnowledgeQuestion)
        .where(PracticeKnowledgeQuestion.test_id == test_id)
        .order_by(PracticeKnowledgeQuestion.order_index)
    )).scalars().all()
    variante = (await session.execute(
        select(PracticeKnowledgeOption)
        .where(PracticeKnowledgeOption.question_id.in_([q.id for q in intrebari]))
        .order_by(PracticeKnowledgeOption.letter)
    )).scalars().all() if intrebari else []
    pe_intrebare: dict[uuid.UUID, list[PracticeKnowledgeOption]] = {q.id: [] for q in intrebari}
    for v in variante:
        pe_intrebare[v.question_id].append(v)
    return [(q, pe_intrebare[q.id]) for q in intrebari]


async def cel_mult_bife(session: AsyncSession, test: PracticeKnowledgeTest) -> int:
    """2 dacă testul are măcar o întrebare cu 2 variante corecte, altfel 1 ([282-o-corecta]).

    Nu spune nimic despre o întrebare anume: e o proprietate a întregului test.
    """
    cu_doua = (await session.execute(
        select(func.count()).select_from(
            select(PracticeKnowledgeOption.question_id)
            .join(
                PracticeKnowledgeQuestion,
                PracticeKnowledgeQuestion.id == PracticeKnowledgeOption.question_id,
            )
            .where(
                PracticeKnowledgeQuestion.test_id == test.id,
                PracticeKnowledgeOption.is_correct.is_(True),
            )
            .group_by(PracticeKnowledgeOption.question_id)
            .having(func.count() > 1)
            .subquery()
        )
    )).scalar_one()
    return 2 if cu_doua else 1


async def _omul(session: AsyncSession, principal: SessionPrincipal, project_id: uuid.UUID):
    """Profilul omului, numai dacă e membru activ al proiectului (hotărârea 5, CI-282-8 a)."""
    profil = await profilul_in_proiect(session, principal, project_id)
    membru = (await session.execute(
        select(ProjectMembership.id).where(
            ProjectMembership.project_id == project_id,
            ProjectMembership.participant_profile_id == profil.id,
            ProjectMembership.active.is_(True),
        )
    )).scalar_one_or_none()
    if membru is None:
        raise DomainError("Nu faci parte din acest proiect.", code="participant_not_found")
    return profil


async def _setarile(
    session: AsyncSession, project_id: uuid.UUID, *, blocheaza: bool = False
) -> PracticeProgramSettings | None:
    cerere = select(PracticeProgramSettings).where(
        PracticeProgramSettings.project_id == project_id
    )
    if blocheaza:
        cerere = cerere.with_for_update()
    return (await session.execute(cerere)).scalar_one_or_none()


async def _testul_sau_nimic(
    session: AsyncSession, project_id: uuid.UUID
) -> PracticeKnowledgeTest | None:
    """`testul_proiectului`; o legătură greșită (alt curs, fără curs) = niciun test pe ecran."""
    try:
        return await testul_proiectului(session, project_id)
    except DomainError as e:
        if e.code in ("knowledge_test_course_mismatch", "knowledge_test_without_course"):
            return None
        raise


def _ferestrele(setari: PracticeProgramSettings | None) -> list[momente.Fereastra]:
    if setari is None:
        return []
    return momente.ferestrele(
        setari.training_starts_at, setari.training_days, setari.knowledge_test_six_weeks
    )


def _deschisa(ferestre: list[momente.Fereastra], acum: datetime) -> momente.Fereastra | None:
    for f in ferestre:
        if (f.de_la is None or f.de_la <= acum) and acum < f.pana_la:
            return f
    return None


async def _trimiterile(
    session: AsyncSession, project_id: uuid.UUID, profil_id: uuid.UUID
) -> dict[str, PracticeKnowledgeSubmission]:
    randuri = (await session.execute(
        select(PracticeKnowledgeSubmission).where(
            PracticeKnowledgeSubmission.project_id == project_id,
            PracticeKnowledgeSubmission.participant_profile_id == profil_id,
        )
    )).scalars().all()
    return {r.moment: r for r in randuri}


def _scorurile_vizibile(trimise: dict[str, PracticeKnowledgeSubmission]) -> list[dict]:
    """După „înainte”: nimic. „După” și „6 săptămâni”: imediat. „Înainte”: numai lângă ele."""
    are_final = any(m in trimise for m in MOMENTE_DE_FINAL)
    return [
        {"moment": m, "x": trimise[m].score, "n": trimise[m].question_count}
        for m in MOMENTE
        if m in trimise and (m in MOMENTE_DE_FINAL or are_final)
    ]


async def starea_mea(
    session: AsyncSession,
    principal: SessionPrincipal,
    project_id: uuid.UUID,
    acum: datetime | None = None,
) -> dict[str, Any]:
    acum = acum or _acum()
    profil = await _omul(session, principal, project_id)
    setari = await _setarile(session, project_id)
    test = await _testul_sau_nimic(session, project_id)
    gol: dict[str, Any] = {
        "test": None, "deschis": None, "trimis": [], "urmatorul": None, "scoruri": [],
        "corectura_de_la_local": None, "corectura_deschisa": False,
    }
    if test is None:
        return gol
    trimise = await _trimiterile(session, project_id, profil.id)
    ferestre = _ferestrele(setari)
    deschisa = _deschisa(ferestre, acum)
    urmatoarea = next((f for f in ferestre if f.de_la is not None and f.de_la > acum), None)
    ultima = ferestre[-1] if ferestre else None
    return {
        "test": {
            "titlu": test.title,
            "n": test.question_count,
            "cel_mult_bife": await cel_mult_bife(session, test),
        },
        "deschis": None if deschisa is None else {
            "moment": deschisa.moment,
            "se_inchide_la": deschisa.pana_la,
            "se_inchide_la_local": se_inchide_la_local(deschisa),
        },
        "trimis": [
            {"moment": m, "trimis_la": trimise[m].submitted_at} for m in MOMENTE if m in trimise
        ],
        "urmatorul": None if urmatoarea is None else {
            "moment": urmatoarea.moment,
            "se_deschide_la": urmatoarea.de_la,
            "se_deschide_la_local": _local(urmatoarea.de_la),
        },
        "scoruri": _scorurile_vizibile(trimise),
        "corectura_de_la_local": None if ultima is None else _local(ultima.pana_la - _UN_MINUT),
        "corectura_deschisa": ultima is not None and acum >= ultima.pana_la,
    }


async def _momentul_de_azi(
    session: AsyncSession,
    project_id: uuid.UUID,
    profil_id: uuid.UUID,
    setari: PracticeProgramSettings | None,
    acum: datetime,
) -> str:
    deschisa = _deschisa(_ferestrele(setari), acum)
    if deschisa is None:
        raise DomainError("Testul nu e deschis acum.", code="knowledge_test_closed")
    trimis = (await session.execute(
        select(PracticeKnowledgeSubmission.id).where(
            PracticeKnowledgeSubmission.project_id == project_id,
            PracticeKnowledgeSubmission.participant_profile_id == profil_id,
            PracticeKnowledgeSubmission.moment == deschisa.moment,
        )
    )).scalar_one_or_none()
    if trimis is not None:
        raise DomainError("Ai trimis deja acest test.", code="knowledge_test_already_sent")
    return deschisa.moment


async def intrebarile(
    session: AsyncSession,
    principal: SessionPrincipal,
    project_id: uuid.UUID,
    acum: datetime | None = None,
) -> dict[str, Any]:
    """Întrebările momentului deschis, FĂRĂ barem și fără explicații."""
    acum = acum or _acum()
    profil = await _omul(session, principal, project_id)
    setari = await _setarile(session, project_id)
    moment = await _momentul_de_azi(session, project_id, profil.id, setari, acum)
    test = await testul_proiectului(session, project_id)
    if test is None:
        raise DomainError("Proiectul nu are un test de cunoștințe.", code="knowledge_test_missing")
    return {
        "moment": moment,
        "cel_mult_bife": await cel_mult_bife(session, test),
        "intrebari": [
            {
                "nr": q.order_index,
                "text": q.text,
                "variante": [{"litera": v.letter, "text": v.text} for v in variante],
            }
            for q, variante in await _intrebarile_testului(session, test.id)
        ],
    }


def _literele(raspunsuri: Any, intrebari: dict[int, set[str]], maxim: int) -> dict[int, str]:
    """Forma răspunsurilor (§A4.1 pct. 3). Întoarce {nr: litere în ordine alfabetică}."""
    def gresit() -> DomainError:
        return DomainError(
            "Răspunsurile nu au forma cerută. Răspunde la fiecare întrebare o singură dată.",
            code="knowledge_test_bad_answers",
        )

    if not isinstance(raspunsuri, list) or len(raspunsuri) != len(intrebari):
        raise gresit()
    rez: dict[int, str] = {}
    for r in raspunsuri:
        nr = r.get("nr") if isinstance(r, dict) else None
        litere = r.get("litere") if isinstance(r, dict) else None
        if type(nr) is not int or nr not in intrebari or nr in rez:
            raise gresit()
        if not isinstance(litere, list) or not 1 <= len(litere) <= maxim:
            raise gresit()
        if any(not isinstance(x, str) for x in litere) or len(set(litere)) != len(litere):
            raise gresit()
        if any(x not in intrebari[nr] for x in litere):
            raise gresit()
        rez[nr] = "".join(sorted(litere))
    return rez


async def trimite(
    session: AsyncSession,
    principal: SessionPrincipal,
    project_id: uuid.UUID,
    moment: str,
    raspunsuri: Any,
    acum: datetime | None = None,
) -> dict[str, Any]:
    acum = acum or _acum()
    profil = await _omul(session, principal, project_id)
    setari = await _setarile(session, project_id, blocheaza=True)
    deschisa = _deschisa(_ferestrele(setari), acum)
    if deschisa is None:
        raise DomainError("Testul nu e deschis acum.", code="knowledge_test_closed")
    if deschisa.moment != moment:
        raise DomainError("Acum e deschis alt test.", code="knowledge_test_wrong_moment")
    await _momentul_de_azi(session, project_id, profil.id, setari, acum)
    test = await testul_proiectului(session, project_id)
    if test is None:
        raise DomainError("Proiectul nu are un test de cunoștințe.", code="knowledge_test_missing")
    perechi = await _intrebarile_testului(session, test.id)
    pe_nr = {q.order_index: (q, variante) for q, variante in perechi}
    alese = _literele(
        raspunsuri,
        {nr: {v.letter for v in variante} for nr, (_, variante) in pe_nr.items()},
        await cel_mult_bife(session, test),
    )
    if setari is not None and setari.knowledge_test_id is None:
        setari.knowledge_test_id = test.id  # versiunea se fixează la primul test trimis
    puncte = {
        nr: punctaj(alese[nr], "".join(v.letter for v in variante if v.is_correct))
        for nr, (_, variante) in pe_nr.items()
    }
    trimitere = PracticeKnowledgeSubmission(
        project_id=project_id,
        participant_profile_id=profil.id,
        test_id=test.id,
        moment=moment,
        question_count=len(pe_nr),
        score=sum(puncte.values()),
        submitted_at=acum,
    )
    session.add(trimitere)
    try:
        await session.flush()
        session.add_all([
            PracticeKnowledgeAnswer(
                submission_id=trimitere.id,
                question_id=q.id,
                letters=alese[nr],
                is_correct=bool(puncte[nr]),
            )
            for nr, (q, _) in pe_nr.items()
        ])
        await session.flush()
    except IntegrityError as e:
        await session.rollback()
        if "uq_practice_knowledge_submissions_once" in str(e.orig):
            raise DomainError(
                "Ai trimis deja acest test.", code="knowledge_test_already_sent"
            ) from e
        raise
    return await starea_mea(session, principal, project_id, acum)


async def corectura_mea(
    session: AsyncSession,
    principal: SessionPrincipal,
    project_id: uuid.UUID,
    acum: datetime | None = None,
) -> dict[str, Any]:
    """Răspunsurile corecte, după închiderea ultimei ferestre pornite pe proiect."""
    acum = acum or _acum()
    profil = await _omul(session, principal, project_id)
    setari = await _setarile(session, project_id)
    ferestre = _ferestrele(setari)
    if not ferestre or acum < ferestre[-1].pana_la:
        raise DomainError(
            "Răspunsurile corecte se văd după ce se închide ultimul test.",
            code="knowledge_test_answers_not_yet",
        )
    test = await testul_proiectului(session, project_id)
    if test is None:
        raise DomainError("Proiectul nu are un test de cunoștințe.", code="knowledge_test_missing")
    trimise = await _trimiterile(session, project_id, profil.id)
    finale = [trimise[m] for m in MOMENTE_DE_FINAL if m in trimise]
    a_lui = (
        max(finale, key=lambda t: t.submitted_at) if finale else trimise.get(momente.INAINTE)
    )
    bifate: dict[uuid.UUID, str] = {}
    if a_lui is not None:
        bifate = dict((await session.execute(
            select(PracticeKnowledgeAnswer.question_id, PracticeKnowledgeAnswer.letters).where(
                PracticeKnowledgeAnswer.submission_id == a_lui.id
            )
        )).all())
    return {
        "intrebari": [
            {
                "nr": q.order_index,
                "text": q.text,
                "explicatie": q.explanation,
                "variante": [
                    {"litera": v.letter, "text": v.text, "corecta": v.is_correct}
                    for v in variante
                ],
                "bifate": bifate.get(q.id),
            }
            for q, variante in await _intrebarile_testului(session, test.id)
        ],
    }
