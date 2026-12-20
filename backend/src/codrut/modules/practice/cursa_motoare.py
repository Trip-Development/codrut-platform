"""Cursa: Google întâi, Claude direct după prag — plicul 276 ([modele-strategie], Andrei, 6 dec).

Cererea pleacă la motorul de azi. Dacă n-a răspuns în prag (5 s la personaj, 8 s la note,
rezumat și antrenor), ACEEAȘI cerere pleacă și la Claude; primul răspuns cu text câștigă.
Cererea la Google NU se oprește când câștigă Claude (hotărârea lui Andrei): se încheie în
fundal și își scrie costul real în `model_cursa_tarziu`. Costul întors = câștigătorul + celălalt
(real dacă s-a încheiat, altfel maximul — lecția 101: mai bine mai mult decât adevărul).

Comutatorul `motor2_cursa_enabled` e oprit implicit; pe live nu se poate aprinde
(`compose.prod.yaml` nu trece setarea). Fără fișierul cheii, cursa nu se construiește și
aplicația merge exact ca azi (un singur rând `model_cursa_oprita` pe proces).

Jurnalul nu conține nimic din conversație, niciun nume, nicio cheie.
"""

from __future__ import annotations

import asyncio
import dataclasses
import logging
import time
from decimal import Decimal
from typing import Any

from codrut.contracts.generation import (
    GenerationPurpose,
    GenerationRequest,
    GenerationResult,
    TokenUsage,
)
from codrut.core.config import Settings
from codrut.core.errors import DomainError
from codrut.modules.practice import motoare
from codrut.modules.practice.pricing import estimate_pessimistic_cost

logger = logging.getLogger("codrut.model")

SCOPURI_CUNOSCUTE = tuple(p.value for p in GenerationPurpose)

# Sarcinile lui Google lăsate să se încheie după ce a câștigat Claude (ca la 267: ținute aici,
# ca să nu le ia colectorul).
_IN_FUNDAL: set[asyncio.Task[Any]] = set()
# „O singură dată pe proces” pentru `model_cursa_oprita`.
_OPRITA_SCRISA: set[str] = set()


def citeste_scopurile(settings: Settings) -> tuple[str, ...]:
    scopuri = tuple(
        b.strip().lower() for b in settings.motor2_cursa_scopuri.split(",") if b.strip()
    )
    necunoscute = [s for s in scopuri if s not in SCOPURI_CUNOSCUTE]
    if necunoscute:
        raise DomainError(
            "Motorul anthropic nu e configurat: scop necunoscut în cursă",
            code="anthropic_neconfigurat",
        )
    return scopuri


def cu_cursa(baza: Any, settings: Settings, lista: tuple[str, ...]) -> Any:
    """Motorul de azi, sau cursa în jurul lui. O setare greșită nu strică motorul de azi."""
    if not settings.motor2_cursa_enabled or "anthropic" in lista:
        return baza
    from codrut.modules.practice import motor_anthropic

    try:
        citeste_scopurile(settings)
        rezerva = motor_anthropic.construieste(settings, reincercari=False)
        return CursaMotoare(baza, rezerva, settings)
    except DomainError as exc:
        if exc.code not in _OPRITA_SCRISA:
            _OPRITA_SCRISA.add(exc.code)
            logger.warning("model_cursa_oprita motiv=%s", exc.code)
        return baza


async def asteapta_in_fundal() -> None:
    """Pentru teste și oprire: așteaptă sarcinile lui Google rămase în fundal."""
    # plicul 290: numai sarcinile nefinalizate din bucla curentă (ca la 288); altfel bucla
    # nu se oprește când rămâne o sarcină de la o buclă închisă.
    bucla = asyncio.get_running_loop()
    while True:
        for sarcina in list(_IN_FUNDAL):
            if sarcina.done() or sarcina.get_loop() is not bucla:
                _IN_FUNDAL.discard(sarcina)
        if not _IN_FUNDAL:
            return
        await asyncio.gather(*list(_IN_FUNDAL), return_exceptions=True)


def _octeti_cerere(request: GenerationRequest) -> int:
    return len((request.system_instruction or "").encode("utf-8")) + sum(
        len(m.text.encode("utf-8")) for m in request.messages
    )


def _are_text(rezultat: GenerationResult) -> bool:
    return rezultat.text.strip() != ""


def _cod(exc: BaseException) -> str:
    return exc.code if isinstance(exc, DomainError) else type(exc).__name__


def _s(valoare: float | None) -> str:
    return "-" if valoare is None else f"{valoare:.2f}"


