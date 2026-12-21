from __future__ import annotations

import asyncio
import json
import logging
import re
from contextlib import suppress
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile, status
from fastapi.responses import StreamingResponse
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from codrut.api.dependencies import current_principal, db_session
from codrut.core.config import Settings, get_settings
from codrut.core.errors import DomainError
from codrut.modules.companies.access import require_project_trainer
from codrut.modules.companies.models import ParticipantProfile
from codrut.modules.companies.policies import require_trainer_principal
from codrut.modules.identity.models import UserRole
from codrut.modules.identity.schemas import SessionPrincipal
from codrut.modules.practice.acord import da_acordul, starea_acordului
from codrut.modules.practice.dashboard_service import PracticeDashboardService
from codrut.modules.practice.evolution_service import PracticeEvolutionService
from codrut.modules.practice.generation_provider import build_generation_provider
from codrut.modules.practice.models import SessionKind
from codrut.modules.practice.notificare_zilnica import (
    aboneaza,
    descrierea,
    opreste,
    starea,
)
from codrut.modules.practice.objective_service import (
    alege,
    alegerea_mea,
    lista_obiectivelor,
)
from codrut.modules.practice.person_service import PracticePersonService
from codrut.modules.practice.replica_zilei import starea_zilei, trimite_replica
from codrut.modules.practice.room_service import (
    PracticeInvitationsService,
    PracticeRoomService,
)
from codrut.modules.practice.schemas import (
    PointsEarnedItem,
    PracticeConsentRequest,
    PracticeConsentResponse,
    PracticeDailyReminderEndpointRequest,
    PracticeDailyReminderInfoResponse,
    PracticeDailyReminderSetRequest,
    PracticeDailyReminderStateResponse,
    PracticeDailyReplyRequest,
    PracticeDailyReplyResponse,
    PracticeDashboardResponse,
    PracticeEvolutionResponse,
    PracticeKnowledgeQuestionsResponse,
    PracticeKnowledgeResultsResponse,
    PracticeKnowledgeReviewResponse,
    PracticeKnowledgeSettingsRequest,
    PracticeKnowledgeSettingsResponse,
    PracticeKnowledgeStateResponse,
    PracticeKnowledgeSubmitRequest,
    PracticeObjectiveChoiceResponse,
    PracticeObjectiveChooseRequest,
    PracticeObjectivesResponse,
    PracticePersonResponse,
    PracticeRoomResponse,
    PracticeSessionCreateRequest,
    PracticeSessionDetailResponse,
    PracticeSessionEndRequest,
    PracticeSessionEndResponse,
    PracticeSessionResponse,
    PracticeSetupRequest,
    PracticeSetupResponse,
    PracticeStareSummaryResponse,
    PracticeThemeItem,
    PracticeTranscribeResponse,
    PracticeTurnCreateRequest,
    PracticeTurnSubmitResponse,
    TrainerNoteCreateRequest,
    TrainerNoteItem,
    TrainingInvitationItem,
    TrainingInvitationSendItem,
    TrainingInvitationSendRequest,
)
from codrut.modules.practice.service import _NOTE_IN_LUCRU, PracticeSessionService
from codrut.modules.practice.setup_service import PracticeSetupService
from codrut.modules.practice.teste_cunostinte import raspunsuri
from codrut.modules.practice.teste_cunostinte import rezultate as rezultatele_testului
from codrut.modules.practice.teste_cunostinte import setari as setari_testului
from codrut.modules.practice.text_treptat import eveniment
from codrut.modules.practice.voce import cu_vocea, cu_vocea_zilei  # plicul 278-A

logger = logging.getLogger(__name__)
router = APIRouter()


async def _raspuns_de_pornire(
    session: AsyncSession, practice_session, prima_replica
) -> PracticeSessionResponse:
    """Raspunsul la pornirea unei sesiuni, cu replica de deschidere a lui Codrut.

    `first_turn` exista in schema de la inceput si era mereu `null` — nimeni nu-l umplea
    si nimeni nu-l citea. Ramane `null` cand modelul n-a raspuns: sesiunea e deschisa,
    iar ecranul arata starea goala.
    """
    raspuns = PracticeSessionResponse.model_validate(practice_session)
    if prima_replica is not None:
        raspuns.first_turn = cu_vocea(prima_replica)
    # Omul isi vede codul pe ecranul de exersare — plicul 138.
    profil = await session.get(ParticipantProfile, practice_session.participant_profile_id)
    raspuns.cody_alias = profil.cody_alias if profil is not None else None
    # Plicul 312: comutatorul aprins ȘI jocul de rol (CI-312-2).
    raspuns.text_treptat = bool(
        get_settings().practice_text_treptat_enabled
        and practice_session.kind == SessionKind.roleplay
    )
    return raspuns


