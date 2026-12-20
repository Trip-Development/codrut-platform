from __future__ import annotations

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from codrut.modules.practice.models import OutcomeKind, SessionKind, SessionState, TurnRole


class PracticeConsentResponse(BaseModel):
    """Acordul la prima intrare — plicul 139. Textul vine de la server, cu codul omului în el."""

    acordat: bool
    cod: str
    titlu: str
    paragrafe: list[str]
    bifa: str
    amprenta: str


class PracticeConsentRequest(BaseModel):
    # amprenta textului pe care l-a văzut omul; dacă între timp textul s-a schimbat, se refuză
    amprenta: str


class PracticeSessionCreateRequest(BaseModel):
    project_id: UUID
    kind: SessionKind = SessionKind.roleplay
    scenario_id: UUID | None = None
    # Plicul 244: „Exersează pe obiectiv” — serverul ia alegerea curentă a omului.
    pe_obiectiv: bool = False


class PracticeTurnCreateRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=5000)


class PracticeSessionEndRequest(BaseModel):
    outcome_kind: OutcomeKind = OutcomeKind.good
    note: str | None = None


# Plicul 278-A: conversația cu voce. Ecranul cere bucata `nr`; serverul hotărăște ce se citește.
RolVoce = Literal["scena", "personaj", "profesor"]


class VoceStare(BaseModel):
    activa: bool


class PracticeTurnResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    session_id: UUID
    ordinal: int
    role: TurnRole
    text: str
    created_at: datetime
    # Plicul 247: nota profesorului e încă în lucru (vine în fundal).
    evaluare_vine: bool = False
    # Plicul 278-A: rolurile bucăților care se pot asculta, în ordinea `nr` (gol = fără voce).
    voce: list[RolVoce] = []


class PracticeSessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    program_settings_id: UUID
    participant_profile_id: UUID
    pack_id: UUID
    scenario_id: UUID | None = None
    kind: SessionKind
    state: SessionState
    started_at: datetime
    ended_at: datetime | None = None
    turn_count: int = 0
    prompt_version: str | None = None
    first_turn: PracticeTurnResponse | None = None
    # codul cu care Cody il stie pe om (`Fox 34`) — plicul 138; gol pana la prima sedinta
    cody_alias: str | None = None
    # plicul 312: ecranul poate cere replica pe bucăți (comutatorul aprins, jocul de rol)
    text_treptat: bool = False


class PracticeTurnSubmitResponse(BaseModel):
    participant_turn: PracticeTurnResponse
    actor_turn: PracticeTurnResponse | None = None
    session_state: SessionState = SessionState.open


class PracticeSessionDetailResponse(BaseModel):
    session: PracticeSessionResponse
    turns: list[PracticeTurnResponse]


class PointsEarnedItem(BaseModel):
    competency: str
    points: int


class PracticeSessionEndResponse(BaseModel):
    session: PracticeSessionResponse
    summary: str | None = None
    # plicul 177: cât a crescut Tabloul pe proiectul ședinței, pe competență (numai > 0)
    points_earned: list[PointsEarnedItem] = []


class PracticeStareSummaryResponse(BaseModel):
    status: str
    status_text: str
    prompt_version: str
    material_bytes: int
    provider: str
    model: str
    region: str
    sessions_today: int
    turns_today: int
    cached_turns: int = 0
    cache_percent: float = 0.0
    cost_today_usd: float = 0.0
    last_error: str | None = None


class PracticeTranscribeResponse(BaseModel):
    text: str
    estimated_usd: float = 0.0


class CompetencyDashboardItem(BaseModel):
    name: str
    level: str
    level_description: str
    color: str
    total_roleplays: int
    scores_70_count: int
    days_span_70: int
    distinct_days_70: int
    average_score: float
    why_not_higher: str
    # punctajul nou — plicul 165
    points: int = 0
    points_today: int = 0
    interlocutor_types: int = 0
    # plicul 177: nota de azi pe competență (pentru „încă X până la primele puncte”)
    best_score_today: int | None = None


class InsightMomentItem(BaseModel):
    id: str
    summary: str
    competency_name: str | None = None
    created_at: str


class SessionSampleItem(BaseModel):
    id: str
    real_weak: str | None = None
    real_improved: str | None = None
    invented_weak: str | None = None
    invented_improved: str | None = None
    created_at: str


class DashboardEmptyState(BaseModel):
    # plicul 98: de ce e gol tabloul omului fara nicio nota
    kind: Literal["neinscris", "neexersat"]
    title: str
    description: str


