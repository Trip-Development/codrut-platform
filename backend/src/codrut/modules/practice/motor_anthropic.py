"""Rezerva: Claude direct de la Anthropic — plicul 276 ([modele-strategie], Andrei, 6 dec 2026).

Primește același `GenerationRequest` și întoarce același `GenerationResult` ca motorul Gemini,
cu aceleași coduri de eroare (ca lanțul din plicul 233 și cursa din `cursa_motoare` să-l
folosească fără să știe că e alt furnizor). Numai `httpx`, fără SDK-ul Anthropic.

Sursele (harta plicului 276, §1, citite de proiectant pe 6 dec 2026): [AP] prețurile,
[AH] antetele și versiunea, [AM] corpul cererii și al răspunsului, [AE] erorile, [AV] modelele.
Forma API-ului e cea de acolo; nimic nu s-a probat încă pe contul nostru (276-B, cu cheia).

Cheia NU e o setare: e un fișier pe server, citit o singură dată la construire. Nu apare în
setări, în `repr`, în mesajele de eroare sau în jurnal. Modelul fără valoare implicită: fără
el, motorul nu pornește.

NEVERIFICAT: indiciul `limita_cheltuieli=da` (mesajul „You have reached your specified…”) nu
apare în documentație; se scrie numai în jurnal, fără niciun efect asupra purtării (CI-276A-11).
"""

from __future__ import annotations

import asyncio
import json
import logging
import math
import re
import time
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import httpx

from codrut.contracts.generation import (
    GenerationError,
    GenerationProviderKey,
    GenerationPurpose,
    GenerationRequest,
    GenerationResult,
    TokenUsage,
)
from codrut.core.config import Settings
from codrut.core.errors import DomainError
from codrut.modules.practice.generation_provider import _urma_apelului

logger = logging.getLogger("codrut.model")

ADRESA = "https://api.anthropic.com/v1/messages"
VERSIUNEA = "2026-10-21"
PRAG_UNITATI = 100_000
GEO = ("global", "us")
EFORTURI = ("low", "medium", "high")
# Ca la motorul Gemini (plicul 63) și la 234: pauze scurte, omul așteaptă în fața ecranului.
PAUZE = (2.0, 5.0)
# 529 = „supraîncărcat” la Anthropic.
_REINCERCATE = (429, 503, 529)
# Acoperitor: numai pentru costul maxim și pentru apărarea de prag, nu pentru socoteala reală.
CARACTERE_PE_UNITATE = 2.0

# Dolari pe milion, în ordinea: intrare · scriere în cache (5 min) · citire din cache · ieșire.
# Sursa [AP], citită pe 6 dec 2026. `anthropic_prices` (JSON, aceeași formă) îl suprascrie,
# fără comitere, când furnizorul schimbă prețul (lecția 101).
TABEL_PRETURI: dict[str, dict[str, tuple[str, str, str, str]]] = {
    "claude-haiku-5-5": {
        "pana_la_100k": ("0.10", "0.125", "0.01", "0.50"),
        "peste_100k": ("0.50", "0.625", "0.05", "2.50"),
    },
}
_TREPTE = ("pana_la_100k", "peste_100k")

_ROLURI = {"user": "user", "model": "assistant"}
_OPRIRI = {"end_turn": "STOP", "stop_sequence": "STOP", "max_tokens": "MAX_TOKENS"}
_CUVANT_40 = re.compile(r"[a-z_]{1,40}")
_CUVANT_20 = re.compile(r"[a-z_]{1,20}")
_UN_MILION = Decimal("1000000")
_SASE_ZECIMALE = Decimal("0.000001")


def _neconfigurat(motiv: str) -> DomainError:
    return DomainError(f"Motorul anthropic nu e configurat: {motiv}", code="anthropic_neconfigurat")


def _numar_valid(valoare: Any) -> Decimal | None:
    if isinstance(valoare, bool) or not isinstance(valoare, (int, float, str)):
        return None
    try:
        d = Decimal(str(valoare))
    except InvalidOperation:
        return None
    if not d.is_finite() or d < 0:
        return None
    return d


def _rand_valid(rand: Any) -> dict[str, tuple[Decimal, ...]] | None:
    """Exact două trepte × 4 numere finite, nenegative."""
    if not isinstance(rand, dict) or set(rand) != set(_TREPTE):
        return None
    iesire: dict[str, tuple[Decimal, ...]] = {}
    for treapta in _TREPTE:
        valori = rand[treapta]
        if not isinstance(valori, (list, tuple)) or len(valori) != 4:
            return None
        numere = [_numar_valid(v) for v in valori]
        if any(n is None for n in numere):
            return None
        iesire[treapta] = tuple(n for n in numere if n is not None)
    return iesire


