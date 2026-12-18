from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from codrut.core.database import Base, TimestampMixin, utcnow


class KnowledgePackState(StrEnum):
    draft = "draft"
    approved = "approved"
    frozen = "frozen"


class ScenarioState(StrEnum):
    draft = "draft"
    piloted = "piloted"
    validated = "validated"


class ProgramMode(StrEnum):
    training = "training"
    course = "course"


class SessionKind(StrEnum):
    roleplay = "roleplay"
    coaching = "coaching"
    knowledge = "knowledge"
    research = "research"


class SessionState(StrEnum):
    open = "open"
    closed = "closed"


class TurnRole(StrEnum):
    participant = "participant"
    actor = "actor"
    system = "system"


class OutcomeKind(StrEnum):
    good = "good"
    bad = "bad"
    turn_limit = "turn_limit"
    safety_stop = "safety_stop"


class CreatorNoteState(StrEnum):
    new = "new"
    accepted = "accepted"
    rejected = "rejected"
    applied = "applied"


class BudgetReservationState(StrEnum):
    reserved = "reserved"
    settled = "settled"
    released = "released"


class PracticeTheme(TimestampMixin, Base):
    __tablename__ = "practice_themes"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    slug: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class PracticeCompetency(TimestampMixin, Base):
    __tablename__ = "practice_competencies"
    __table_args__ = (
        UniqueConstraint("theme_id", "slug", name="uq_practice_competencies_theme_id_slug"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    theme_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("practice_themes.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    slug: Mapped[str] = mapped_column(String(255), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    level_1: Mapped[str | None] = mapped_column(Text, nullable=True)
    level_2: Mapped[str | None] = mapped_column(Text, nullable=True)
    level_3: Mapped[str | None] = mapped_column(Text, nullable=True)
    order_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class PracticeKnowledgePack(TimestampMixin, Base):
    __tablename__ = "practice_knowledge_packs"
    __table_args__ = (
        UniqueConstraint(
            "theme_id",
            "version",
            name="uq_practice_knowledge_packs_theme_id_version",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    theme_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("practice_themes.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    state: Mapped[KnowledgePackState] = mapped_column(
        Enum(KnowledgePackState),
        nullable=False,
        default=KnowledgePackState.draft,
    )
    checksum: Mapped[str] = mapped_column(String(255), nullable=False)
    manifest: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    content_uri: Mapped[str] = mapped_column(Text, nullable=False)
    word_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    approved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    approved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )


class PracticeScenario(TimestampMixin, Base):
    __tablename__ = "practice_scenarios"
    __table_args__ = (
        UniqueConstraint(
            "theme_id",
            "slug",
            "version",
            name="uq_practice_scenarios_theme_slug_version",
        ),
        CheckConstraint(
            "difficulty >= 1 AND difficulty <= 5",
            name="ck_practice_scenarios_difficulty",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    theme_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("practice_themes.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    slug: Mapped[str] = mapped_column(String(255), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    state: Mapped[ScenarioState] = mapped_column(
        Enum(ScenarioState),
        nullable=False,
        default=ScenarioState.draft,
    )
    difficulty: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    shared_brief: Mapped[str] = mapped_column(Text, nullable=False)
    roles: Mapped[dict] = mapped_column(JSONB, nullable=False)
    exits: Mapped[dict] = mapped_column(JSONB, nullable=False)
    criteria: Mapped[dict] = mapped_column(JSONB, nullable=False)
    debrief_questions: Mapped[dict | list] = mapped_column(JSONB, nullable=False)
    max_turns: Mapped[int] = mapped_column(Integer, nullable=False, default=20)


class PracticeProgramSettings(TimestampMixin, Base):
    __tablename__ = "practice_program_settings"
    __table_args__ = (
        UniqueConstraint("project_id", name="uq_practice_program_settings_project_id"),
        CheckConstraint("training_days BETWEEN 1 AND 5", name="training_days"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # Unicitatea o apara `uq_practice_program_settings_project_id`, din `__table_args__` — plicul
    # 133. Aici era scrisa a doua oara (`unique=True`), iar `alembic check` cerea un index unic pe
    # care nicio migrare nu-l facuse. Constrangerea ramane si apara exact la fel.
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("company_projects.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    mode: Mapped[ProgramMode] = mapped_column(
        Enum(ProgramMode),
        nullable=False,
    )
    theme_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("practice_themes.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    active_pack_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("practice_knowledge_packs.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # „Verificam cat ai retinut" — stins la ORICE proiect, pana il aprinde trainerul.
    #
    # Plicul 128, partea E, hotararea lui Andrei din 22 septembrie: „La proiectul Michelin,
    # partea de «verificam cat ai retinut» trebuie sa fie inaccesibila, la fel ca cercetare.
    # Trebuie sa fie activa doar la cursuri, nu la team coaching, unde nu predau nimic."
    #
    # Implicit STINS, dinadins: un proiect nou nu are de unde sa stie daca e curs. Cine preda
    # ceva il aprinde; cine nu, nu se gandeste niciodata la el.
    quiz_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    max_turns_per_session: Mapped[int] = mapped_column(Integer, nullable=False, default=20)
    max_sessions_per_day: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    max_chars_per_turn: Mapped[int] = mapped_column(Integer, nullable=False, default=1200)
    turn_retention_days: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    usd_cap_per_participant: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False,
        default=Decimal("3.00"),
    )
    # Lista de obiective de aplicare a proiectului (plicul 230): cheia unui catalog din
    # `practice_objectives`. Gol = proiectul nu are obiective (toate proiectele de dinainte).
    objective_catalog: Mapped[str | None] = mapped_column(String(100), nullable=True)
    # Plicul 279 (C2-P1): testul de cunoștințe înainte/după. Hotărârile lui Andrei din 6 dec
    # ([chestionar-cand] 11:06, [chestionar-intrebari-asertiv] 11:08). Nimic din acestea nu
    # ajunge la model.
    training_starts_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    training_days: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, default=1, server_default=text("1")
    )
    knowledge_test_six_weeks: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    knowledge_test_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(
            "practice_knowledge_tests.id", ondelete="RESTRICT",
            name="fk_practice_program_settings_knowledge_test",
        ),
        nullable=True,
        index=True,
    )


class PracticeSession(TimestampMixin, Base):
    __tablename__ = "practice_sessions"
    __table_args__ = (
        Index(
            "ix_practice_sessions_participant_started",
            "participant_profile_id",
            text("started_at DESC"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    program_settings_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("practice_program_settings.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    participant_profile_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("participant_profiles.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    pack_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("practice_knowledge_packs.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    scenario_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("practice_scenarios.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    kind: Mapped[SessionKind] = mapped_column(
        Enum(SessionKind),
        nullable=False,
    )
    state: Mapped[SessionState] = mapped_column(
        Enum(SessionState),
        nullable=False,
        default=SessionState.open,
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        server_default=func.now(),
        nullable=False,
    )
    ended_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    turn_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    prompt_version: Mapped[str | None] = mapped_column(String(50), nullable=True)
    # Plicul 244: sesiunea pornită „pe obiectiv” rămâne pe obiectivul cu care a pornit.
    objective_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("practice_objectives.id", ondelete="RESTRICT"),
        index=True,
        nullable=True,
    )


class PracticeTurn(TimestampMixin, Base):
    __tablename__ = "practice_turns"
    __table_args__ = (
        UniqueConstraint("session_id", "ordinal", name="uq_practice_turns_session_id_ordinal"),
        # Plicul 247: numele final îl dă convenția — ck_practice_turns_evaluare_stare.
        CheckConstraint("evaluare_stare IN ('vine','gata','lipsa')", name="evaluare_stare"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("practice_sessions.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    ordinal: Mapped[int] = mapped_column(Integer, nullable=False)
    role: Mapped[TurnRole] = mapped_column(
        Enum(TurnRole),
        nullable=False,
    )
    text: Mapped[str] = mapped_column(Text, nullable=False)
    # Cele doua bucati ale replicii, la despartirea actor/evaluator — plicul 117.
    #
    # `text` ramane textul LIPIT, cel care se afiseaza si pe care se sprijina drumul cu un
    # singur apel. Coloanele astea doua se umplu numai la doua apeluri, si servesc la un singur
    # lucru: fiecare apel isi citeste in istoric NUMAI bucata lui.
    #
    # De ce conteaza: doua incercari de despartire au esuat la fel — evaluatorul juca scena,
    # actorul dadea note. Cauza nu era promptul, ci istoricul: amandoua apelurile primeau
    # aceeasi lista de mesaje, facuta din textul lipit, deci fiecare isi citea, ca fiind a lui,
    # si munca celuilalt.
    text_actor: Mapped[str | None] = mapped_column(Text, nullable=True)
    text_evaluator: Mapped[str | None] = mapped_column(Text, nullable=True)
    prompt_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cached_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True, default=0)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    thought_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Costul ADEVARAT al replicii, in dolari — plicul 120.
    #
    # Coloanele de unitati de mai sus tin NUMAI apelul actorului. La doua apeluri, unitatile
    # evaluatorului nu se salvau nicaieri, deci socoteala zilei le pierdea cu totul — pe langa
    # faptul ca le-ar fi socotit la pretul gresit. Aici sta suma reala, fiecare apel la pretul
    # modelului lui, asa cum a fost decontata la buget.
    cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(12, 6), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=False,
    )
    # Plicul 247: NULL = drumul vechi; vine = nota e în lucru; gata = scrisă; lipsa = profesorul
    # a căzut.
    evaluare_stare: Mapped[str | None] = mapped_column(String(8), nullable=True)

    @property
    def evaluare_vine(self) -> bool:
        """Nota e încă în lucru — numai cât e plauzibil s-o mai aștepte ecranul (plicul 247).

        Un rând rămas „vine” după o repornire a serverului nu ține ecranul la nesfârșit: după
        limita profesorului + 30 s, nu mai „vine”.
        """
        if self.evaluare_stare != "vine" or self.created_at is None:
            return False
        from codrut.core.config import get_settings

        cat = get_settings().vertex_timeout_evaluator_replica_seconds + 30
        creat = self.created_at
        if creat.tzinfo is None:
            creat = creat.replace(tzinfo=UTC)
        return datetime.now(UTC) - creat < timedelta(seconds=cat)


class PracticeOutcome(TimestampMixin, Base):
    __tablename__ = "practice_outcomes"
    __table_args__ = (UniqueConstraint("session_id", name="uq_practice_outcomes_session_id"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # Unicitatea o apara `uq_practice_outcomes_session_id`, din `__table_args__` — plicul 133.
    # Aceeasi dublura ca la `PracticeProgramSettings.project_id`: constrangerea ramane.
    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("practice_sessions.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    kind: Mapped[OutcomeKind] = mapped_column(
        Enum(OutcomeKind),
        nullable=False,
    )
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


class PracticeFeedback(TimestampMixin, Base):
    __tablename__ = "practice_feedback"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("practice_sessions.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    competency_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("practice_competencies.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    criterion: Mapped[str] = mapped_column(Text, nullable=False)
    passed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    quote: Mapped[str] = mapped_column(Text, nullable=False)
    quote_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    suggestion: Mapped[str | None] = mapped_column(Text, nullable=True)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=False,
    )


class PracticeSessionSample(TimestampMixin, Base):
    __tablename__ = "practice_session_samples"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("practice_sessions.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    real_weak: Mapped[str | None] = mapped_column(Text, nullable=True)
    real_improved: Mapped[str | None] = mapped_column(Text, nullable=True)
    invented_weak: Mapped[str | None] = mapped_column(Text, nullable=True)
    invented_improved: Mapped[str | None] = mapped_column(Text, nullable=True)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=False,
    )


class PracticeCreatorNote(TimestampMixin, Base):
    __tablename__ = "practice_creator_notes"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    author_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    session_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("practice_sessions.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)
    note: Mapped[str] = mapped_column(Text, nullable=False)
    state: Mapped[CreatorNoteState] = mapped_column(
        Enum(CreatorNoteState),
        nullable=False,
        default=CreatorNoteState.new,
    )
    applied_pack_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("practice_knowledge_packs.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )


class PracticeBudgetReservation(TimestampMixin, Base):
    __tablename__ = "practice_budget_reservations"
    __table_args__ = (
        Index(
            "ix_practice_budget_reservations_program_state",
            "program_settings_id",
            "state",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    program_settings_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("practice_program_settings.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    session_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("practice_sessions.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    # Plicul 250: al cui e consumul când nu e ședință (replica zilei). Gol la rezervările
    # ședințelor și la tot ce exista înainte.
    participant_profile_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(
            "participant_profiles.id",
            ondelete="SET NULL",
            name="fk_practice_budget_reservations_participant_profile_id",
        ),
        index=True,
        nullable=True,
    )
    reserved_usd: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    actual_usd: Mapped[Decimal | None] = mapped_column(Numeric(10, 4), nullable=True)
    state: Mapped[BudgetReservationState] = mapped_column(
        Enum(BudgetReservationState),
        nullable=False,
        default=BudgetReservationState.reserved,
    )


class CompetencyScore(TimestampMixin, Base):
    __tablename__ = "competency_scores"
    __table_args__ = (
        CheckConstraint("score >= 0 AND score <= 100", name="ck_competency_scores_score"),
        CheckConstraint("level >= 1 AND level <= 3", name="ck_competency_scores_level"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("company_projects.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    competency_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("practice_competencies.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    score: Mapped[int] = mapped_column(Integer, nullable=False)
    level: Mapped[int] = mapped_column(Integer, nullable=False)
    justification: Mapped[str | None] = mapped_column(Text, nullable=True)
    conversation_id: Mapped[str] = mapped_column(String(255), nullable=False)
    competency_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    source_type: Mapped[str] = mapped_column(String(50), nullable=False, default="session")


class InsightMoment(TimestampMixin, Base):
    __tablename__ = "insight_moments"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    conversation_id: Mapped[str] = mapped_column(String(255), nullable=False)
    competency_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("practice_competencies.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    competency_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    summary: Mapped[str] = mapped_column(Text, nullable=False)


class SessionSample(TimestampMixin, Base):
    __tablename__ = "session_samples"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    conversation_id: Mapped[str] = mapped_column(String(255), nullable=False)
    competency_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("practice_competencies.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    real_weak: Mapped[str | None] = mapped_column(Text, nullable=True)
    real_improved: Mapped[str | None] = mapped_column(Text, nullable=True)
    invented_weak: Mapped[str | None] = mapped_column(Text, nullable=True)
    invented_improved: Mapped[str | None] = mapped_column(Text, nullable=True)


class ParticipantMemory(TimestampMixin, Base):
    __tablename__ = "participant_memory"
    __table_args__ = (
        CheckConstraint(
            "relevance_score >= 0 AND relevance_score <= 100",
            name="ck_participant_memory_relevance_score",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("company_projects.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    session_id: Mapped[str] = mapped_column(String(255), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    key_quotes: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    evolution_signals: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    personal_context: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    relevant_competencies: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    source_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    relevance_score: Mapped[int] = mapped_column(Integer, nullable=False, default=50)


class EvolutionLog(TimestampMixin, Base):
    __tablename__ = "evolution_logs"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    session_id: Mapped[str] = mapped_column(String(255), nullable=False)
    metrics: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    qualitative_analysis: Mapped[str | None] = mapped_column(Text, nullable=True)


class ProjectCompetency(TimestampMixin, Base):
    __tablename__ = "project_competencies"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("company_projects.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    order_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class CompetencyTemplate(TimestampMixin, Base):
    __tablename__ = "competencies_template"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    theme_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("practice_themes.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    order_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class TrainerNote(TimestampMixin, Base):
    __tablename__ = "trainer_notes"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    trainer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    participant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("company_projects.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    note: Mapped[str] = mapped_column(Text, nullable=False)



class PracticeConsent(TimestampMixin, Base):
    """Acordul la prima intrare în exersare — plicul 139.

    Cine (profilul), pe ce proiect, când, și pentru ce text (amprenta lui). Dacă textul se schimbă,
    amprenta nu se mai potrivește și acordul se cere din nou.
    """

    __tablename__ = "practice_consents"
    __table_args__ = (
        UniqueConstraint(
            "participant_profile_id", "project_id", "text_hash",
            name="uq_practice_consents_profile_project_text",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    participant_profile_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("participant_profiles.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("company_projects.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    text_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    accepted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class PracticeObjective(TimestampMixin, Base):
    """Un obiectiv de aplicare dintr-un catalog (lista unui training) — plicul 230.

    Textele vin din `obiective/<catalog>.json`, aprobate de Andrei; le încarcă migrarea.
    """

    __tablename__ = "practice_objectives"
    __table_args__ = (
        UniqueConstraint("catalog", "order_index", name="uq_practice_objectives_catalog_order"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    catalog: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    catalog_name: Mapped[str] = mapped_column(String(255), nullable=False)
    order_index: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    situation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    success_sign: Mapped[str] = mapped_column(Text, nullable=False)
    competencies: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )


class PracticeObjectiveChoice(TimestampMixin, Base):
    """Ce obiectiv și-a ales un om pe un proiect — plicul 230.

    `replaced_at` gol = alegerea curentă (una singură, apărată de indexul unic parțial); la
    schimbare, alegerea veche primește data înlocuirii și rămâne în istoric. Fără nume, fără text.
    """

    __tablename__ = "practice_objective_choices"
    __table_args__ = (
        Index(
            "uq_practice_objective_choices_current",
            "participant_profile_id",
            "project_id",
            unique=True,
            postgresql_where=text("replaced_at IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    participant_profile_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("participant_profiles.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("company_projects.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    objective_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("practice_objectives.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    chosen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    replaced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PracticeDailySituation(TimestampMixin, Base):
    """O situație pentru „O replică pe zi”, legată de un obiectiv — plicul 236 (L2-P1).

    Textele vin din `obiective/situatii-comunicare-asertiva.json`, aprobate de Andrei; le încarcă
    migrarea 0073. Fără nume, fără firme.
    Plicul 286: textele la persoana a doua și rolul le pune migrarea 0082 (…-persoana-2.json).
    """

    __tablename__ = "practice_daily_situations"
    __table_args__ = (
        UniqueConstraint(
            "objective_id", "order_index", name="uq_practice_daily_situations_objective_order"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    objective_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("practice_objectives.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    order_index: Mapped[int] = mapped_column(Integer, nullable=False)
    # `is_active` înaintea lui `text`: în corpul clasei, coloana `text` ar acoperi `text()`
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    text: Mapped[str] = mapped_column(Text, nullable=False)
    # plicul 286: cui îi vorbește omul, la dativ („șefului”), pentru întrebarea de pe ecran
    role_dative: Mapped[str | None] = mapped_column(Text, nullable=True)


class PracticeDailyReply(TimestampMixin, Base):
    """Replica zilei a unui om și răspunsul profesorului — plicul 236 (L2-P1).

    Una singură pe om, proiect și zi (ziua în ora României), apărată și de bază. Nota o citește
    codul din răspunsul profesorului; nu e notă pe competență și nu dă puncte pe Tablou.
    Nimic de aici nu ajunge la trainer, HR sau șef.
    """

    __tablename__ = "practice_daily_replies"
    __table_args__ = (
        UniqueConstraint(
            "participant_profile_id", "project_id", "day",
            name="uq_practice_daily_replies_profile_project_day",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    participant_profile_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("participant_profiles.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("company_projects.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    situation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("practice_daily_situations.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    day: Mapped[date] = mapped_column(Date, nullable=False)
    reply_text: Mapped[str] = mapped_column(Text, nullable=False)
    teacher_text: Mapped[str] = mapped_column(Text, nullable=False)
    score: Mapped[Decimal | None] = mapped_column(Numeric(3, 1), nullable=True)
    cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(12, 6), nullable=True)
    prompt_version: Mapped[str | None] = mapped_column(String(50), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class PracticeDailyReminder(TimestampMixin, Base):
    """Notificarea zilnică a replicii zilei, pornită de om pe telefonul lui — plicul 252 (L3-P2).

    Un rând = un telefon (adresa anonimă dată de serviciul de notificări al telefonului), omul și
    proiectul lui, ora aleasă. Fără nume, email, text, cheile browserului, IP sau „user agent”:
    mesajul pleacă gol. Oprirea ȘTERGE rândul.
    """

    __tablename__ = "practice_daily_reminders"
    __table_args__ = (
        UniqueConstraint("endpoint", name="uq_practice_daily_reminders_endpoint"),
        CheckConstraint("ora >= 7 AND ora <= 21", name="ora_intre_7_si_21"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    participant_profile_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(
            "participant_profiles.id", ondelete="CASCADE",
            name="fk_practice_daily_reminders_profile",
        ),
        index=True,
        nullable=False,
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(
            "company_projects.id", ondelete="CASCADE",
            name="fk_practice_daily_reminders_project",
        ),
        nullable=False,
    )
    endpoint: Mapped[str] = mapped_column(String(2048), nullable=False)
    ora: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    ultima_zi_trimisa: Mapped[date | None] = mapped_column(Date, nullable=True)


class PracticeKnowledgeTest(TimestampMixin, Base):
    """Un test de cunoștințe al unui curs, o versiune — plicul 279 (C2-P1).

    Încărcat octet cu octet din fișierul aprobat de Andrei (`source_sha256` = amprenta lui); o
    singură versiune activă pe curs. Fără nume de om.
    """

    __tablename__ = "practice_knowledge_tests"
    __table_args__ = (
        UniqueConstraint(
            "course_key", "version", name="uq_practice_knowledge_tests_course_version"
        ),
        UniqueConstraint("source_sha256", name="uq_practice_knowledge_tests_source_sha256"),
        CheckConstraint("version >= 1", name="version"),
        CheckConstraint("question_count BETWEEN 10 AND 20", name="question_count"),
        Index(
            "ux_practice_knowledge_tests_one_active", "course_key", unique=True,
            postgresql_where=text("is_active"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    course_key: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    approval_note: Mapped[str] = mapped_column(Text, nullable=False)
    source_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    question_count: Mapped[int] = mapped_column(Integer, nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )


class PracticeKnowledgeQuestion(TimestampMixin, Base):
    """O întrebare a unui test de cunoștințe — plicul 279."""

    __tablename__ = "practice_knowledge_questions"
    __table_args__ = (
        UniqueConstraint(
            "test_id", "order_index", name="uq_practice_knowledge_questions_test_order"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    test_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(
            "practice_knowledge_tests.id", ondelete="CASCADE",
            name="fk_practice_knowledge_questions_test",
        ),
        index=True,
        nullable=False,
    )
    order_index: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    explanation: Mapped[str | None] = mapped_column(Text, nullable=True)


class PracticeKnowledgeOption(TimestampMixin, Base):
    """O variantă de răspuns (a–d) a unei întrebări — plicul 279. 1 sau 2 corecte: le păzește
    încărcarea, nu baza."""

    __tablename__ = "practice_knowledge_options"
    __table_args__ = (
        UniqueConstraint(
            "question_id", "letter", name="uq_practice_knowledge_options_question_letter"
        ),
        CheckConstraint("letter IN ('a', 'b', 'c', 'd')", name="letter"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    question_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(
            "practice_knowledge_questions.id", ondelete="CASCADE",
            name="fk_practice_knowledge_options_question",
        ),
        index=True,
        nullable=False,
    )
    letter: Mapped[str] = mapped_column(String(1), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    is_correct: Mapped[bool] = mapped_column(Boolean, nullable=False)


# Plicul 282-A (C2-P2): bifele omului la testul de cunoștințe. Numai id-ul profilului, niciun
# nume. Nimic din acestea nu ajunge la model.
class PracticeKnowledgeSubmission(TimestampMixin, Base):
    """O trimitere a testului de cunoștințe: un om, un proiect, un moment — plicul 282-A."""

    __tablename__ = "practice_knowledge_submissions"
    __table_args__ = (
        UniqueConstraint(
            "project_id", "participant_profile_id", "moment",
            name="uq_practice_knowledge_submissions_once",
        ),
        CheckConstraint("moment IN ('inainte', 'dupa', 'sase_saptamani')", name="moment"),
        CheckConstraint("score >= 0 AND score <= question_count", name="score"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("company_projects.id", ondelete="CASCADE", name="fk_pk_submissions_project"),
        index=True,
        nullable=False,
    )
    participant_profile_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(
            "participant_profiles.id", ondelete="CASCADE", name="fk_pk_submissions_profile"
        ),
        index=True,
        nullable=False,
    )
    test_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(
            "practice_knowledge_tests.id", ondelete="RESTRICT", name="fk_pk_submissions_test"
        ),
        index=True,
        nullable=False,
    )
    moment: Mapped[str] = mapped_column(String(20), nullable=False)
    question_count: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    score: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class PracticeKnowledgeAnswer(TimestampMixin, Base):
    """Literele bifate de om la o întrebare, în ordine alfabetică („b”, „bd”) — plicul 282-A."""

    __tablename__ = "practice_knowledge_answers"
    __table_args__ = (
        UniqueConstraint(
            "submission_id", "question_id", name="uq_practice_knowledge_answers_question"
        ),
        CheckConstraint(
            "letters IN ('a', 'b', 'c', 'd', 'ab', 'ac', 'ad', 'bc', 'bd', 'cd')",
            name="letters",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    submission_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(
            "practice_knowledge_submissions.id", ondelete="CASCADE",
            name="fk_pk_answers_submission",
        ),
        index=True,
        nullable=False,
    )
    question_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(
            "practice_knowledge_questions.id", ondelete="RESTRICT", name="fk_pk_answers_question"
        ),
        index=True,
        nullable=False,
    )
    letters: Mapped[str] = mapped_column(String(2), nullable=False)
    is_correct: Mapped[bool] = mapped_column(Boolean, nullable=False)
