from __future__ import annotations

import asyncio
import base64
import inspect
import json
import logging
import time
from decimal import Decimal
from pathlib import Path
from typing import Any, Protocol

import httpx
from google.auth.exceptions import TransportError
from google.auth.transport import (
    Request as GoogleAuthRequest,
)
from google.auth.transport import (
    Response as GoogleAuthResponse,
)
from google.oauth2 import service_account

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
from codrut.modules.practice.pricing import estimate_cost


class HttpxAuthResponse(GoogleAuthResponse):
    def __init__(self, response: httpx.Response) -> None:
        self._response = response

    @property
    def status(self) -> int:
        return self._response.status_code

    @property
    def headers(self) -> dict[str, str]:
        return dict(self._response.headers)

    @property
    def data(self) -> bytes:
        return self._response.content


class HttpxAuthRequest(GoogleAuthRequest):
    def __call__(
        self,
        url: str,
        method: str = "GET",
        body: bytes | None = None,
        headers: dict[str, str] | None = None,
        timeout: float | None = None,
        **kwargs: Any,
    ) -> GoogleAuthResponse:
        try:
            with httpx.Client(timeout=timeout or 10.0) as client:
                res = client.request(
                    method=method,
                    url=url,
                    content=body,
                    headers=headers,
                )
                return HttpxAuthResponse(res)
        except Exception as exc:
            raise TransportError(f"HTTP auth request failed: {exc}") from exc




logger = logging.getLogger("codrut.model")


def _urma_apelului(cod: str, http: int | str, incercari: int, inceput: float, model: str,
                   scop: str) -> None:
    """Un rând pe fiecare apel spre model care NU reușește — plicul 140.

    Numai ce trebuie ca să afli ce s-a întâmplat: codul, răspunsul HTTP, câte încercări, câte
    secunde, modelul și la ce folosea. Nimic din conversație — nici promptul, nici mesajele.
    """
    logger.warning(
        "model_apel_esuat cod=%s http=%s incercari=%d secunde=%.1f model=%s scop=%s",
        cod, http, incercari, time.monotonic() - inceput, model, scop,
    )


TRANSCRIBE_PROMPT = (
    "Ești un asistent specializat în transcrierea audio în text pentru limba română.\n"
    "Transcrie înregistrarea audio cu acuratețe maximă în limba română.\n"
    "Punctuația trebuie dedusă din intonație și pauze.\n"
    "Elimină bâlbele, repetițiile involuntare și sunetele de ezitare "
    "(„ăăă\", „îîî\", „mda\", „păi\").\n"
    "Păstrează doar textul curat și inteligibil. Nu adăuga comentarii, explicații sau "
    "note proprii. Returnează doar transcrierea.\n"
    # Plicul 170: fara regula asta, 2 secunde de ton ieseau transcrise „Buna ziua.", iar
    # tacerea si zgomotul „00:00" — si oprirea pe tacere le trimitea singure in conversatie,
    # ca replici ale omului. Vorbirea slaba NU are voie sa fie aruncata (controlorul, 3).
    "Numai dacă în înregistrare nu există deloc vorbire omenească (doar tăcere, zgomot, "
    "muzică sau un ton), răspunsul tău trebuie să fie complet gol: zero caractere. "
    "Nu scrie niciun cuvânt, nicio cifră, niciun marcaj de timp (de exemplu „00:00\"), "
    "nicio linie și niciun semn de punctuație. "
    "Vorbirea încetă sau neclară se transcrie, cât se înțelege."
)


class GenerationProvider(Protocol):
    async def generate(self, request: GenerationRequest) -> GenerationResult:
        """Generate content from the model according to the given request."""
        ...

    async def transcribe_audio(
        self,
        audio_bytes: bytes,
        mime_type: str = "audio/webm",
    ) -> tuple[str, TokenUsage, Decimal]:
        """Transcribe an audio recording into clean text using Gemini audio multimodal input."""
        ...