@router.post(
    "/sessions",
    response_model=PracticeSessionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def start_practice_session(
    payload: PracticeSessionCreateRequest,
    principal: Annotated[SessionPrincipal, Depends(current_principal)],
    session: Annotated[AsyncSession, Depends(db_session)],
) -> PracticeSessionResponse:
    """Start a new practice session for an authenticated participant."""
    service = PracticeSessionService(session=session)
    practice_session, prima_replica = await service.start_session(
        principal=principal,
        project_id=payload.project_id,
        kind=payload.kind,
        scenario_id=payload.scenario_id,
        pe_obiectiv=payload.pe_obiectiv,
    )
    await session.commit()
    return await _raspuns_de_pornire(session, practice_session, prima_replica)


@router.post(
    "/trainer/sessions",
    response_model=PracticeSessionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def start_trainer_practice_session(
    payload: PracticeSessionCreateRequest,
    principal: Annotated[SessionPrincipal, Depends(current_principal)],
    session: Annotated[AsyncSession, Depends(db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PracticeSessionResponse:
    """Start a practice session directly for a trainer (only when enabled)."""
    if not settings.practice_trainer_direct_entry:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Not Found",
        )

    if not principal.can_access_workspace(UserRole.trainer):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Not Found",
        )
    await require_project_trainer(session, principal, payload.project_id)
    # Plicul 244: trainerul nu are obiectiv.
    if payload.pe_obiectiv:
        raise DomainError(
            "Pe obiectiv exersează numai participantul.",
            code="obiectiv_numai_pentru_participant",
        )

    service = PracticeSessionService(session=session, settings=settings)
    practice_session, prima_replica = await service.start_trainer_session(
        principal=principal,
        project_id=payload.project_id,
        kind=payload.kind,
        scenario_id=payload.scenario_id,
    )
    await session.commit()
    return await _raspuns_de_pornire(session, practice_session, prima_replica)


@router.post(
    "/sessions/{session_id}/turns",
    response_model=PracticeTurnSubmitResponse,
)
async def submit_practice_turn(
    session_id: UUID,
    payload: PracticeTurnCreateRequest,
    principal: Annotated[SessionPrincipal, Depends(current_principal)],
    session: Annotated[AsyncSession, Depends(db_session)],
) -> PracticeTurnSubmitResponse:
    """Submit a participant turn, trigger actor generation, and return turn results."""
    service = PracticeSessionService(session=session)
    p_turn, actor_turn, session_state = await service.submit_turn(
        principal=principal,
        session_id=session_id,
        text=payload.text,
    )
    return PracticeTurnSubmitResponse(
        participant_turn=cu_vocea(p_turn),
        actor_turn=cu_vocea(actor_turn) if actor_turn else None,
        session_state=session_state,
    )


# ---- textul care apare treptat (plicul 312) ----
# Ruta veche rămâne neatinsă. Comutatorul oprit: 404 înainte de orice scriere. Aprins: replica
# se lucrează într-o sarcină, cu sesiunea ei de bază (ca nota din fundal, plicul 247); dacă se
# termină înainte de prima bucată, răspunsul e exact cel al rutei vechi.
_SFARSIT = object()


def _retine_eroarea(sarcina: asyncio.Task) -> None:
    if not sarcina.cancelled():
        sarcina.exception()


# Plicul 320: o tură retrimisă după o rețea ruptă nu se salvează de două ori. Ecranul trimite
# antetul `X-Cody-Tura`; rândurile unei ture reușite se țin minte în Redis. Fără antet, cu unul
# nevalid sau cu Redis-ul căzut: drumul de dinainte.
_TURA_TINUTA_S = 900
_CHEIA_TUREI = re.compile(r"[A-Za-z0-9-]{16,64}")


def _adresa_turei(request: Request, session_id: UUID) -> str | None:
    cheie = request.headers.get("X-Cody-Tura") or ""
    if not _CHEIA_TUREI.fullmatch(cheie):
        return None
    return f"codrut:practice:tura:{session_id}:{cheie}"


async def _in_redis(operatie):
    """O singură operație, cel mult două secunde; orice cădere = drumul de dinainte."""
    redis = None
    try:
        redis = Redis.from_url(get_settings().redis_url, decode_responses=True)
        return await asyncio.wait_for(operatie(redis), 2)
    except Exception as exc:
        logger.warning("practice_tura_cheie_nefolosita motiv=%s", type(exc).__name__)
        return None
    finally:
        if redis is not None:
            with suppress(Exception):
                await redis.aclose()


async def _tine_minte_tura(adresa: str, raspuns: PracticeTurnSubmitResponse) -> None:
    actor = raspuns.actor_turn
    valoare = json.dumps(
        {"p": str(raspuns.participant_turn.id), "a": str(actor.id) if actor else None}
    )
    await _in_redis(lambda redis: redis.set(adresa, valoare, ex=_TURA_TINUTA_S))


async def _tura_salvata(
    adresa: str, principal: SessionPrincipal, session_id: UUID, text: str
) -> PracticeTurnSubmitResponse | None:
    """Tura deja salvată cu această cheie, sau None. Dreptul omului se verifică la citire."""

    async def citeste(redis):
        valoare = await redis.get(adresa)
        return json.loads(valoare) if valoare else None

    tinuta = await _in_redis(citeste)
    if tinuta is None:
        return None
    from codrut.core.database import SessionLocal

    async with SessionLocal() as sesiune_db:
        sesiune, replici = await PracticeSessionService(session=sesiune_db).get_session_history(
            principal=principal,
            session_id=session_id,
        )
        dupa_id = {str(replica.id): replica for replica in replici}
        omul = dupa_id.get(tinuta["p"])
        actor = dupa_id.get(tinuta["a"]) if tinuta["a"] else None
        if omul is None or omul.text != text or (tinuta["a"] and actor is None):
            return None
        logger.info("practice_tura_repetata sesiune=%s", session_id)
        return PracticeTurnSubmitResponse(
            participant_turn=cu_vocea(omul),
            actor_turn=cu_vocea(actor) if actor else None,
            session_state=sesiune.state,
        )


@router.post(
    "/sessions/{session_id}/turns/treptat",
    response_model=PracticeTurnSubmitResponse,
    responses={200: {"content": {"text/event-stream": {}}}},
)
async def submit_practice_turn_treptat(
    session_id: UUID,
    payload: PracticeTurnCreateRequest,
    request: Request,
    principal: Annotated[SessionPrincipal, Depends(current_principal)],
):
    """Ca ruta veche, dar răspunsul personajului vine pe bucăți (SSE) — plicul 312."""
    if not get_settings().practice_text_treptat_enabled:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "text_treptat_oprit", "message": "Text treptat is disabled."},
        )
    adresa = _adresa_turei(request, session_id)
    if adresa is not None:
        salvata = await _tura_salvata(adresa, principal, session_id, payload.text)
        if salvata is not None:
            return salvata
    from codrut.core.database import SessionLocal

    coada: asyncio.Queue = asyncio.Queue()

    async def la_bucata(text: str) -> None:
        coada.put_nowait(text)

    async def lucreaza() -> PracticeTurnSubmitResponse:
        try:
            async with SessionLocal() as sesiune_db:
                service = PracticeSessionService(session=sesiune_db)
                p_turn, actor_turn, session_state = await service.submit_turn(
                    principal=principal,
                    session_id=session_id,
                    text=payload.text,
                    la_bucata=la_bucata,
                )
                raspuns = PracticeTurnSubmitResponse(
                    participant_turn=cu_vocea(p_turn),
                    actor_turn=cu_vocea(actor_turn) if actor_turn else None,
                    session_state=session_state,
                )
                if adresa is not None:
                    await _tine_minte_tura(adresa, raspuns)
                return raspuns
        finally:
            coada.put_nowait(_SFARSIT)

    sarcina = asyncio.create_task(lucreaza())
    # Omul poate închide pagina la jumătate: sarcina nu se anulează, replica se salvează.
    _NOTE_IN_LUCRU.add(sarcina)
    sarcina.add_done_callback(_NOTE_IN_LUCRU.discard)
    sarcina.add_done_callback(_retine_eroarea)

    prima = await coada.get()
    if prima is _SFARSIT:
        return await sarcina

    async def flux():
        yield eveniment("bucata", {"t": prima})
        while (bucata := await coada.get()) is not _SFARSIT:
            yield eveniment("bucata", {"t": bucata})
        try:
            raspuns = await sarcina
        except Exception as exc:
            cod = getattr(exc, "code", None)
            cod = cod if isinstance(cod, str) else "eroare_interna"
            yield eveniment("eroare", {"error": {"code": cod}})
            return
        yield eveniment("gata", raspuns.model_dump_json())

    return StreamingResponse(
        flux(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get(
    "/sessions/{session_id}",
    response_model=PracticeSessionDetailResponse,
)
async def get_practice_session_history(
    session_id: UUID,
    principal: Annotated[SessionPrincipal, Depends(current_principal)],
    session: Annotated[AsyncSession, Depends(db_session)],
) -> PracticeSessionDetailResponse:
    """Retrieve practice session details and its ordered conversation history."""
    service = PracticeSessionService(session=session)
    session_obj, turns = await service.get_session_history(
        principal=principal,
        session_id=session_id,
    )
    return PracticeSessionDetailResponse(
        session=PracticeSessionResponse.model_validate(session_obj),
        turns=[cu_vocea(t) for t in turns],
    )


@router.post(
    "/sessions/{session_id}/end",
    response_model=PracticeSessionEndResponse,
)
async def end_practice_session(
    session_id: UUID,
    payload: PracticeSessionEndRequest,
    principal: Annotated[SessionPrincipal, Depends(current_principal)],
    session: Annotated[AsyncSession, Depends(db_session)],
) -> PracticeSessionEndResponse:
    """Explicitly end a practice session, generate summary, and record outcome."""
    service = PracticeSessionService(session=session)
    session_obj, summary = await service.end_session(
        principal=principal,
        session_id=session_id,
        outcome_kind=payload.outcome_kind,
        note=payload.note,
    )
    await session.commit()
    # Plicul 177: „+N puncte la …”. Închiderea nu are voie să pice din cauza anunțului.
    try:
        puncte = await PracticeDashboardService(session).puncte_castigate_in_sedinta(
            principal, session_id
        )
    except Exception:
        logger.warning("practice_puncte_la_inchidere_esuat sesiune=%s", session_id, exc_info=True)
        puncte = []
    return PracticeSessionEndResponse(
        session=PracticeSessionResponse.model_validate(session_obj),
        summary=summary,
        points_earned=[PointsEarnedItem(**p) for p in puncte],
    )


@router.get(
    "/stare-summary",
    response_model=PracticeStareSummaryResponse,
)
async def get_stare_summary(
    session: Annotated[AsyncSession, Depends(db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PracticeStareSummaryResponse:
    """Get system health and Cody prompt/stat summary for the /stare page."""
    service = PracticeSessionService(session=session, settings=settings)
    data = await service.get_stare_summary()
    return PracticeStareSummaryResponse(**data)


@router.post(
    "/transcribe",
    response_model=PracticeTranscribeResponse,
)
async def transcribe_practice_audio(
    file: Annotated[UploadFile, File(...)],
    principal: Annotated[SessionPrincipal, Depends(current_principal)],
    session: Annotated[AsyncSession, Depends(db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PracticeTranscribeResponse:
    """Transcribe an audio recording into text with Vertex AI Gemini."""
    audio_bytes = await file.read()
    if not audio_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Fisierul audio este gol.",
        )
    service = PracticeSessionService(session=session, settings=settings)
    text, cost_usd = await service.transcribe(
        audio_bytes=audio_bytes,
        mime_type=file.content_type or "audio/webm",
    )
    return PracticeTranscribeResponse(
        text=text,
        estimated_usd=float(round(cost_usd, 6)),
    )


@router.get(
    "/dashboard",
    response_model=PracticeDashboardResponse,
)
@router.get(
    "/participant/dashboard",
    response_model=PracticeDashboardResponse,
)
async def get_participant_practice_dashboard(
    principal: Annotated[SessionPrincipal, Depends(current_principal)],
    session: Annotated[AsyncSession, Depends(db_session)],
    project_id: UUID | None = None,
) -> PracticeDashboardResponse:
    """Get participant practice stats, XP, streak, and competency evidence levels."""
    dashboard_service = PracticeDashboardService(session=session)
    data = await dashboard_service.get_participant_dashboard_data(
        principal=principal,
        project_id=project_id,
    )
    return PracticeDashboardResponse(**data)




# ---- acordul la prima intrare (plicul 139) ----
# Ecranul citeste textul de aici si trimite amprenta textului pe care l-a vazut omul. Refuzul
# adevarat e la pornirea sedintei (`acord_lipsa`), nu pe ecran.


@router.get(
    "/projects/{project_id}/conversatia-neincheiata",
    response_model=PracticeSessionDetailResponse | None,
)
async def get_conversatia_neincheiata(
    project_id: UUID,
    principal: Annotated[SessionPrincipal, Depends(current_principal)],
    session: Annotated[AsyncSession, Depends(db_session)],
) -> PracticeSessionDetailResponse | None:
    """Conversația neîncheiată a omului pe proiect, sau `null` — plicul 209. Numai citire."""
    service = PracticeSessionService(session=session)
    gasita = await service.conversatia_neincheiata(principal=principal, project_id=project_id)
    if gasita is None:
        return None
    session_obj, turns = gasita
    return PracticeSessionDetailResponse(
        session=await _raspuns_de_pornire(session, session_obj, None),
        turns=[cu_vocea(t) for t in turns],
    )


@router.get("/projects/{project_id}/acord", response_model=PracticeConsentResponse)
async def get_practice_consent(
    project_id: UUID,
    principal: Annotated[SessionPrincipal, Depends(current_principal)],
    session: Annotated[AsyncSession, Depends(db_session)],
) -> PracticeConsentResponse:
    """Textul acordului, cu codul omului in el, si daca l-a bifat deja pe proiectul asta."""
    stare = await starea_acordului(session, principal, project_id)
    await session.commit()  # codul, daca s-a dat acum
    return PracticeConsentResponse(**stare)


@router.post("/projects/{project_id}/acord", response_model=PracticeConsentResponse)
async def give_practice_consent(
    project_id: UUID,
    payload: PracticeConsentRequest,
    principal: Annotated[SessionPrincipal, Depends(current_principal)],
    session: Annotated[AsyncSession, Depends(db_session)],
) -> PracticeConsentResponse:
    """Omul a bifat: se tine minte cine, ce proiect, cand si ce text."""
    stare = await da_acordul(session, principal, project_id, payload.amprenta)
    await session.commit()
    return PracticeConsentResponse(**stare)


# ---- obiectivele de aplicare (plicul 230, L1-P1) ----
# Numai ale omului, pentru el însuși: omul se caută ca la acord. Nicio rută de trainer/HR nu
# primește alegerea cuiva; în jurnal nu se scrie nimic despre ea.


@router.get("/projects/{project_id}/obiective", response_model=PracticeObjectivesResponse)
async def get_practice_objectives(
    project_id: UUID,
    principal: Annotated[SessionPrincipal, Depends(current_principal)],
    session: Annotated[AsyncSession, Depends(db_session)],
) -> PracticeObjectivesResponse:
    """Lista de obiective a proiectului (goală dacă proiectul nu are una)."""
    return PracticeObjectivesResponse(**await lista_obiectivelor(session, principal, project_id))


@router.get("/projects/{project_id}/obiectiv", response_model=PracticeObjectiveChoiceResponse)
async def get_my_practice_objective(
    project_id: UUID,
    principal: Annotated[SessionPrincipal, Depends(current_principal)],
    session: Annotated[AsyncSession, Depends(db_session)],
) -> PracticeObjectiveChoiceResponse:
    """Obiectivul ales de om pe proiect, data primei alegeri și istoricul."""
    return PracticeObjectiveChoiceResponse(**await alegerea_mea(session, principal, project_id))


@router.post("/projects/{project_id}/obiectiv", response_model=PracticeObjectiveChoiceResponse)
async def choose_practice_objective(
    project_id: UUID,
    payload: PracticeObjectiveChooseRequest,
    principal: Annotated[SessionPrincipal, Depends(current_principal)],
    session: Annotated[AsyncSession, Depends(db_session)],
) -> PracticeObjectiveChoiceResponse:
    """Omul își alege obiectivul; alegerea veche rămâne în istoric."""
    stare = await alege(session, principal, project_id, payload.objective_id)
    await session.commit()
    return PracticeObjectiveChoiceResponse(**stare)


# ---- „O replică pe zi” (plicul 236, L2-P1) ----
# Numai ale omului, pentru el însuși: omul se caută ca la acord, cu aceleași verificări ca la
# pornirea unei ședințe. Nicio rută de trainer/HR nu primește nimic despre replica zilei; în
# jurnal nu se scrie nimic despre ea.


@router.get("/projects/{project_id}/replica-zilei", response_model=PracticeDailyReplyResponse)
async def get_daily_reply(
    project_id: UUID,
    principal: Annotated[SessionPrincipal, Depends(current_principal)],
    session: Annotated[AsyncSession, Depends(db_session)],
) -> PracticeDailyReplyResponse:
    """Situația zilei, replica de azi (dacă există) și seria."""
    stare = await starea_zilei(session, principal, project_id, acum=datetime.now(UTC))
    await session.commit()
    return cu_vocea_zilei(stare)


@router.post("/projects/{project_id}/replica-zilei", response_model=PracticeDailyReplyResponse)
async def submit_daily_reply(
    project_id: UUID,
    payload: PracticeDailyReplyRequest,
    principal: Annotated[SessionPrincipal, Depends(current_principal)],
    session: Annotated[AsyncSession, Depends(db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PracticeDailyReplyResponse:
    """Omul trimite replica zilei; profesorul de azi îi răspunde."""
    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    try:
        stare = await trimite_replica(
            session, principal, project_id, payload.situation_id, payload.replica,
            profesor=build_generation_provider(settings), settings=settings, redis=redis,
            acum=datetime.now(UTC),
        )
    finally:
        await redis.aclose()
    return cu_vocea_zilei(stare)


# ---- notificarea zilnică a replicii zilei (plicul 252, L3-P2) ----
# Numai ale omului, cu aceleași verificări ca la replica zilei. Omul o pornește singur și o
# oprește oricând (rândul se șterge). Nimic despre ea la trainer, HR sau pe Tablou.


@router.get(
    "/projects/{project_id}/notificare-zilnica",
    response_model=PracticeDailyReminderInfoResponse,
)
async def get_daily_reminder(
    project_id: UUID,
    principal: Annotated[SessionPrincipal, Depends(current_principal)],
    session: Annotated[AsyncSession, Depends(db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PracticeDailyReminderInfoResponse:
    """E disponibilă notificarea, cheia publică și orele din care alege omul."""
    return PracticeDailyReminderInfoResponse(
        **await descrierea(session, principal, project_id, settings)
    )


@router.post(
    "/projects/{project_id}/notificare-zilnica/stare",
    response_model=PracticeDailyReminderStateResponse,
)
async def get_daily_reminder_state(
    project_id: UUID,
    payload: PracticeDailyReminderEndpointRequest,
    principal: Annotated[SessionPrincipal, Depends(current_principal)],
    session: Annotated[AsyncSession, Depends(db_session)],
) -> PracticeDailyReminderStateResponse:
    """E pornită pe acest telefon, pentru acest om și proiect?"""
    return PracticeDailyReminderStateResponse(
        **await starea(session, principal, project_id, payload.endpoint)
    )


@router.put(
    "/projects/{project_id}/notificare-zilnica",
    response_model=PracticeDailyReminderStateResponse,
)
async def set_daily_reminder(
    project_id: UUID,
    payload: PracticeDailyReminderSetRequest,
    principal: Annotated[SessionPrincipal, Depends(current_principal)],
    session: Annotated[AsyncSession, Depends(db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PracticeDailyReminderStateResponse:
    """Omul pornește notificarea sau îi schimbă ora."""
    stare = await aboneaza(
        session, principal, project_id, payload.endpoint, payload.ora, settings
    )
    await session.commit()
    return PracticeDailyReminderStateResponse(**stare)


@router.post(
    "/projects/{project_id}/notificare-zilnica/opreste",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def stop_daily_reminder(
    project_id: UUID,
    payload: PracticeDailyReminderEndpointRequest,
    principal: Annotated[SessionPrincipal, Depends(current_principal)],
    session: Annotated[AsyncSession, Depends(db_session)],
) -> None:
    """Omul oprește notificarea: rândul se șterge."""
    await opreste(session, principal, project_id, payload.endpoint)
    await session.commit()


# ---- configurarea exersarii pe un proiect de training (plic 29, punctele 4 si 6) ----
# Pana acum niciun punct al aplicatiei nu crea `practice_program_settings`; randul se
# punea de mana, cu un script. Rutele astea inchid ocolul: trainerul alege tema, bifeaza
# competentele, si aplicatia scrie ea configurarea.


@router.get("/themes", response_model=list[PracticeThemeItem])
async def list_practice_themes(
    principal: Annotated[SessionPrincipal, Depends(current_principal)],
    session: Annotated[AsyncSession, Depends(db_session)],
) -> list[PracticeThemeItem]:
    """Temele din care poate alege trainerul, fiecare cu competentele ei."""
    require_trainer_principal(principal)
    themes = await PracticeSetupService(session).list_themes()
    return [PracticeThemeItem(**t) for t in themes]


@router.get("/projects/{project_id}/setup", response_model=PracticeSetupResponse)
async def get_practice_setup(
    project_id: UUID,
    principal: Annotated[SessionPrincipal, Depends(current_principal)],
    session: Annotated[AsyncSession, Depends(db_session)],
) -> PracticeSetupResponse:
    """Cum e configurata exersarea pe proiect: tema si competentele bifate."""
    await require_project_trainer(session, principal, project_id)
    return PracticeSetupResponse(**await PracticeSetupService(session).get_setup(project_id))


@router.put("/projects/{project_id}/setup", response_model=PracticeSetupResponse)
async def configure_practice_setup(
    project_id: UUID,
    payload: PracticeSetupRequest,
    principal: Annotated[SessionPrincipal, Depends(current_principal)],
    session: Annotated[AsyncSession, Depends(db_session)],
) -> PracticeSetupResponse:
    """Configureaza exersarea si scrie competentele alese. Se poate reveni oricand."""
    await require_project_trainer(session, principal, project_id)
    result = await PracticeSetupService(session).configure(
        project_id=project_id,
        theme_id=payload.theme_id,
        competency_names=payload.competencies,
        is_enabled=payload.is_enabled,
        max_sessions_per_day=payload.max_sessions_per_day,
        quiz_enabled=payload.quiz_enabled,
        objective_catalog=payload.objective_catalog,
    )
    await session.commit()
    return PracticeSetupResponse(**result)


@router.get("/projects/{project_id}/evolution", response_model=PracticeEvolutionResponse)
async def get_project_evolution(
    project_id: UUID,
    principal: Annotated[SessionPrincipal, Depends(current_principal)],
    session: Annotated[AsyncSession, Depends(db_session)],
) -> PracticeEvolutionResponse:
    """Evolutia competentelor pe echipa — fila trainerului la proiectele de training."""
    await require_project_trainer(session, principal, project_id)
    date = await PracticeEvolutionService(session).project_evolution(project_id)
    return PracticeEvolutionResponse(**date)


@router.get("/projects/{project_id}/room", response_model=PracticeRoomResponse)
async def get_project_room(
    project_id: UUID,
    principal: Annotated[SessionPrincipal, Depends(current_principal)],
    session: Annotated[AsyncSession, Depends(db_session)],
) -> PracticeRoomResponse:
    """Camera de training — ecranul proiectului, cu toate sectiunile lui."""
    await require_project_trainer(session, principal, project_id)
    return PracticeRoomResponse(**await PracticeRoomService(session).project_room(project_id))


@router.get(
    "/projects/{project_id}/participants/{profile_id}",
    response_model=PracticePersonResponse,
)
async def get_project_person(
    project_id: UUID,
    profile_id: UUID,
    principal: Annotated[SessionPrincipal, Depends(current_principal)],
    session: Annotated[AsyncSession, Depends(db_session)],
) -> PracticePersonResponse:
    """Pagina omului — al doilea ecran al camerei de training."""
    await require_project_trainer(session, principal, project_id)
    date = await PracticePersonService(session).person(project_id, profile_id)
    return PracticePersonResponse(**date)


@router.post(
    "/projects/{project_id}/participants/{profile_id}/notes",
    response_model=TrainerNoteItem,
    status_code=status.HTTP_201_CREATED,
)
async def add_trainer_note(
    project_id: UUID,
    profile_id: UUID,
    payload: TrainerNoteCreateRequest,
    principal: Annotated[SessionPrincipal, Depends(current_principal)],
    session: Annotated[AsyncSession, Depends(db_session)],
) -> TrainerNoteItem:
    """Nota trainerului despre un participant. Andrei scrie, se salveaza."""
    await require_project_trainer(session, principal, project_id)
    nota = await PracticePersonService(session).add_note(
        project_id, profile_id, principal.user_id, payload.note,
    )
    await session.commit()
    return TrainerNoteItem(**nota)


@router.get(
    "/projects/{project_id}/invitations",
    response_model=list[TrainingInvitationItem],
)
async def list_training_invitations(
    project_id: UUID,
    principal: Annotated[SessionPrincipal, Depends(current_principal)],
    session: Annotated[AsyncSession, Depends(db_session)],
) -> list[TrainingInvitationItem]:
    """Cine e invitat, cine a intrat, cine a facut testul de intrare."""
    await require_project_trainer(session, principal, project_id)
    randuri = await PracticeInvitationsService(session).statuses(project_id)
    return [TrainingInvitationItem(**r) for r in randuri]


@router.post(
    "/projects/{project_id}/invitations",
    response_model=list[TrainingInvitationSendItem],
)
async def send_training_invitations(
    project_id: UUID,
    payload: TrainingInvitationSendRequest,
    principal: Annotated[SessionPrincipal, Depends(current_principal)],
    session: Annotated[AsyncSession, Depends(db_session)],
) -> list[TrainingInvitationSendItem]:
    """Face invitatiile pentru oamenii bifati si incearca emailul.

    Calea obisnuita de invitatii cere o asignare de chestionar, pe care un
    proiect de training n-o are — de aceea trainingul are calea lui. Linkul se
    intoarce si cand emailul nu pleaca.
    """
    await require_project_trainer(session, principal, project_id)
    randuri = await PracticeInvitationsService(session).send(
        project_id,
        payload.participant_profile_ids,
        trainer_user_id=principal.user_id,
    )
    await session.commit()
    return [TrainingInvitationSendItem(**r) for r in randuri]


# ---- testul de cunoștințe (plicul 282-A, C2-P2/P3) ----
# Omul: numai ale lui, ca la acord, plus rândul lui în proiect. Trainerul: paza pe proiect
# (`require_project_trainer`, CI-282-1). Nimic de aici nu ajunge la model sau în jurnal.


@router.get(
    "/projects/{project_id}/test-cunostinte", response_model=PracticeKnowledgeStateResponse
)
async def get_knowledge_test_state(
    project_id: UUID,
    principal: Annotated[SessionPrincipal, Depends(current_principal)],
    session: Annotated[AsyncSession, Depends(db_session)],
) -> PracticeKnowledgeStateResponse:
    """Ce test e deschis, ce a trimis omul și scorurile pe care le poate vedea."""
    return PracticeKnowledgeStateResponse(**await raspunsuri.starea_mea(
        session, principal, project_id
    ))


@router.get(
    "/projects/{project_id}/test-cunostinte/intrebari",
    response_model=PracticeKnowledgeQuestionsResponse,
)
async def get_knowledge_test_questions(
    project_id: UUID,
    principal: Annotated[SessionPrincipal, Depends(current_principal)],
    session: Annotated[AsyncSession, Depends(db_session)],
) -> PracticeKnowledgeQuestionsResponse:
    """Întrebările testului deschis, fără răspunsurile corecte."""
    return PracticeKnowledgeQuestionsResponse(**await raspunsuri.intrebarile(
        session, principal, project_id
    ))


@router.post(
    "/projects/{project_id}/test-cunostinte", response_model=PracticeKnowledgeStateResponse
)
async def submit_knowledge_test(
    project_id: UUID,
    payload: PracticeKnowledgeSubmitRequest,
    principal: Annotated[SessionPrincipal, Depends(current_principal)],
    session: Annotated[AsyncSession, Depends(db_session)],
) -> PracticeKnowledgeStateResponse:
    """Omul trimite testul; o singură dată pe moment."""
    stare = await raspunsuri.trimite(
        session, principal, project_id, payload.moment,
        [r.model_dump() for r in payload.raspunsuri],
    )
    await session.commit()
    return PracticeKnowledgeStateResponse(**stare)


@router.get(
    "/projects/{project_id}/test-cunostinte/corectura",
    response_model=PracticeKnowledgeReviewResponse,
)
async def get_knowledge_test_review(
    project_id: UUID,
    principal: Annotated[SessionPrincipal, Depends(current_principal)],
    session: Annotated[AsyncSession, Depends(db_session)],
) -> PracticeKnowledgeReviewResponse:
    """Răspunsurile corecte, după ce s-a închis ultimul test al proiectului."""
    return PracticeKnowledgeReviewResponse(**await raspunsuri.corectura_mea(
        session, principal, project_id
    ))


@router.get(
    "/projects/{project_id}/test-cunostinte/setari",
    response_model=PracticeKnowledgeSettingsResponse,
)
async def get_knowledge_test_settings(
    project_id: UUID,
    principal: Annotated[SessionPrincipal, Depends(current_principal)],
    session: Annotated[AsyncSession, Depends(db_session)],
) -> PracticeKnowledgeSettingsResponse:
    """Setările testului de cunoștințe ale proiectului, pentru trainer."""
    await require_project_trainer(session, principal, project_id)
    return PracticeKnowledgeSettingsResponse(**await setari_testului.setarile(session, project_id))


@router.put(
    "/projects/{project_id}/test-cunostinte/setari",
    response_model=PracticeKnowledgeSettingsResponse,
)
async def save_knowledge_test_settings(
    project_id: UUID,
    payload: PracticeKnowledgeSettingsRequest,
    principal: Annotated[SessionPrincipal, Depends(current_principal)],
    session: Annotated[AsyncSession, Depends(db_session)],
) -> PracticeKnowledgeSettingsResponse:
    """Trainerul alege cursul, testul, data și ora; după primul test trimis, nu se mai schimbă."""
    await require_project_trainer(session, principal, project_id)
    stare = await setari_testului.salveaza(
        session, project_id,
        curs=payload.curs, test_id=payload.test_id, data=payload.data, ora=payload.ora,
        zile=payload.zile, sase_saptamani=payload.sase_saptamani,
    )
    await session.commit()
    return PracticeKnowledgeSettingsResponse(**stare)


@router.get(
    "/projects/{project_id}/test-cunostinte/rezultate",
    response_model=PracticeKnowledgeResultsResponse,
)
async def get_knowledge_test_results(
    project_id: UUID,
    principal: Annotated[SessionPrincipal, Depends(current_principal)],
    session: Annotated[AsyncSession, Depends(db_session)],
) -> PracticeKnowledgeResultsResponse:
    """Scorurile testului de cunoștințe pe proiect, pentru trainer (plicul 282-B, CI-282-1)."""
    await require_project_trainer(session, principal, project_id)
    return PracticeKnowledgeResultsResponse(
        **await rezultatele_testului.rezultatele_proiectului(session, project_id)
    )