class PracticeDashboardResponse(BaseModel):
    participant_name: str
    # codul cu care Cody il stie pe om (`Fox 34`) — plicul 138; gol pana la prima sedinta
    cody_alias: str | None = None
    xp_today: int
    xp_daily_cap: int = 100
    xp_total: int
    streak_days: int
    # plicul 201: ședințele închise cu note, pe proiectul deschis, de la prima ședință
    sessions_completed: int = 0
    streak_bonus_pct: int
    evidence_ceiling: int
    # punctajul nou — plicul 165 (xp_* și evidence_ceiling rămân, dar nu se mai afișează)
    points_today: int = 0
    points_total: int = 0
    competencies: list[CompetencyDashboardItem]
    insight_moments: list[InsightMomentItem]
    session_samples: list[SessionSampleItem]
    empty_state: DashboardEmptyState | None = None



# ---- configurarea exersarii pe un proiect de training (plic 29, punctele 4 si 6) ----

class ThemeCompetencyItem(BaseModel):
    name: str
    description: str | None = None
    order_index: int = 0


class PracticeThemeItem(BaseModel):
    id: UUID
    name: str
    slug: str | None = None
    competencies: list[ThemeCompetencyItem] = Field(default_factory=list)
    has_knowledge_pack: bool = False
    scenario_count: int = 0
    usable: bool = False


class PracticeSetupRequest(BaseModel):
    theme_id: UUID
    # None inseamna „ia competentele temei" — adica bifate toate, cum sunt implicit.
    # O lista explicita inlocuieste selectia, inclusiv una goala.
    competencies: list[str] | None = None
    is_enabled: bool = True
    # „Verificam cat ai retinut" — plicul 128, partea E. `None` lasa neatinsa valoarea de acum
    # a proiectului; un proiect nou porneste STINS.
    quiz_enabled: bool | None = None
    # Cate sesiuni poate porni un om intr-o zi. Pana la plicul 35 numarul era ingropat
    # in configurare si nu se putea schimba decat in baza. `None` lasa neatinsa
    # valoarea de acum a proiectului.
    max_sessions_per_day: int | None = Field(default=None, ge=1, le=1000)
    # Lista de obiective de aplicare a proiectului — plicul 230. `None` lasă neatinsă legătura de
    # acum; o valoare trebuie să fie cheia unui catalog existent (ex. „comunicare-asertiva”).
    objective_catalog: str | None = None


class PracticeSetupResponse(BaseModel):
    project_id: UUID
    project_name: str
    project_type: str | None = None
    configured: bool
    is_enabled: bool
    theme_id: UUID | None = None
    theme_name: str | None = None
    competencies: list[ThemeCompetencyItem] = Field(default_factory=list)
    max_sessions_per_day: int | None = None
    quiz_enabled: bool = False
    objective_catalog: str | None = None


# ---- evolutia competentelor pe proiect (plic 29, punctul 2) ----

class EvolutionCompetencyItem(BaseModel):
    name: str
    test_in_average: float | None = None
    current_average: float | None = None
    test_out_average: float | None = None
    growth: float | None = None
    level: str
    level_description: str = ""
    color: str = ""
    scores_count: int = 0
    points: int = 0  # plicul 165; de la 166 = media oamenilor cu note
    # plicul 166 D: câți oameni au note la competență și câți sunt pe fiecare nivel
    people_count: int = 0
    levels_count: dict[str, int] = Field(default_factory=dict)


class EvolutionWeekPoint(BaseModel):
    week_start: str
    average: float
    scores_count: int


class EvolutionParticipantItem(BaseModel):
    participant_profile_id: UUID
    user_id: UUID | None = None
    full_name: str
    email: str | None = None
    # codul cu care Cody il stie pe om (`Fox 34`) — plicul 138; gol pana la prima sedinta
    cody_alias: str | None = None
    active: bool = True
    test_in_score: float | None = None
    test_out_score: float | None = None
    current_average: float | None = None
    sessions_count: int = 0
    closed_sessions_count: int = 0
    scores_count: int = 0


class PracticeEvolutionResponse(BaseModel):
    project_id: UUID
    project_name: str
    project_type: str | None = None
    participants_total: int
    participants_active: int
    test_in_completed: int | None = None
    test_out_enabled: bool = False
    test_pending_note: str
    competencies: list[EvolutionCompetencyItem] = Field(default_factory=list)
    weekly_average: list[EvolutionWeekPoint] = Field(default_factory=list)
    participants: list[EvolutionParticipantItem] = Field(default_factory=list)


