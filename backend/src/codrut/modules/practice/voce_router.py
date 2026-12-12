"""Rutele vocii — plicul 278-A. Numai ale omului, pentru el însuși; nu scriu nimic în bază.

`GET /api/practice/voce` spune ecranului dacă vocea e aprinsă (🎧 apare numai atunci).
`GET /api/practice/voce/{sursa}/{element_id}/{nr}` dă sunetul bucății `nr` a unei replici a lui
Cody. Ruta NU primește niciun text din browser: textul se ia numai din bază. O replică a altui om,
una care nu există, o bucată care nu există sau vocea oprită dau toate 404, fără apel la Google.
"""

from __future__ import annotations

import contextlib
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Path, Response, status
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from codrut.api.dependencies import current_principal, db_session
from codrut.core.config import Settings, get_settings
from codrut.modules.companies.models import ParticipantProfile
from codrut.modules.identity.schemas import SessionPrincipal
from codrut.modules.practice import voce
from codrut.modules.practice.models import (
    PracticeDailyReply,
    PracticeSession,
    PracticeTurn,
    TurnRole,
)
from codrut.modules.practice.schemas import VoceStare

router = APIRouter()


def redis_vocii(settings: Annotated[Settings, Depends(get_settings)]) -> Any:
    return voce.redis_al_procesului(settings)


def clientul_vocii(settings: Annotated[Settings, Depends(get_settings)]) -> voce.ClientulVocii:
    return voce.ClientulVocii(settings)


def _al_omului(profil: ParticipantProfile | None, principal: SessionPrincipal) -> bool:
    # Aceeași regulă ca `_profile_of_session` (service.py): contul, sau adresa pe un profil
    # fără cont.
    return profil is not None and (
        profil.user_id == principal.user_id
        or (profil.user_id is None and profil.email == principal.email)
    )


def _nu_exista() -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")


@router.get("/voce", response_model=VoceStare)
async def starea_vocii(
    principal: Annotated[SessionPrincipal, Depends(current_principal)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> VoceStare:
    """Dacă vocea e aprinsă pe server. Nu atinge baza, nu cheamă Google."""
    return VoceStare(activa=settings.tts_enabled)


@router.get(
    "/voce/{sursa}/{element_id}/{nr}",
    response_class=Response,
    responses={
        200: {"content": {"audio/mpeg": {}}, "description": "Sunetul bucății (MP3)"},
        401: {"description": "Fără sesiune"},
        404: {"description": "Nu există (sau nu e al omului, sau vocea e oprită)"},
        429: {"description": "Limita de litere pe zi"},
        503: {"description": "Vocea nu merge acum"},
    },
)
async def bucata_de_voce(
    sursa: Literal["replica", "replica-zilei"],
    element_id: UUID,
    nr: Annotated[int, Path(ge=0, le=7)],
    principal: Annotated[SessionPrincipal, Depends(current_principal)],
    session: Annotated[AsyncSession, Depends(db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    redis: Annotated[Any, Depends(redis_vocii)],
    clientul: Annotated[voce.ClientulVocii, Depends(clientul_vocii)],
) -> Response:
    if not settings.tts_enabled:
        raise _nu_exista()
    if sursa == "replica":
        rand = await session.get(PracticeTurn, element_id)
        if rand is None or rand.role != TurnRole.actor:
            raise _nu_exista()
        sedinta = await session.get(PracticeSession, rand.session_id)
        profil = (
            await session.get(ParticipantProfile, sedinta.participant_profile_id)
            if sedinta is not None
            else None
        )
        if not _al_omului(profil, principal):
            raise _nu_exista()
        bucati = voce.bucatile_randului(rand, settings)
    else:
        zi = await session.get(PracticeDailyReply, element_id)
        profil = await session.get(ParticipantProfile, zi.participant_profile_id) if zi else None
        if zi is None or not _al_omului(profil, principal):
            raise _nu_exista()
        bucati = voce.bucatile_replicii_zilei(zi, zi.teacher_text == "", settings)
    if nr >= len(bucati):
        raise _nu_exista()
    bucata = bucati[nr]
    with contextlib.suppress(Exception):  # plicul 278-C: semnul nu strică niciodată ruta
        await redis.set(voce.cheie_asculta(str(principal.user_id)), "1", ex=voce.ASCULTA_SECUNDE)
    serviciul = voce.ServiciulVocii(settings, redis, clientul)
    try:
        fisier, _, _ = await serviciul.fisier_audio(
            str(principal.user_id), bucata.voce, bucata.text, rol=bucata.rol
        )
    except voce.LimitaAtinsa as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Limit") from exc
    except voce.VoceIndisponibila as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Voice unavailable"
        ) from exc
    return FileResponse(
        fisier, media_type="audio/mpeg", headers={"Cache-Control": "private, no-store"}
    )