class LocalGenerationProvider:
    key = GenerationProviderKey.local

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.recorded_requests: list[GenerationRequest] = []
        # Plicul 312: pauza dintre cele trei bucăți ale fluxului local (0 = fără pauză).
        self.pauza_bucati_s: float = 0.0

    async def generate(self, request: GenerationRequest) -> GenerationResult:
        self.recorded_requests.append(request)
        prompt_words = sum(len(m.text.split()) for m in request.messages)
        if request.system_instruction:
            prompt_words += len(request.system_instruction.split())
        prompt_tokens = max(1, prompt_words)
        output_text = f"Local generation response for {request.purpose.value}."
        output_tokens = len(output_text.split())
        thought_tokens = 0

        usage = TokenUsage(
            prompt_tokens=prompt_tokens,
            output_tokens=output_tokens,
            thought_tokens=thought_tokens,
        )
        estimated_usd = estimate_cost(usage, self.settings)

        return GenerationResult(
            text=output_text,
            usage=usage,
            provider=self.key,
            model="local-mock",
            region="local",
            finish_reason="STOP",
            estimated_usd=estimated_usd,
        )

    async def generate_stream(self, request: GenerationRequest, la_delta) -> GenerationResult:
        """Ca `generate`, cu textul trimis în 3 bucăți — plicul 312 (motorul testelor)."""
        rezultat = await self.generate(request)
        text = rezultat.text
        n = len(text)
        bucati = (text[: n // 3], text[n // 3 : 2 * n // 3], text[2 * n // 3 :])
        for i, bucata in enumerate(bucati):
            if i:
                await asyncio.sleep(self.pauza_bucati_s)
            if bucata:
                r = la_delta(bucata)
                if inspect.isawaitable(r):
                    await r
        return rezultat

    async def transcribe_audio(
        self,
        audio_bytes: bytes,
        mime_type: str = "audio/webm",
    ) -> tuple[str, TokenUsage, Decimal]:
        text = "Mesaj transcris de probă local."
        usage = TokenUsage(prompt_tokens=50, output_tokens=10, thought_tokens=0, cached_tokens=0)
        return text, usage, Decimal("0.000040")


class VertexGenerationProvider:
    key = GenerationProviderKey.vertex

    def __init__(
        self,
        settings: Settings,
        credentials: service_account.Credentials,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.settings = settings
        self.credentials = credentials
        self._client = client
        self._auth_request = HttpxAuthRequest()

    def _get_access_token_sync(self) -> str:
        if not self.credentials.valid:
            self.credentials.refresh(self._auth_request)
        token = self.credentials.token
        if not token:
            raise GenerationError(
                "Unable to obtain valid Vertex AI access token",
                code="token_acquisition_failed",
            )
        return token

    async def _get_access_token(self) -> str:
        return await asyncio.to_thread(self._get_access_token_sync)

    def _select_model(self, purpose: GenerationPurpose) -> str:
        if purpose == GenerationPurpose.evaluator:
            return self.settings.vertex_evaluator_model
        return self.settings.vertex_actor_model

    # Adresa se construieste dupa FELUL destinatiei — plicul 86.
    #
    #   regiune punctuala (europe-west4 ...): https://<regiune>-aiplatform.googleapis.com
    #   multi-regiune (eu, us):               https://aiplatform.<loc>.rep.googleapis.com
    #
    # Partea `locations/<loc>` din cale e aceeasi la amandoua. Sursa: documentatia Google
    # „Deployments and endpoints", citata in SPEC-CODY/RAPOARTE/plic-84-raport.md. Pana la
    # plicul 86 exista doar prima forma: cu `eu` iesea `eu-aiplatform.googleapis.com`, iar
    # Google raspundea 400, „Invalid hostname" (masurat la plicul 85).
    #
    # Multi-regiunile sunt scrise explicit, nu ghicite. O destinatie necunoscuta pastreaza
    # forma veche: daca e gresita, cade zgomotos, nu merge tacut in alta parte.
    _MULTI_REGIUNI = ("eu", "us")

    def _build_url(self, model: str) -> str:
        region = self.settings.vertex_region
        project = self.settings.vertex_project_id
        gazda = (
            f"https://aiplatform.{region}.rep.googleapis.com"
            if region in self._MULTI_REGIUNI
            else f"https://{region}-aiplatform.googleapis.com"
        )
        return (
            f"{gazda}/v1/projects/{project}/"
            f"locations/{region}/publishers/google/models/{model}:generateContent"
        )

    def _build_payload(self, request: GenerationRequest) -> dict[str, Any]:
        contents: list[dict[str, Any]] = []
        for msg in request.messages:
            contents.append(
                {
                    "role": msg.role,
                    "parts": [{"text": msg.text}],
                }
            )

        payload: dict[str, Any] = {
            "contents": contents,
            "generationConfig": {
                "temperature": request.temperature,
                "maxOutputTokens": request.max_output_tokens,
                "thinkingConfig": {
                    "thinkingBudget": request.thinking_budget,
                },
            },
        }

        if request.response_mime_type is not None:
            payload["generationConfig"]["responseMimeType"] = request.response_mime_type

        if request.system_instruction is not None:
            payload["systemInstruction"] = {"parts": [{"text": request.system_instruction}]}

        return payload

    async def generate(self, request: GenerationRequest) -> GenerationResult:
        token = await self._get_access_token()
        model = self._select_model(request.purpose)
        url = self._build_url(model)
        payload = self._build_payload(request)

        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }

        client = self._client
        owns_client = False
        if client is None:
            client = httpx.AsyncClient(timeout=float(self.settings.vertex_timeout_seconds))
            owns_client = True

        # Cand furnizorul e aglomerat, mai incercam — plicul 63.
        #
        # Masurat pe 7 septembrie: sase din noua cereri au primit 429 intr-o fereastra de
        # sase minute, iar omul a vazut „Nu am putut trimite mesajul" de fiecare data.
        # Cererea se trimitea O SINGURA DATA. Un refuz de o secunda inseamna o replica
        # pierduta definitiv, si o sesiune de antrenament rupta la mijloc.
        #
        # Pauzele sunt scurte dinadins: omul asteapta in fata ecranului.
        PAUZE = (2.0, 5.0)
        response = None
        inceput = time.monotonic()
        scop = request.purpose.value
        try:
            for incercare in range(len(PAUZE) + 1):
                try:
                    response = await client.post(url, json=payload, headers=headers)
                except Exception as exc:
                    _urma_apelului("vertex_network_error", type(exc).__name__, incercare + 1,
                                   inceput, model, scop)
                    raise GenerationError(
                        f"Vertex AI network request failed: {type(exc).__name__}",
                        code="vertex_network_error",
                    ) from exc

                if response.status_code not in (429, 503):
                    break
                if incercare < len(PAUZE):
                    await asyncio.sleep(PAUZE[incercare])
        finally:
            # Plicul 210: clientul se închide și când apelul e anulat de limita profesorului.
            if owns_client:
                await client.aclose()

        if response.status_code in (429, 503):
            _urma_apelului("vertex_rate_limited", response.status_code, len(PAUZE) + 1,
                           inceput, model, scop)
            # Cod separat dinadins: interfata trebuie sa poata spune „e aglomerat,
            # incearca din nou", nu „nu am putut trimite".
            raise GenerationError(
                f"Vertex AI is busy (HTTP {response.status_code}) after "
                f"{len(PAUZE) + 1} tries",
                code="vertex_rate_limited",
                http_status=response.status_code,
            )

        if response.status_code != 200:
            _urma_apelului("vertex_http_error", response.status_code, incercare + 1,
                           inceput, model, scop)
            raise GenerationError(
                f"Vertex AI returned HTTP {response.status_code}",
                code="vertex_http_error",
                http_status=response.status_code,
            )

        try:
            data = response.json()
        except Exception as exc:
            raise GenerationError(
                "Invalid JSON response from Vertex AI",
                code="vertex_invalid_json",
            ) from exc

        candidates = data.get("candidates")
        if not candidates or not isinstance(candidates, list):
            raise GenerationError(
                "No candidates returned from Vertex AI",
                code="vertex_no_candidates",
            )

        candidate = candidates[0]
        finish_reason = candidate.get("finishReason", "")
        if finish_reason not in ("STOP", "MAX_TOKENS"):
            raise GenerationError(
                f"Generation did not finish normally: {finish_reason}",
                code="vertex_finish_reason_error",
            )

        parts = candidate.get("content", {}).get("parts", [])
        text = "".join(part.get("text", "") for part in parts if isinstance(part, dict))

        usage_metadata = data.get("usageMetadata", {})
        prompt_tokens = usage_metadata.get("promptTokenCount", 0)
        output_tokens = usage_metadata.get("candidatesTokenCount", 0)
        thought_tokens = usage_metadata.get("thoughtsTokenCount", 0)
        cached_tokens = usage_metadata.get("cachedContentTokenCount", 0)

        usage = TokenUsage(
            prompt_tokens=prompt_tokens,
            output_tokens=output_tokens,
            thought_tokens=thought_tokens,
            cached_tokens=cached_tokens,
        )
        estimated_usd = estimate_cost(usage, self.settings, model=model)

        return GenerationResult(
            text=text,
            usage=usage,
            provider=self.key,
            model=model,
            region=self.settings.vertex_region,
            finish_reason=finish_reason,
            estimated_usd=estimated_usd,
        )

    def _build_url_flux(self, model: str) -> str:
        """Adresa fluxului — plicul 312: aceeași cu `_build_url`, cu `:streamGenerateContent`."""
        baza = self._build_url(model)
        return baza[: -len(":generateContent")] + ":streamGenerateContent?alt=sse"

    async def generate_stream(self, request: GenerationRequest, la_delta) -> GenerationResult:
        """Ca `generate`, dar răspunsul vine pe bucăți: `la_delta(text)` la fiecare — plicul 312.

        Întoarce același `GenerationResult` ca `generate`: textul întreg, `usageMetadata` și
        `finishReason` din ultima bucată care le are, costul pe aceeași regulă. Reîncercările
        (429, 503; 2 s, 5 s) numai înainte de primul octet. O singură limită de timp pe
        încercare, de la trimiterea cererii până la ultimul rând al fluxului (CI-312-4).
        """
        token = await self._get_access_token()
        model = self._select_model(request.purpose)
        url = self._build_url_flux(model)
        payload = self._build_payload(request)
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }

        client = self._client
        owns_client = False
        if client is None:
            client = httpx.AsyncClient(timeout=float(self.settings.vertex_timeout_seconds))
            owns_client = True

        PAUZE = (2.0, 5.0)
        inceput = time.monotonic()
        scop = request.purpose.value
        stare = {"cod": 0}
        try:
            for incercare in range(len(PAUZE) + 1):
                try:
                    async with asyncio.timeout(float(self.settings.vertex_timeout_seconds)):
                        async with client.stream(
                            "POST", url, json=payload, headers=headers
                        ) as response:
                            stare["cod"] = response.status_code
                            if response.status_code == 200:
                                return await self._citeste_fluxul(
                                    response, la_delta, model, inceput, scop, incercare + 1
                                )
                            if response.status_code not in (429, 503):
                                _urma_apelului("vertex_http_error", response.status_code,
                                               incercare + 1, inceput, model, scop)
                                raise GenerationError(
                                    f"Vertex AI returned HTTP {response.status_code}",
                                    code="vertex_http_error",
                                    http_status=response.status_code,
                                )
                except GenerationError:
                    raise
                except TimeoutError as exc:
                    _urma_apelului("vertex_stream_intrerupt", "limita", incercare + 1,
                                   inceput, model, scop)
                    raise GenerationError(
                        "Vertex AI stream exceeded the time limit",
                        code="vertex_stream_intrerupt",
                    ) from exc
                except Exception as exc:
                    _urma_apelului("vertex_network_error", type(exc).__name__, incercare + 1,
                                   inceput, model, scop)
                    raise GenerationError(
                        f"Vertex AI network request failed: {type(exc).__name__}",
                        code="vertex_network_error",
                    ) from exc
                if incercare < len(PAUZE):
                    await asyncio.sleep(PAUZE[incercare])
        finally:
            if owns_client:
                await client.aclose()

        _urma_apelului("vertex_rate_limited", stare["cod"], len(PAUZE) + 1, inceput, model, scop)
        raise GenerationError(
            f"Vertex AI is busy (HTTP {stare['cod']}) after {len(PAUZE) + 1} tries",
            code="vertex_rate_limited",
            http_status=stare["cod"],
        )

    async def _citeste_fluxul(
        self, response, la_delta, model: str, inceput: float, scop: str, incercari: int
    ) -> GenerationResult:
        def intrerupt(motiv: str) -> GenerationError:
            _urma_apelului("vertex_stream_intrerupt", motiv, incercari, inceput, model, scop)
            return GenerationError(
                f"Vertex AI stream was interrupted ({motiv})", code="vertex_stream_intrerupt"
            )

        texte: list[str] = []
        usage_metadata: dict[str, Any] = {}
        finish_reason = ""
        a_avut_candidati = False
        async for rand in response.aiter_lines():
            if not rand.startswith("data:"):
                continue
            try:
                data = json.loads(rand[len("data:"):].strip())
            except ValueError as exc:
                raise intrerupt("json") from exc
            if not isinstance(data, dict):
                raise intrerupt("json")
            if isinstance(data.get("usageMetadata"), dict):
                usage_metadata = data["usageMetadata"]
            candidates = data.get("candidates")
            if not candidates or not isinstance(candidates, list):
                continue
            a_avut_candidati = True
            candidate = candidates[0]
            parts = (candidate.get("content") or {}).get("parts", [])
            delta = "".join(
                part.get("text", "") for part in parts if isinstance(part, dict)
            )
            if delta:
                texte.append(delta)
                rezultat = la_delta(delta)
                if inspect.isawaitable(rezultat):
                    await rezultat
            if candidate.get("finishReason"):
                finish_reason = candidate["finishReason"]

        if not a_avut_candidati:
            raise GenerationError(
                "No candidates returned from Vertex AI", code="vertex_no_candidates"
            )
        if not finish_reason:
            raise intrerupt("fara_final")
        if finish_reason not in ("STOP", "MAX_TOKENS"):
            raise GenerationError(
                f"Generation did not finish normally: {finish_reason}",
                code="vertex_finish_reason_error",
            )

        usage = TokenUsage(
            prompt_tokens=usage_metadata.get("promptTokenCount", 0),
            output_tokens=usage_metadata.get("candidatesTokenCount", 0),
            thought_tokens=usage_metadata.get("thoughtsTokenCount", 0),
            cached_tokens=usage_metadata.get("cachedContentTokenCount", 0),
        )
        return GenerationResult(
            text="".join(texte),
            usage=usage,
            provider=self.key,
            model=model,
            region=self.settings.vertex_region,
            finish_reason=finish_reason,
            estimated_usd=estimate_cost(usage, self.settings, model=model),
        )

    async def transcribe_audio(
        self,
        audio_bytes: bytes,
        mime_type: str = "audio/webm",
    ) -> tuple[str, TokenUsage, Decimal]:
        token = await self._get_access_token()
        b64_audio = base64.b64encode(audio_bytes).decode("utf-8")
        clean_mime = mime_type.split(";")[0].strip() or "audio/webm"

        payload = {
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {
                            "inlineData": {
                                "mimeType": clean_mime,
                                "data": b64_audio,
                            }
                        },
                        {
                            "text": TRANSCRIBE_PROMPT,
                        },
                    ],
                }
            ],
            "generationConfig": {
                "temperature": 0.0,
                "maxOutputTokens": 2048,
            },
        }

        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }

        # Rezervele nu se mai scriu de mana — plicul 89 (punctul 2b din plicul 70).
        #
        # Aici erau doua modele din familia 2.5, scrise in cod: se retrag pe 16
        # octombrie si nu raspund la destinatia `eu`, pe care rulam. Acum rezerva e tot o
        # setare, goala implicit — adica fara rezerva, nu un model pus de altcineva.
        models_to_try = [
            m
            for m in (self.settings.vertex_actor_model, self.settings.vertex_transcribe_fallback)
            if m
        ]
        seen: set[str] = set()
        candidate_models = [m for m in models_to_try if not (m in seen or seen.add(m))]

        client = self._client
        owns_client = False
        if client is None:
            client = httpx.AsyncClient(timeout=float(self.settings.vertex_timeout_seconds))
            owns_client = True

        last_exc: Exception | None = None
        inceput = time.monotonic()
        ultimul_http: int | str = "-"
        try:
            for model in candidate_models:
                url = self._build_url(model)
                try:
                    response = await client.post(url, json=payload, headers=headers)
                    if response.status_code != 200:
                        ultimul_http = response.status_code
                        continue
                    data = response.json()
                    candidates = data.get("candidates")
                    if not candidates:
                        continue
                    parts = candidates[0].get("content", {}).get("parts", [])
                    text = "".join(
                        part.get("text", "") for part in parts if isinstance(part, dict)
                    ).strip()

                    usage_metadata = data.get("usageMetadata", {})
                    prompt_tokens = usage_metadata.get("promptTokenCount", 0)
                    output_tokens = usage_metadata.get("candidatesTokenCount", 0)
                    thought_tokens = usage_metadata.get("thoughtsTokenCount", 0)
                    cached_tokens = usage_metadata.get("cachedContentTokenCount", 0)

                    usage = TokenUsage(
                        prompt_tokens=prompt_tokens,
                        output_tokens=output_tokens,
                        thought_tokens=thought_tokens,
                        cached_tokens=cached_tokens,
                    )
                    cost_usd = estimate_cost(usage, self.settings, model=model)
                    return text, usage, cost_usd
                except Exception as exc:
                    last_exc = exc
                    ultimul_http = type(exc).__name__
                    continue
        finally:
            if owns_client:
                await client.aclose()

        _urma_apelului("transcription_failed", ultimul_http, len(candidate_models), inceput,
                       ",".join(candidate_models) or "-", "transcriere")
        raise GenerationError(
            # numai tipul erorii, nu textul ei — plicul 220
            f"Transcription failed across models: "
            f"{type(last_exc).__name__ if last_exc else '-'}",
            code="transcription_failed",
        )