# ---- camera de training: ecranul proiectului (plic 30) ----

class RoomCompetencyItem(BaseModel):
    name: str
    test_in: int = 0
    acum: int = 0
    test_out: int | None = None
    has_test_in: bool = False
    has_data: bool = False
    delta: int | None = None


class RoomQuizWeakSpot(BaseModel):
    name: str
    average: int


class RoomWeekPoint(BaseModel):
    week_start: str
    average: int
    scores_count: int


class RoomParticipantItem(BaseModel):
    participant_profile_id: UUID
    user_id: UUID | None = None
    full_name: str
    email: str | None = None
    # codul cu care Cody il stie pe om (`Fox 34`) — plicul 138; gol pana la prima sedinta
    cody_alias: str | None = None
    has_account: bool = False
    average_score: int = 0
    sessions_count: int = 0
    last_activity: str | None = None
    inactive: bool = True
    has_test_in: bool = False
    has_test_out: bool = False
    active_membership: bool = True


class PracticeRoomResponse(BaseModel):
    project_id: UUID
    project_name: str
    project_type: str | None = None
    theme_name: str | None = None
    practice_configured: bool = False
    starts_at: str | None = None
    due_at: str | None = None
    timeline_percent: float | None = None
    participants_total: int = 0
    average_score: int = 0
    sessions_total: int = 0
    inactive_count: int = 0
    test_in_completed: int = 0
    test_out_completed: int = 0
    active_count: int = 0
    recurrent_count: int = 0
    test_out_active: bool = False
    competencies: list[RoomCompetencyItem] = Field(default_factory=list)
    growth_ranking: list[RoomCompetencyItem] = Field(default_factory=list)
    quiz_weak_spots: list[RoomQuizWeakSpot] = Field(default_factory=list)
    weekly_average: list[RoomWeekPoint] = Field(default_factory=list)
    participants: list[RoomParticipantItem] = Field(default_factory=list)


# ---- pagina omului (plic 30, ecranul 2) ----

class PersonTheoryItem(BaseModel):
    name: str
    test_in: int | None = None
    test_out: int | None = None
    delta: int | None = None


class PersonEvidenceItem(BaseModel):
    name: str
    level: str
    level_description: str = ""
    color: str = ""
    average_score: float = 0
    sessions_count: int = 0
    scores_count: int = 0
    why_not_higher: str = ""
    # plicul 165
    points: int = 0
    interlocutor_types: int = 0


class PersonTextItem(BaseModel):
    id: UUID
    summary: str
    created_at: str


class PersonSampleItem(BaseModel):
    id: UUID
    real_weak: str | None = None
    real_improved: str | None = None
    invented_weak: str | None = None
    invented_improved: str | None = None
    created_at: str


class TrainerNoteItem(BaseModel):
    id: UUID
    note: str
    created_at: str


class TrainerNoteCreateRequest(BaseModel):
    note: str = Field(min_length=1, max_length=4000)


class PracticePersonResponse(BaseModel):
    project_id: UUID
    project_name: str
    participant_profile_id: UUID
    user_id: UUID | None = None
    full_name: str
    email: str | None = None
    has_account: bool = False
    duration_days: int | None = None
    test_in_average: int | None = None
    progress_average: int = 0
    test_out_average: int | None = None
    sessions_count: int = 0
    theory: list[PersonTheoryItem] = Field(default_factory=list)
    evidence: list[PersonEvidenceItem] = Field(default_factory=list)
    top_progress: list[PersonEvidenceItem] = Field(default_factory=list)
    weekly_average: list[RoomWeekPoint] = Field(default_factory=list)
    quiz_weak_spots: list[RoomQuizWeakSpot] = Field(default_factory=list)
    insight_moments: list[PersonTextItem] = Field(default_factory=list)
    trainer_recommendations: list[PersonTextItem] = Field(default_factory=list)
    session_samples: list[PersonSampleItem] = Field(default_factory=list)
    trainer_notes: list[TrainerNoteItem] = Field(default_factory=list)


# ---- invitatiile in forma de training (plic 30) ----

class TrainingInvitationItem(BaseModel):
    participant_profile_id: UUID
    full_name: str
    email: str | None = None
    # „Invitat" = i s-a facut contul. „A intrat" = si-a pus parola lui.
    invited: bool = False
    invited_at: str | None = None
    has_account: bool = False
    has_test_in: bool = False


class TrainingInvitationSendRequest(BaseModel):
    """Pe cine invita trainerul. Bifele din tabel."""

    participant_profile_ids: list[UUID]


