import base64
import binascii
import json
from decimal import Decimal
from functools import cached_property, lru_cache
from ipaddress import ip_network
from typing import Literal
from urllib.parse import urlsplit

from email_validator import EmailNotValidError, validate_email
from pydantic import AliasChoices, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CODRUT_", env_file=".env", extra="ignore")

    app_name: str = "Cody Platform"
    env: str = "development"
    database_url: str = "postgresql+asyncpg://codrut:codrut@localhost:5432/codrut"
    db_pool_size: int = Field(default=5, ge=1, le=50)
    db_max_overflow: int = Field(default=5, ge=0, le=50)
    db_pool_timeout_seconds: float = Field(default=10.0, ge=1.0, le=120.0)
    redis_url: str = "redis://localhost:6379/0"
    session_secret: SecretStr = Field(default=SecretStr("local-development-secret"))
    # Dedicated secret for signing task/invite links. Defaults to session_secret if not set.
    # Set this independently in prod so links survive session secret rotation.
    task_link_secret: SecretStr | None = None
    # Dedicated secret for campaign asset ownership markers. Defaults to the effective
    # task-link secret so existing deployments are not tied directly to session rotation.
    campaign_asset_signing_secret: SecretStr | None = None
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])
    docs_enabled: bool = True
    email_provider: str = "test"
    email_from_address: str = "no-reply@codrut.local"
    email_from_name: str = "Andrei Văcaru"
    email_legal_address: str = "Cody"
    email_brevo_api_key: SecretStr | None = None
    email_webhook_token: SecretStr | None = None
    email_suppression_fingerprint_secret: SecretStr | None = None
    email_smtp_host: str = "mailpit"
    email_smtp_port: int = 1025
    email_smtp_username: str | None = None
    email_smtp_password: SecretStr | None = None
    email_smtp_starttls: bool = False
    email_test_mode: bool = True
    email_brevo_sandbox_enabled: bool = False
    # Gard pentru mediul de proba: cand lista NU e goala, pleaca email DOAR catre
    # adresele din ea. Restul se opresc, fiecare cu motivul scris in jurnal si in
    # randul lui din email_sends — nu dispar tacut. Goala = fara restrictie, adica
    # exact purtarea de pana acum, deci productia nu se schimba.
    email_allowed_recipients: list[str] = Field(default_factory=list)
    email_daily_send_cap: int = Field(default=2000, ge=0)
    email_outbox_batch_size: int = Field(default=100, ge=1, le=1000)
    email_outbox_concurrency: int = Field(default=8, ge=1, le=32)
    campaign_recipient_archive_retention_days: int = Field(default=30, ge=1, le=365)
    campaign_recipient_delivery_reconciliation_days: int = Field(
        default=7,
        ge=1,
        le=90,
    )
    campaign_recipient_purge_enabled: bool = False
    campaign_delivery_tombstone_retention_days: int = Field(
        default=365,
        ge=30,
        le=3650,
    )
    email_suppression_review_days: int = Field(default=365, ge=30, le=3650)
    readiness_timeout_seconds: float = Field(default=3.0, ge=0.25, le=30.0)
    worker_heartbeat_key: str = "codrut:worker:heartbeat"
    worker_heartbeat_ttl_seconds: int = Field(default=30, ge=10, le=300)
    worker_max_jobs: int = Field(default=3, ge=1, le=20)
    outbox_backlog_max_pending: int = Field(default=5000, ge=1, le=1_000_000)
    outbox_backlog_max_age_seconds: int = Field(default=1800, ge=60, le=86_400)
    public_app_url: str = "http://localhost:3000"
    # Notificarea zilnică a replicii zilei (plicul 252): cheile VAPID numai pe probă; fără cheia
    # publică rutele spun `disponibila: false`, fără ambele worker-ul nu trimite nimic.
    push_vapid_public_key: str | None = None
    push_vapid_private_key: SecretStr | None = None
    push_vapid_subject: str | None = None
    campaign_asset_dir: str = "var/campaign-assets"
    campaign_asset_public_path: str = "/api/campaign-assets"
    campaign_asset_max_bytes: int = 5 * 1024 * 1024
    campaign_asset_max_width: int = Field(default=4096, ge=1, le=16_384)
    campaign_asset_max_height: int = Field(default=4096, ge=1, le=16_384)
    campaign_asset_max_pixels: int = Field(default=16_000_000, ge=1, le=100_000_000)
    api_request_max_bytes: int = 8 * 1024 * 1024
    security_headers_enabled: bool = True
    security_hsts_max_age_seconds: int = 31_536_000
    rate_limit_enabled: bool = False
    rate_limit_backend: Literal["noop", "redis"] = "noop"
    rate_limit_max_requests: int = 120
    rate_limit_ip_max_requests: int = Field(default=2000, ge=1, le=100_000)
    rate_limit_invite_exchange_max_requests: int = Field(default=2000, ge=1, le=10_000)
    rate_limit_window_seconds: int = 60
    rate_limit_trusted_proxies: list[str] = Field(default_factory=list)
    maintenance_mode: bool = False
    maintenance_bypass_token: SecretStr | None = None
    password_breach_check_enabled: bool = False
    password_breach_timeout_seconds: float = Field(default=1.5, ge=0.25, le=5.0)
    password_breach_api_url: str = "https://api.pwnedpasswords.com/range"  # noqa: S105
    local_auth_bypass: bool = False
    local_auth_trainer_email: str = "trainer@example.com"
    local_auth_participant_email: str = "participant@example.com"
    protected_result_guidance_b64: SecretStr | None = None
    generation_provider: str = "local"
    vertex_project_id: str = "codrut-cody"
    vertex_region: str = "europe-west4"
    vertex_credentials_path: str = "/etc/codrut/cody-vertex.json"
    # Plicul 278: conversația cu voce (Google Text-to-Speech, Chirp 3 HD, adresa UE). Aceleași
    # chei ca la Vertex. OPRITĂ implicit; pe probă o aprinde compose.test.yaml, pe live nu.
    tts_enabled: bool = False
    tts_endpoint: str = "https://eu-texttospeech.googleapis.com"
    tts_timeout_seconds: float = Field(default=10.0, ge=1, le=30)
    tts_max_litere: int = Field(default=3000, ge=100, le=4500)  # o cerere: cel mult 5.000 de octeți
    tts_litere_pe_om_pe_zi: int = Field(default=5000, ge=0)
    tts_litere_pe_zi_total: int = Field(default=30000, ge=0)
    tts_cache_dir: str = "/app/var/tts-cache"
    tts_cache_ore: int = Field(default=24, ge=1, le=168)
    tts_cache_max_mb: int = Field(default=200, ge=10, le=2000)
    # MODELUL SI PRETURILE MERG IMPREUNA. Cine schimba modelul schimba si cele patru preturi
    # de mai jos, si trece prin SPEC-CODY/UNELTE/LISTA-LA-SCHIMBAREA-MODELULUI.md, toate punctele.
    # Plicul 101: la comutarea din 19 septembrie preturile au ramas ale modelului vechi, iar
    # aplicatia a socotit de ~2,4 ori mai putin decat adevarul — inclusiv la plafonul care
    # opreste generarea.
    # FARA VALOARE IMPLICITA, dinadins — plicul 114, pasul 3.
    #
    # Pana azi scria aici `gemini-2.5-flash`: modelul care se retrage pe 16 octombrie 2026 si
    # care nu raspunde la destinatia europeana. `compose.prod.yaml` nu trece nicio setare Vertex,
    # deci in ziua in care productia ar fi chemat modelul ar fi pornit TACUT pe unul mort — nu la
    # pornire, ci la prima replica a unui om adevarat.
    #
    # Acum: cine nu-si spune modelul nu porneste, cu mesaj limpede. Mai bine se opreste la
    # pornire decat in fata omului.
    vertex_actor_model: str
    vertex_evaluator_model: str
    # Rezerva pentru transcriere, daca modelul principal nu o poate face — plicul 89.
    # Gol inseamna „fara rezerva", nu „modelul vechi".
    vertex_transcribe_fallback: str = ""
    vertex_timeout_seconds: int = Field(default=60, ge=5, le=300)
    # plicul 210 (P58): cât așteaptă omul nota de la replică, după actor; raportul de la
    # închidere rămâne pe limita de mai sus.
    vertex_timeout_evaluator_replica_seconds: int = Field(default=15, ge=5, le=300)
    vertex_max_output_tokens: int = Field(default=1024, ge=64, le=8192)
    # Evaluatorul are nevoie de mai mult decat actorul: pe langa concluzie si
    # recomandari trebuie sa incapa si blocul JSON cu scorurile, iar la Gemini 2.5
    # bugetul de gandire se scade din aceeasi alocare. Cu 1024 in total si 1024
    # rezervati gandirii, raspunsul se taia inainte de JSON si NIMIC nu se scria.
    vertex_max_output_tokens_evaluator: int = Field(default=3072, ge=64, le=8192)
    thinking_budget_actor: int = Field(default=0, ge=0, le=8192)
    thinking_budget_evaluator: int = Field(default=1024, ge=0, le=8192)
    # Preturile modelului pe care rulam, gemini-3.8-flash, in dolari pe milion de unitati
    # (pret public, verificat 20 septembrie 2026). Se dau si din mediu, cu prefixul CODRUT_,
    # ca sa nu ceara o comitere cand furnizorul schimba pretul — plicul 101.
    # MERG IMPREUNA CU MODELUL de mai sus: vezi
    # SPEC-CODY/UNELTE/LISTA-LA-SCHIMBAREA-MODELULUI.md.
    price_input_per_million_usd: Decimal = Decimal("0.75")
    price_cached_per_million_usd: Decimal = Decimal("0.075")
    price_output_per_million_usd: Decimal = Decimal("3.75")
    price_thought_per_million_usd: Decimal = Decimal("3.75")
    practice_trainer_direct_entry: bool = False

    # Despartirea actor/evaluator — plicul 112, decizia de arhitectura 7 (Andrei, 24 august).
    #
    # Stins, adica purtarea de azi: un singur apel, care face si personajul, si evaluarea.
    # Aprins: doua apeluri in paralel, fiecare cu materialul meseriei lui. Intoarcerea e
    # randul asta, nu o operatie.
    practice_two_calls: bool = False

    # Plicul 247 — nota vine în fundal: la jocul de rol cu două apeluri, replica personajului
    # pleacă la om imediat, iar nota se scrie după, o singură dată. false = drumul de dinainte,
    # neschimbat (întoarcere fără cod).
    practice_nota_in_fundal: bool = True

    # Plicul 312 — textul care apare treptat: la jocul de rol, răspunsul personajului vine pe
    # bucăți, pe ușa nouă `POST …/turns/treptat`. false = ușa nouă răspunde 404 și totul merge
    # ca azi (întoarcere fără cod). Nu apare în niciun compose: pe live nu se aprinde fără o
    # comitere.
    practice_text_treptat_enabled: bool = False

    # plicul 267 — la «o replică pe zi» răspunsul vine din fundal, fără anulare la 15 s;
    # false = drumul de dinainte, neschimbat (întoarcere fără cod). Exersarea nu-l citește.
    replica_zilei_raspuns_in_fundal: bool = True

    # plicul 298 — comutatorul „O replică pe zi” și al notificării ei de dimineață. OPRIT
    # implicit: pe live rămâne oprită chiar dacă trainerul alege cursul (`objective_catalog`)
    # pentru testul de cunoștințe. Pe probă îl aprinde infra/test/compose.test.yaml.
    # Testul de cunoștințe și obiectivele nu-l citesc.
    replica_zilei_enabled: bool = False

    # Tabelul de preturi PE MODEL — plicul 120.
    #
    # Pana azi exista o singura pereche de patru preturi. Cu doua modele in aceeasi replica
    # (actorul ieftin, evaluatorul scump) paza ar fi numarat gresit: cu preturile celui scump,
    # economia nu s-ar fi vazut deloc; cu ale celui ieftin, evaluatorul ar fi fost socotit de
    # trei ori mai ieftin decat e — chiar accidentul din 19 septembrie, cand plafonul Google
    # s-a atins intr-o zi.
    #
    # Forma: JSON, model -> [intrare, din cache, iesire, gandire], in dolari pe milion.
    # Se da din mediu, ca sa nu ceara o comitere cand furnizorul schimba pretul — lectia 101.
    prices_by_model: str = ""
    # Lista de motoare, în ordine — plicul 233 (fișa L5). Implicit numai motorul de azi:
    # cu un singur motor, aplicația se poartă exact ca înainte. Al doilea motor se pune
    # aici numai după „da”-ul lui Andrei (L5-P3/P4).
    generation_engines: str = "vertex"
    # Ocolirea temporară: după atâtea căderi LA RÂND, motorul e sărit atâtea secunde.
    generation_engine_skip_after_failures: int = Field(default=3, ge=1, le=20)
    generation_engine_skip_seconds: int = Field(default=300, ge=30, le=3600)
    # Al doilea motor: Claude prin Vertex, în UE — plicul 234 (fișa L5). FĂRĂ VALOARE
    # IMPLICITĂ, dinadins: se completează la L5-P3/P4, cu „da”-ul lui Andrei. Prețul lui
    # se dă tot prin `prices_by_model` (mai sus); fără preț, motorul nu pornește.
    claude_vertex_model: str = ""
    claude_vertex_region: str = ""
    # Rezerva Claude direct de la Anthropic și cursa — plicul 276 ([modele-strategie], Andrei,
    # 6 dec). Cursa e OPRITĂ implicit; pe live nu se poate aprinde (compose.prod.yaml nu are
    # rândurile). Modelul fără valoare implicită, dinadins (ca la 234).
    motor2_cursa_enabled: bool = False
    motor2_cursa_prag_actor_s: float = Field(default=5.0, ge=1.0, le=60.0)
    motor2_cursa_prag_profesor_s: float = Field(default=8.0, ge=1.0, le=60.0)
    motor2_cursa_si_json: bool = True
    # Scopurile la care pornește rezerva (276-C poate scoate unul fără cod nou).
    motor2_cursa_scopuri: str = "actor,evaluator,summary,coach"
    anthropic_model: str = ""
    anthropic_api_key_path: str = "/run/codrut-anthropic/cheie"
    anthropic_inference_geo: str = "global"
    anthropic_effort_actor: str = "low"
    anthropic_effort_evaluator: str = "medium"
    anthropic_timeout_seconds: int = Field(default=30, ge=5, le=120)
    anthropic_prices: str = ""
    biblioteca_path: str = Field(
        default="/opt/codrut-platform/BIBLIOTECA",
        validation_alias=AliasChoices("BIBLIOTECA_PATH", "biblioteca_path"),
    )

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: str | list[str]) -> list[str]:
        if isinstance(value, str):
            stripped = value.strip()
            if stripped.startswith("["):
                parsed = json.loads(stripped)
                if isinstance(parsed, list):
                    return [str(origin).strip() for origin in parsed if str(origin).strip()]
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    def recipient_is_allowed(self, email: str) -> bool:
        """Lista goala inseamna fara restrictie."""
        if not self.email_allowed_recipients:
            return True
        return email.strip().lower() in {
            adresa.strip().lower() for adresa in self.email_allowed_recipients if adresa.strip()
        }

    @field_validator("email_from_address", "email_from_name", "email_legal_address")
    @classmethod
    def normalize_email_identity(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Email sender identity values cannot be empty.")
        return normalized

    @field_validator("rate_limit_trusted_proxies", mode="before")
    @classmethod
    def parse_rate_limit_trusted_proxies(cls, value: str | list[str]) -> list[str]:
        if isinstance(value, str):
            stripped = value.strip()
            parsed = json.loads(stripped)
            if not isinstance(parsed, list):
                raise ValueError("Trusted proxies must be a JSON array.")
            if not all(isinstance(proxy, str) for proxy in parsed):
                raise ValueError("Trusted proxy entries must be strings.")
            value = [proxy.strip() for proxy in parsed if proxy.strip()]

        for proxy in value:
            if not isinstance(proxy, str):
                raise ValueError("Trusted proxy entries must be strings.")
            try:
                ip_network(proxy, strict=False)
            except ValueError as exc:
                raise ValueError(f"Invalid trusted proxy IP or network: {proxy}") from exc
        return value

    @model_validator(mode="after")
    def validate_production_safety(self) -> "Settings":
        if self.protected_result_guidance_b64 is not None:
            _ = self.protected_result_guidance
        peak_worker_connections = (
            self.email_outbox_concurrency + self.worker_max_jobs - 1
        )
        worker_pool_capacity = self.db_pool_size + self.db_max_overflow
        if peak_worker_connections > worker_pool_capacity:
            raise ValueError(
                "Worker concurrency can exceed its database pool: "
                "email_outbox_concurrency + worker_max_jobs - 1 must be no "
                "greater than db_pool_size + db_max_overflow."
            )
        if self.maintenance_mode:
            maintenance_token = (
                self.maintenance_bypass_token.get_secret_value().strip()
                if self.maintenance_bypass_token
                else ""
            )
            if len(maintenance_token) < 32:
                raise ValueError(
                    "Maintenance mode requires a bypass token with at least 32 characters."
                )
        if not self.is_production:
            return self
        if self.local_auth_bypass:
            raise ValueError("Local authentication bypass cannot be enabled in production.")
        if self.email_provider != "brevo":
            raise ValueError("Production email provider must be Brevo.")

        secrets = {
            "session": self.session_secret.get_secret_value().strip(),
            "task-link": (
                self.task_link_secret.get_secret_value().strip()
                if self.task_link_secret
                else ""
            ),
            "campaign-asset": (
                self.campaign_asset_signing_secret.get_secret_value().strip()
                if self.campaign_asset_signing_secret
                else ""
            ),
            "email-webhook": (
                self.email_webhook_token.get_secret_value().strip()
                if self.email_webhook_token
                else ""
            ),
            "email-suppression": (
                self.email_suppression_fingerprint_secret.get_secret_value().strip()
                if self.email_suppression_fingerprint_secret
                else ""
            ),
        }
        for purpose, secret in secrets.items():
            if len(secret) < 32:
                raise ValueError(
                    f"Production {purpose} secret must be independently configured "
                    "with at least 32 characters."
                )
        if len(set(secrets.values())) != len(secrets):
            raise ValueError("Production signing secrets must be distinct.")

        public_url = urlsplit(self.public_app_url)
        if public_url.scheme != "https" or not public_url.hostname:
            raise ValueError("Production public app URL must be an absolute HTTPS URL.")
        for origin in self.cors_origins:
            parsed_origin = urlsplit(origin)
            if parsed_origin.scheme != "https" or not parsed_origin.hostname:
                raise ValueError("Production CORS origins must be absolute HTTPS origins.")

        try:
            validate_email(self.email_from_address, check_deliverability=False)
        except EmailNotValidError as exc:
            raise ValueError("Production email sender address must be valid.") from exc
        brevo_api_key = (
            self.email_brevo_api_key.get_secret_value().strip()
            if self.email_brevo_api_key is not None
            else ""
        )
        if not brevo_api_key:
            raise ValueError("Production Brevo delivery requires an API key.")
        return self

    @property
    def is_production(self) -> bool:
        return self.env == "production"

    @property
    def effective_task_link_secret(self) -> str:
        """The secret used to sign task/invite link tokens."""
        if self.task_link_secret is not None:
            return self.task_link_secret.get_secret_value()
        return self.session_secret.get_secret_value()

    @property
    def effective_campaign_asset_signing_secret(self) -> str:
        """The secret used to derive campaign asset ownership markers."""
        if self.campaign_asset_signing_secret is not None:
            return self.campaign_asset_signing_secret.get_secret_value()
        return self.effective_task_link_secret

    @property
    def effective_email_suppression_fingerprint_secret(self) -> str:
        """The secret used for protected do-not-contact email fingerprints."""
        if self.email_suppression_fingerprint_secret is not None:
            return self.email_suppression_fingerprint_secret.get_secret_value().strip()
        return self.effective_task_link_secret.strip()

    @cached_property
    def protected_result_guidance(self) -> dict[str, dict[str, str]]:
        if self.protected_result_guidance_b64 is None:
            return {}
        encoded = self.protected_result_guidance_b64.get_secret_value().strip()
        if not encoded:
            return {}
        if len(encoded) > 200_000:
            raise ValueError("Protected result guidance is too large.")
        try:
            decoded = base64.b64decode(encoded, validate=True).decode("utf-8")
            payload = json.loads(decoded)
        except (binascii.Error, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("Protected result guidance must be valid base64 JSON.") from exc
        if not isinstance(payload, dict):
            raise ValueError("Protected result guidance must be a questionnaire map.")

        guidance: dict[str, dict[str, str]] = {}
        for questionnaire_key, dimensions in payload.items():
            if not isinstance(questionnaire_key, str) or not questionnaire_key.strip():
                raise ValueError("Protected result guidance questionnaire keys must be strings.")
            if not isinstance(dimensions, dict):
                raise ValueError("Protected result guidance dimensions must be a map.")
            normalized_dimensions: dict[str, str] = {}
            for dimension_id, content in dimensions.items():
                if (
                    not isinstance(dimension_id, str)
                    or not dimension_id.strip()
                    or not isinstance(content, str)
                    or not content.strip()
                ):
                    raise ValueError("Protected result guidance entries must be non-empty strings.")
                normalized_dimensions[dimension_id.strip()] = content.strip()
            guidance[questionnaire_key.strip()] = normalized_dimensions
        return guidance


@lru_cache
def get_settings() -> Settings:
    return Settings()