def _suprascrierea(settings: Settings) -> dict[str, Any] | None:
    """`anthropic_prices` citit: {} dacă e gol, None dacă e stricat."""
    text = (settings.anthropic_prices or "").strip()
    if not text:
        return {}
    try:
        tabel = json.loads(text)
    except ValueError:
        return None
    return tabel if isinstance(tabel, dict) else None


def tabelul_preturilor(settings: Settings) -> dict[str, dict[str, tuple[Decimal, ...]]]:
    """Tabelul din cod, cu rândurile din `anthropic_prices` puse peste el."""
    tabel: dict[str, dict[str, tuple[Decimal, ...]]] = {}
    for model, rand in TABEL_PRETURI.items():
        valid = _rand_valid({k: list(v) for k, v in rand.items()})
        assert valid is not None
        tabel[model] = valid
    supra = _suprascrierea(settings)
    if supra is None:
        raise _neconfigurat("anthropic_prices nu e un JSON bun")
    for model, rand in supra.items():
        valid = _rand_valid(rand)
        if valid is None:
            raise _neconfigurat("anthropic_prices are un rând greșit")
        tabel[model] = valid
    return tabel


def _preturile_modelului(settings: Settings) -> dict[str, tuple[Decimal, ...]]:
    tabel = tabelul_preturilor(settings)
    if settings.anthropic_model not in tabel:
        raise _neconfigurat("modelul nu are rând în tabelul de prețuri")
    return tabel[settings.anthropic_model]


def cost_anthropic(
    intrare: int,
    scriere: int,
    citire: int,
    iesire: int,
    preturi: dict[str, tuple[Decimal, ...]],
    geo: str,
) -> Decimal:
    total = intrare + scriere + citire
    if total > PRAG_UNITATI:
        treapta = preturi["peste_100k"]
        logger.warning("anthropic_peste_100k unitati=%d", total)
    else:
        treapta = preturi["pana_la_100k"]
    cost = (
        intrare * treapta[0] + scriere * treapta[1] + citire * treapta[2] + iesire * treapta[3]
    ) / _UN_MILION
    if geo == "us":
        cost *= Decimal("1.1")
    return cost.quantize(_SASE_ZECIMALE, rounding=ROUND_HALF_UP)


def caractere_cerere(request: GenerationRequest) -> int:
    return len(request.system_instruction or "") + sum(len(m.text) for m in request.messages)


def cost_maxim_anthropic(request: GenerationRequest, settings: Settings) -> Decimal:
    """Costul cel mai mare posibil al cererii: toată intrarea socotită ca scriere în cache
    (cel mai scump fel), plus toată ieșirea permisă. Îl folosesc cursa și banca (276-C)."""
    unitati = math.ceil(caractere_cerere(request) / CARACTERE_PE_UNITATE)
    preturi = _preturile_modelului(settings)
    treapta = preturi["peste_100k"] if unitati > PRAG_UNITATI else preturi["pana_la_100k"]
    cost = (unitati * treapta[1] + request.max_output_tokens * treapta[3]) / _UN_MILION
    if settings.anthropic_inference_geo == "us":
        cost *= Decimal("1.1")
    return cost.quantize(_SASE_ZECIMALE, rounding=ROUND_HALF_UP)


def construieste(
    settings: Settings, credentials: Any = None, client: Any = None, *, reincercari: bool = True
) -> AnthropicGenerationProvider:
    """Verifică setarea înainte de orice cerere, în ordinea din plic (§3 setare 2).

    Mesajele numesc numai motivul: nicio valoare din setări, nici calea, nici cheia.
    """
    if not settings.anthropic_model.strip():
        raise _neconfigurat("lipsește anthropic_model")
    supra = _suprascrierea(settings)
    modele = set(TABEL_PRETURI) | (set(supra) if isinstance(supra, dict) else set())
    if settings.anthropic_model not in modele:
        raise _neconfigurat("modelul nu are rând în tabelul de prețuri")
    preturi = _preturile_modelului(settings)
    if settings.anthropic_inference_geo not in GEO:
        raise _neconfigurat("anthropic_inference_geo nu e permis")
    if (
        settings.anthropic_effort_actor not in EFORTURI
        or settings.anthropic_effort_evaluator not in EFORTURI
    ):
        raise _neconfigurat("efortul nu e permis")
    try:
        cheie = Path(settings.anthropic_api_key_path).read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        cheie = ""
    if not cheie:
        raise _neconfigurat("fișierul cheii lipsește sau e gol")
    return AnthropicGenerationProvider(settings, cheie, preturi, client, reincercari=reincercari)