class TrainingInvitationSendItem(BaseModel):
    """Ce s-a intamplat cu fiecare om, pe rand.

    `invite_url` e linkul prin care omul isi pune parola. Vine si cand emailul nu
    a intrat la coada: linkul e bun oricum, iar trainerul il poate copia. Se poate
    arata O SINGURA DATA, acum: in baza nu se pastreaza decat amprenta lui.

    `email_queued` inseamna ca emailul a intrat in coada, NU ca a ajuns la om.
    Plecarea propriu-zisa se intampla mai tarziu si poate esua acolo — de exemplu
    cu o cheie invalida la furnizor. De aceea campul nu se cheama `email_sent`.
    """

    participant_profile_id: UUID
    full_name: str | None = None
    email: str | None = None
    invite_url: str | None = None
    email_queued: bool = False
    error: str | None = None


# ---- obiectivele de aplicare (plicul 230, L1-P1) ----
# Numai ale omului, pentru el însuși: nicio rută de trainer/HR nu primește aceste date.


class PracticeObjectiveItem(BaseModel):
    id: UUID
    nr: int
    titlu: str
    situatie: str
    competente: list[str]
    semn_de_reusita: str


class PracticeObjectivesResponse(BaseModel):
    catalog: str | None = None
    catalog_name: str | None = None
    obiective: list[PracticeObjectiveItem] = Field(default_factory=list)


class PracticeObjectiveChooseRequest(BaseModel):
    objective_id: UUID


class PracticeObjectiveCurrent(BaseModel):
    obiectiv: PracticeObjectiveItem
    aleasa_la: datetime


class PracticeObjectiveHistoryItem(BaseModel):
    obiectiv_id: UUID
    titlu: str
    aleasa_la: datetime
    inlocuita_la: datetime | None = None


class PracticeObjectiveChoiceResponse(BaseModel):
    curent: PracticeObjectiveCurrent | None = None
    # pentru „săptămâna X din 8” (L1-P2)
    prima_alegere_la: datetime | None = None
    istoric: list[PracticeObjectiveHistoryItem] = Field(default_factory=list)


# ---- „O replică pe zi” (plicul 236, L2-P1): numai ale omului, pentru el însuși ----


class PracticeDailySituationItem(BaseModel):
    id: UUID
    text: str
    obiectiv_nr: int
    obiectiv_titlu: str
    rol_dativ: str | None = None  # plicul 286: „șefului”…; null = întrebarea fără rol


class PracticeDailyReplyToday(BaseModel):
    id: UUID | None = None  # plicul 278-A: ruta vocii cere replica după id
    situatie_id: UUID
    replica: str
    raspuns: str
    nota: float | None = None
    trimisa_la: datetime
    in_lucru: bool = False  # plicul 267: răspunsul profesorului vine din fundal
    voce: list[RolVoce] = []  # plicul 278-A


class PracticeDailyReplyResponse(BaseModel):
    situatie: PracticeDailySituationItem | None = None
    motiv: Literal["fara_obiective", "fara_situatii"] | None = None
    din_obiectivul_meu: bool = False
    azi: PracticeDailyReplyToday | None = None
    serie: int = 0


class PracticeDailyReplyRequest(BaseModel):
    situation_id: UUID
    replica: str


# ---- notificarea zilnică (plicul 252, L3-P2): numai ale omului; fără nume, email sau id-uri ----


class PracticeDailyReminderInfoResponse(BaseModel):
    disponibila: bool
    cheie_publica: str | None = None
    ore: list[int]


class PracticeDailyReminderEndpointRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    endpoint: str = Field(min_length=1, max_length=2048)


class PracticeDailyReminderSetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    endpoint: str = Field(min_length=1, max_length=2048)
    ora: int


class PracticeDailyReminderStateResponse(BaseModel):
    pornita: bool
    ora: int | None = None


# ---- testul de cunoștințe (plicul 282-A, C2-P2/P3) ----
# Schemele omului NU au niciun câmp de barem (literele corecte, explicațiile) — paza §A4.2;
# răspunsurile corecte apar numai în `PracticeKnowledgeReviewResponse`, după ultima fereastră.

KnowledgeMoment = Literal["inainte", "dupa", "sase_saptamani"]


class PracticeKnowledgeTestInfo(BaseModel):
    titlu: str
    n: int
    cel_mult_bife: int


class PracticeKnowledgeOpenItem(BaseModel):
    moment: KnowledgeMoment
    se_inchide_la: datetime
    se_inchide_la_local: str