class CursaMotoare:
    """Respectă `GenerationProvider`."""

    def __init__(self, principal: Any, rezerva: Any, settings: Settings) -> None:
        self.principal = principal
        self.rezerva = rezerva
        self.settings = settings
        self._scopuri = citeste_scopurile(settings)

    def _prag(self, request: GenerationRequest) -> float:
        if request.purpose == GenerationPurpose.actor:
            return float(self.settings.motor2_cursa_prag_actor_s)
        return float(self.settings.motor2_cursa_prag_profesor_s)

    def _motiv_fara_rezerva(self, request: GenerationRequest) -> str | None:
        from codrut.modules.practice.motor_anthropic import PRAG_UNITATI, caractere_cerere

        if request.purpose.value not in self._scopuri:
            return "scop"
        if not self.settings.motor2_cursa_si_json and request.response_mime_type:
            return "json"
        if caractere_cerere(request) / 2 >= PRAG_UNITATI:
            return "peste_100k"
        return None

    def _maxim_google(self, request: GenerationRequest) -> Decimal:
        model = (
            self.settings.vertex_evaluator_model
            if request.purpose == GenerationPurpose.evaluator
            else self.settings.vertex_actor_model
        )
        return estimate_pessimistic_cost(
            prompt_tokens=_octeti_cerere(request),
            max_output_tokens=request.max_output_tokens,
            thinking_budget=request.thinking_budget,
            settings=self.settings,
            model=model,
        )

    def _maxim_claude(self, request: GenerationRequest) -> Decimal:
        from codrut.modules.practice.motor_anthropic import cost_maxim_anthropic

        return cost_maxim_anthropic(request, self.settings)

    def _jurnal(
        self,
        scop: str,
        prag: float,
        rezerva: str,
        motiv: str,
        castigator: str,
        t_principal: float | None,
        t_rezerva: float | None,
        inceput: float,
        cost_castigator: Decimal | str,
        cost_celalalt: Decimal | str,
        fel: str,
        cod_rezerva: str,
    ) -> None:
        logger.info(
            "model_cursa scop=%s prag=%.1f rezerva=%s motiv=%s castigator=%s t_principal=%s "
            "t_rezerva=%s t_total=%.2f cost_castigator=%s cost_celalalt=%s "
            "cost_celalalt_fel=%s cod_rezerva=%s",
            scop,
            prag,
            rezerva,
            motiv,
            castigator,
            _s(t_principal),
            _s(t_rezerva),
            time.monotonic() - inceput,
            cost_castigator,
            cost_celalalt,
            fel,
            cod_rezerva,
        )

    def _in_fundal(self, g: asyncio.Task[GenerationResult], inceput: float) -> None:
        _IN_FUNDAL.add(g)

        def _tarziu(t: asyncio.Task[GenerationResult]) -> None:
            _IN_FUNDAL.discard(t)
            secunde = time.monotonic() - inceput
            if t.cancelled():
                rezultat, cost = "anulat", "-"
            elif (exc := t.exception()) is not None:
                rezultat, cost = _cod(exc), "-"
            else:
                rezultat, cost = "ok", str(t.result().estimated_usd)
            logger.info(
                "model_cursa_tarziu motor=vertex secunde=%.2f rezultat=%s cost=%s",
                secunde,
                rezultat,
                cost,
            )

        g.add_done_callback(_tarziu)

    async def generate(self, request: GenerationRequest) -> GenerationResult:
        inceput = time.monotonic()
        scop = request.purpose.value
        prag = self._prag(request)

        motiv_sarit = self._motiv_fara_rezerva(request)
        if motiv_sarit is not None:
            rezultat = await self.principal.generate(request)
            self._jurnal(
                scop,
                prag,
                "sarita",
                motiv_sarit,
                "vertex",
                time.monotonic() - inceput,
                None,
                inceput,
                rezultat.estimated_usd,
                "0",
                "-",
                "-",
            )
            return rezultat

        g: asyncio.Task[GenerationResult] = asyncio.create_task(self.principal.generate(request))
        c: asyncio.Task[GenerationResult] | None = None
        t_principal: float | None = None
        t_rezerva: float | None = None
        try:
            gata, _ = await asyncio.wait({g}, timeout=prag)
            if g in gata:
                t_principal = time.monotonic() - inceput
                exc_g = g.exception()
                if exc_g is None and _are_text(g.result()):
                    r = g.result()
                    self._jurnal(
                        scop,
                        prag,
                        "nu",
                        "-",
                        "vertex",
                        t_principal,
                        None,
                        inceput,
                        r.estimated_usd,
                        "0",
                        "-",
                        "-",
                    )
                    return r
                if exc_g is not None and not motoare.se_comuta(exc_g):
                    self._jurnal(
                        scop, prag, "nu", "-", "-", t_principal, None, inceput, "-", "0", "-", "-"
                    )
                    raise exc_g
                motiv = "eroare_principal" if exc_g is not None else "gol_principal"
            else:
                motiv = "prag"

            c = asyncio.create_task(self.rezerva.generate(request))
            asteptate: set[asyncio.Task[GenerationResult]] = {c} if g.done() else {g, c}
            while asteptate:
                gata, asteptate = await asyncio.wait(asteptate, return_when=asyncio.FIRST_COMPLETED)
                if g in gata:
                    t_principal = time.monotonic() - inceput
                if c in gata:
                    t_rezerva = time.monotonic() - inceput
                # Google întâi: la egalitate câștigă motorul de azi.
                if g in gata and g.exception() is None and _are_text(g.result()):
                    return await self._castiga_google(
                        request, g, c, scop, prag, motiv, t_principal, t_rezerva, inceput
                    )
                if c in gata and c.exception() is None and _are_text(c.result()):
                    return self._castiga_claude(
                        request, g, c, scop, prag, motiv, t_principal, t_rezerva, inceput
                    )

            return self._amandoua_fara_raspuns(
                request, g, c, scop, prag, motiv, t_principal, t_rezerva, inceput
            )
        except asyncio.CancelledError:
            sarcini = [t for t in (g, c) if t is not None and not t.done()]
            for t in sarcini:
                t.cancel()
            logger.warning(
                "model_cursa_anulata scop=%s rezerva=%s cost_rezerva_maxim=%s",
                scop,
                "pornita" if c is not None else "nu",
                self._maxim_claude(request) if c is not None else "0",
            )
            if sarcini:
                await asyncio.gather(*sarcini, return_exceptions=True)
            raise

    async def _castiga_google(
        self,
        request: GenerationRequest,
        g: asyncio.Task[GenerationResult],
        c: asyncio.Task[GenerationResult],
        scop: str,
        prag: float,
        motiv: str,
        t_principal: float | None,
        t_rezerva: float | None,
        inceput: float,
    ) -> GenerationResult:
        r = g.result()
        if c.done() and not c.cancelled() and c.exception() is None:
            # Plicul 315: Claude a dat text în același pas, dar a pierdut la egalitate:
            # rezerva a pornit și n-a greșit.
            cod = "-" if _are_text(c.result()) else "gol_rezerva"
            cost_c, fel = c.result().estimated_usd, "real"
        elif c.done() and not c.cancelled():
            exc_c = c.exception()
            assert exc_c is not None
            cost_c, fel, cod = self._maxim_claude(request), "maxim", _cod(exc_c)
        else:
            c.cancel()
            await asyncio.gather(c, return_exceptions=True)
            cost_c, fel, cod = self._maxim_claude(request), "maxim", "anulata"
        rezerva = "eroare" if cod not in ("anulata", "-") else "pornita"
        self._jurnal(
            scop,
            prag,
            rezerva,
            motiv,
            "vertex",
            t_principal,
            t_rezerva,
            inceput,
            r.estimated_usd,
            cost_c,
            fel,
            cod if rezerva == "eroare" else "-",
        )
        return dataclasses.replace(r, estimated_usd=r.estimated_usd + cost_c)

    def _castiga_claude(
        self,
        request: GenerationRequest,
        g: asyncio.Task[GenerationResult],
        c: asyncio.Task[GenerationResult],
        scop: str,
        prag: float,
        motiv: str,
        t_principal: float | None,
        t_rezerva: float | None,
        inceput: float,
    ) -> GenerationResult:
        r = c.result()
        if g.done():
            exc_g = g.exception()
            if exc_g is None:
                cost_g = g.result().estimated_usd
            else:
                cost_g = Decimal(str(getattr(exc_g, "cost_risipit_usd", 0) or 0))
            fel = "real"
        else:
            # Cererea la Google NU se oprește (Andrei): se încheie în fundal.
            self._in_fundal(g, inceput)
            cost_g, fel = self._maxim_google(request), "maxim"
        self._jurnal(
            scop,
            prag,
            "pornita",
            motiv,
            "anthropic",
            t_principal,
            t_rezerva,
            inceput,
            r.estimated_usd,
            cost_g,
            fel,
            "-",
        )
        return dataclasses.replace(r, estimated_usd=r.estimated_usd + cost_g)

    def _amandoua_fara_raspuns(
        self,
        request: GenerationRequest,
        g: asyncio.Task[GenerationResult],
        c: asyncio.Task[GenerationResult],
        scop: str,
        prag: float,
        motiv: str,
        t_principal: float | None,
        t_rezerva: float | None,
        inceput: float,
    ) -> GenerationResult:
        exc_c = c.exception()
        if exc_c is None:
            cost_c, fel, cod = c.result().estimated_usd, "real", "gol_rezerva"
        else:
            cost_c, fel, cod = self._maxim_claude(request), "maxim", _cod(exc_c)
        exc_g = g.exception()
        self._jurnal(
            scop, prag, "eroare", motiv, "-", t_principal, t_rezerva, inceput, "-", cost_c, fel, cod
        )
        if exc_g is not None:
            # Eroarea lui Google, cu costul lui Claude atașat (ca la 234).
            # Plicul 315: se adună la costul pus deja pe eroare (de ex. de ComutareMotoare).
            dinainte = Decimal(str(getattr(exc_g, "cost_risipit_usd", 0) or 0))
            exc_g.cost_risipit_usd = dinainte + cost_c  # type: ignore[attr-defined]
            raise exc_g
        r = g.result()
        return dataclasses.replace(r, estimated_usd=r.estimated_usd + cost_c)

    async def transcribe_audio(
        self,
        audio_bytes: bytes,
        mime_type: str = "audio/webm",
    ) -> tuple[str, TokenUsage, Decimal]:
        return await self.principal.transcribe_audio(audio_bytes, mime_type)