def _corp_eroare(response: httpx.Response) -> tuple[str | None, str | None, bool]:
    """Din corpul unei erori: numai tipul, codul și indiciul limitei, fiecare validat."""
    try:
        data = response.json()
    except Exception:
        return None, None, False
    eroare = data.get("error") if isinstance(data, dict) else None
    if not isinstance(eroare, dict):
        return None, None, False
    tip = eroare.get("type")
    tip = tip if isinstance(tip, str) and _CUVANT_40.fullmatch(tip) else None
    detalii = eroare.get("details")
    cod = detalii.get("error_code") if isinstance(detalii, dict) else None
    cod = cod if isinstance(cod, str) and _CUVANT_40.fullmatch(cod) else None
    mesaj = eroare.get("message")
    limita = (
        response.status_code == 400
        and tip == "invalid_request_error"
        and isinstance(mesaj, str)
        and mesaj.startswith("You have reached your specified")
    )
    return tip, cod, limita


class AnthropicGenerationProvider:
    key = GenerationProviderKey.anthropic
    suporta_audio = False

    def __init__(
        self,
        settings: Settings,
        cheie: str,
        preturi: dict[str, tuple[Decimal, ...]],
        client: httpx.AsyncClient | None = None,
        *,
        reincercari: bool = True,
    ) -> None:
        self.settings = settings
        self._cheie = cheie
        self._preturi = preturi
        self._client = client
        self.reincercari = reincercari

    def __repr__(self) -> str:
        return (
            f"AnthropicGenerationProvider(model={self.settings.anthropic_model!r}, "
            f"geo={self.settings.anthropic_inference_geo!r}, "
            f"reincercari={self.reincercari})"
        )

    def _efort(self, request: GenerationRequest) -> str:
        if request.purpose == GenerationPurpose.actor:
            return self.settings.anthropic_effort_actor
        return self.settings.anthropic_effort_evaluator

    def _build_payload(self, request: GenerationRequest) -> dict[str, Any]:
        # Fără `temperature` (Haiku 5.5 o respinge), fără `thinking_budget`, fără
        # `response_mime_type`: corpul e același cu sau fără ele.
        payload: dict[str, Any] = {
            "model": self.settings.anthropic_model,
            "max_tokens": request.max_output_tokens,
            "messages": [{"role": _ROLURI[m.role], "content": m.text} for m in request.messages],
            "thinking": {"type": "disabled"},
            "output_config": {"effort": self._efort(request)},
            "inference_geo": self.settings.anthropic_inference_geo,
        }
        if request.system_instruction is not None:
            payload["system"] = [
                {
                    "type": "text",
                    "text": request.system_instruction,
                    "cache_control": {"type": "ephemeral"},
                }
            ]
        return payload

    def _jurnal_eroare(self, response: httpx.Response) -> None:
        tip, cod, limita = _corp_eroare(response)
        bucati = [f"http={response.status_code}"]
        if tip:
            bucati.append(f"tip={tip}")
        if cod:
            bucati.append(f"cod_anthropic={cod}")
        if limita:
            bucati.append("limita_cheltuieli=da")
        logger.warning("anthropic_eroare %s", " ".join(bucati))

    @staticmethod
    def _nu_se_reincearca(response: httpx.Response) -> bool:
        if response.headers.get("x-should-retry", "").strip().lower() == "false":
            return True
        _tip, cod, _limita = _corp_eroare(response)
        return response.status_code == 429 and cod == "enforced_spend_limit_reached"

    async def generate(self, request: GenerationRequest) -> GenerationResult:
        model = self.settings.anthropic_model
        payload = self._build_payload(request)
        headers = {
            "x-api-key": self._cheie,
            "anthropic-version": VERSIUNEA,
            "content-type": "application/json",
        }
        client = self._client
        owns_client = False
        if client is None:
            client = httpx.AsyncClient(
                timeout=httpx.Timeout(float(self.settings.anthropic_timeout_seconds), connect=5.0)
            )
            owns_client = True

        pauze = PAUZE if self.reincercari else ()
        response = None
        inceput = time.monotonic()
        scop = request.purpose.value
        incercare = 0
        try:
            for incercare in range(len(pauze) + 1):
                try:
                    response = await client.post(ADRESA, json=payload, headers=headers)
                except Exception as exc:
                    _urma_apelului(
                        "vertex_network_error",
                        type(exc).__name__,
                        incercare + 1,
                        inceput,
                        model,
                        scop,
                    )
                    raise GenerationError(
                        f"Anthropic network request failed: {type(exc).__name__}",
                        code="vertex_network_error",
                    ) from exc
                if response.status_code not in _REINCERCATE:
                    break
                if self._nu_se_reincearca(response):
                    break
                if incercare < len(pauze):
                    await asyncio.sleep(pauze[incercare])
        finally:
            if owns_client:
                await client.aclose()

        assert response is not None
        # Corpul unei erori nu intră în mesaje și nici în jurnal: numai tipul și codul.
        if response.status_code in _REINCERCATE:
            self._jurnal_eroare(response)
            _urma_apelului(
                "vertex_rate_limited", response.status_code, incercare + 1, inceput, model, scop
            )
            raise GenerationError(
                f"Anthropic is busy (HTTP {response.status_code}) after {incercare + 1} tries",
                code="vertex_rate_limited",
                http_status=response.status_code,
            )
        if response.status_code != 200:
            self._jurnal_eroare(response)
            _urma_apelului(
                "vertex_http_error", response.status_code, incercare + 1, inceput, model, scop
            )
            raise GenerationError(
                f"Anthropic returned HTTP {response.status_code}",
                code="vertex_http_error",
                http_status=response.status_code,
            )

        try:
            data = response.json()
        except Exception as exc:
            _urma_apelului("vertex_invalid_json", 200, incercare + 1, inceput, model, scop)
            raise GenerationError(
                "Invalid JSON response from Anthropic",
                code="vertex_invalid_json",
            ) from exc

        continut = data.get("content") if isinstance(data, dict) else None
        if not isinstance(continut, list):
            _urma_apelului("vertex_no_candidates", 200, incercare + 1, inceput, model, scop)
            raise GenerationError(
                "No content returned from Anthropic",
                code="vertex_no_candidates",
            )

        oprire = data.get("stop_reason")
        if oprire == "refusal":
            _urma_apelului("anthropic_refuz", 200, incercare + 1, inceput, model, scop)
            raise GenerationError("Anthropic refused the request", code="anthropic_refuz")
        finish_reason = _OPRIRI.get(oprire) if isinstance(oprire, str) else None
        if finish_reason is None:
            _urma_apelului("vertex_finish_reason_error", 200, incercare + 1, inceput, model, scop)
            raise GenerationError(
                f"Generation did not finish normally: {oprire if isinstance(oprire, str) else ''}",
                code="vertex_finish_reason_error",
            )

        text = "".join(
            bloc["text"]
            for bloc in continut
            if isinstance(bloc, dict)
            and bloc.get("type") == "text"
            and isinstance(bloc.get("text"), str)
        )
        folosit = data.get("usage") if isinstance(data.get("usage"), dict) else {}

        def _numar(camp: str) -> int:
            valoare = folosit.get(camp, 0)
            return valoare if isinstance(valoare, int) and not isinstance(valoare, bool) else 0

        intrare = _numar("input_tokens")
        scriere = _numar("cache_creation_input_tokens")
        citire = _numar("cache_read_input_tokens")
        iesire = _numar("output_tokens")
        geo_raspuns = folosit.get("inference_geo")
        if not (isinstance(geo_raspuns, str) and _CUVANT_20.fullmatch(geo_raspuns)):
            geo_raspuns = self.settings.anthropic_inference_geo
        return GenerationResult(
            text=text,
            usage=TokenUsage(
                prompt_tokens=intrare + scriere + citire,
                output_tokens=iesire,
                thought_tokens=0,
                cached_tokens=citire,
            ),
            provider=self.key,
            model=model,
            region="anthropic-" + geo_raspuns,
            finish_reason=finish_reason,
            # ×1,1 după setare (cererea), nu după răspuns — CI-276A-6.
            estimated_usd=cost_anthropic(
                intrare,
                scriere,
                citire,
                iesire,
                self._preturi,
                self.settings.anthropic_inference_geo,
            ),
        )

    async def transcribe_audio(
        self,
        audio_bytes: bytes,
        mime_type: str = "audio/webm",
    ) -> tuple[str, TokenUsage, Decimal]:
        raise GenerationError(
            "Motorul Anthropic nu transcrie audio", code="transcription_unsupported"
        )