def build_generation_provider(
    settings: Settings,
    client: httpx.AsyncClient | None = None,
) -> GenerationProvider:
    """Build and initialize the configured generation provider."""
    if settings.generation_provider == "local":
        return LocalGenerationProvider(settings)

    if settings.generation_provider == "vertex":
        # Plicul 233: lista de motoare se citește întâi, înainte de cheie.
        from codrut.modules.practice import motoare

        lista = motoare.citeste_lista(settings)
        cred_path = Path(settings.vertex_credentials_path)
        if not cred_path.is_file():
            raise DomainError(
                f"Vertex credentials file not found at: {settings.vertex_credentials_path}",
                code="credentials_missing",
            )
        try:
            credentials = service_account.Credentials.from_service_account_file(
                str(cred_path),
                scopes=["https://www.googleapis.com/auth/cloud-platform"],
            )
        except Exception as exc:
            raise DomainError(
                "Failed to load Vertex credentials file",
                code="credentials_invalid",
            ) from exc
        from codrut.modules.practice.cursa_motoare import cu_cursa  # plicul 276

        if len(lista) == 1:
            # Un singur motor: exact obiectul de azi, nu un lanț cu un motor.
            if lista[0] == "vertex":
                return cu_cursa(
                    VertexGenerationProvider(settings, credentials=credentials, client=client),
                    settings, lista,
                )
            return cu_cursa(motoare.CONSTRUCTORI[lista[0]](settings, credentials, client),
                            settings, lista)
        return cu_cursa(motoare.ComutareMotoare(
            [(nume, motoare.CONSTRUCTORI[nume](settings, credentials, client)) for nume in lista],
            settings,
        ), settings, lista)

    raise DomainError(
        f"Unsupported generation provider: {settings.generation_provider}",
        code="invalid_provider",
    )