class PracticeKnowledgeSentItem(BaseModel):
    moment: KnowledgeMoment
    trimis_la: datetime


class PracticeKnowledgeNextItem(BaseModel):
    moment: KnowledgeMoment
    se_deschide_la: datetime
    se_deschide_la_local: str


class PracticeKnowledgeScoreItem(BaseModel):
    moment: KnowledgeMoment
    x: int
    n: int


class PracticeKnowledgeStateResponse(BaseModel):
    test: PracticeKnowledgeTestInfo | None = None
    deschis: PracticeKnowledgeOpenItem | None = None
    trimis: list[PracticeKnowledgeSentItem] = Field(default_factory=list)
    urmatorul: PracticeKnowledgeNextItem | None = None
    scoruri: list[PracticeKnowledgeScoreItem] = Field(default_factory=list)
    corectura_de_la_local: str | None = None
    corectura_deschisa: bool = False


class PracticeKnowledgeOptionItem(BaseModel):
    litera: str
    text: str


class PracticeKnowledgeQuestionItem(BaseModel):
    nr: int
    text: str
    variante: list[PracticeKnowledgeOptionItem]


class PracticeKnowledgeQuestionsResponse(BaseModel):
    moment: KnowledgeMoment
    cel_mult_bife: int
    intrebari: list[PracticeKnowledgeQuestionItem]


class PracticeKnowledgeAnswerItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nr: int
    litere: list[str] = Field(max_length=4)


class PracticeKnowledgeSubmitRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    moment: KnowledgeMoment
    raspunsuri: list[PracticeKnowledgeAnswerItem] = Field(max_length=20)


class PracticeKnowledgeReviewOptionItem(BaseModel):
    litera: str
    text: str
    corecta: bool


class PracticeKnowledgeReviewQuestionItem(BaseModel):
    nr: int
    text: str
    explicatie: str | None = None
    variante: list[PracticeKnowledgeReviewOptionItem]
    bifate: str | None = None


class PracticeKnowledgeReviewResponse(BaseModel):
    intrebari: list[PracticeKnowledgeReviewQuestionItem]


class PracticeKnowledgeCourseItem(BaseModel):
    cheie: str
    nume: str


class PracticeKnowledgeTestItem(BaseModel):
    id: UUID
    titlu: str
    versiune: int
    activ: bool


class PracticeKnowledgeWindowItem(BaseModel):
    moment: KnowledgeMoment
    de_la: datetime | None = None
    pana_la: datetime
    de_la_local: str | None = None
    pana_la_local: str


class PracticeKnowledgeSettingsResponse(BaseModel):
    curs: str | None = None
    curs_nume: str | None = None
    cursuri: list[PracticeKnowledgeCourseItem] = Field(default_factory=list)
    teste: list[PracticeKnowledgeTestItem] = Field(default_factory=list)
    test_id: UUID | None = None
    test_folosit: UUID | None = None
    data: str | None = None
    ora: str | None = None
    zile: int
    sase_saptamani: bool
    are_raspunsuri: bool
    sase_blocat: bool
    ferestre: list[PracticeKnowledgeWindowItem] = Field(default_factory=list)


class PracticeKnowledgeSettingsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    curs: str | None = Field(default=None, max_length=100)
    test_id: UUID | None = None
    data: date | None = None
    ora: str | None = Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    zile: int = Field(default=1, ge=1, le=5)
    sase_saptamani: bool = False


# ---- testul de cunoștințe, scorurile pentru trainer (plicul 282-B, C2-P3) ----


class PracticeKnowledgeResultScoreItem(BaseModel):
    x: int
    n: int
    trimis_la: datetime


class PracticeKnowledgeResultPersonItem(BaseModel):
    participant_profile_id: UUID
    inainte: PracticeKnowledgeResultScoreItem | None = None
    dupa: PracticeKnowledgeResultScoreItem | None = None
    sase_saptamani: PracticeKnowledgeResultScoreItem | None = None


class PracticeKnowledgeResultGroupItem(BaseModel):
    moment: KnowledgeMoment
    trimis: int
    din: int
    media: float | None = None
    n: int


class PracticeKnowledgeResultTestItem(BaseModel):
    titlu: str
    versiune: int


class PracticeKnowledgeResultsResponse(BaseModel):
    are_ora: bool
    test: PracticeKnowledgeResultTestItem | None = None
    oameni: list[PracticeKnowledgeResultPersonItem] = Field(default_factory=list)
    grup: list[PracticeKnowledgeResultGroupItem] = Field(default_factory=list)
