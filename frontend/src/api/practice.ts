import { apiFetch } from "./http";
import { getApiBaseUrl } from "./runtime";
import type { RolVoce } from "@/components/voce/adresa-vocii";

export type SessionKind = "roleplay" | "coaching" | "knowledge" | "research";
export type SessionState = "open" | "closed";
export type TurnRole = "participant" | "actor";

export type PracticeTurn = {
  id: string;
  sessionId: string;
  ordinal: number;
  role: TurnRole;
  text: string;
  createdAt: string;
  expiresAt: string;
  // Plicul 247: nota profesorului e încă în lucru (vine în fundal).
  evaluareVine?: boolean;
  // Plicul 278-A: bucățile care se pot asculta; câmpul apare numai când lista nu e goală.
  voce?: RolVoce[];
};

// Plicul 278-A: `voce` se pune numai când lista nu e goală, ca forma de până acum să rămână.
function cuVoce(voce: unknown): { voce?: RolVoce[] } {
  return Array.isArray(voce) && voce.length > 0 ? { voce: voce as RolVoce[] } : {};
}

export type PracticeSession = {
  id: string;
  participantProfileId: string;
  programSettingsId: string;
  scenarioId?: string | null;
  kind: SessionKind;
  state: SessionState;
  turnCount: number;
  startedAt: string;
  endedAt?: string | null;
  createdAt: string;
  updatedAt: string;
  /** Codul cu care Cody îl știe pe om (`Fox 34`) — plicul 138. Spre model pleacă el, nu numele. */
  codyAlias?: string | null;
  /**
   * Replica cu care Cody deschide sesiunea, generata la pornire.
   *
   * E `null` cand modelul nu a raspuns — sesiunea ramane deschisa si ecranul arata
   * starea goala. O replica ratata nu costa omul sesiunea.
   */
  firstTurn?: PracticeTurn | null;
  /** Plicul 313: serverul trimite replica personajului pe bucăți (role-play, comutatorul aprins). */
  textTreptat: boolean;
};

export type PracticeSessionDetail = {
  session: PracticeSession;
  turns: PracticeTurn[];
};

export type PracticeTurnSubmitResponse = {
  participantTurn: PracticeTurn;
  actorTurn: PracticeTurn | null;
  sessionState: SessionState;
};

/**
 * Eroare care isi pastreaza codul si cifrele venite de la server.
 *
 * Pana la plicul 35 clientul citea `err.detail`, care nu exista: plicul de eroare al
 * aplicatiei e `{error:{code,message,details}}`. Asa ca orice refuz — inclusiv
 * plafonul zilnic — ajungea pe ecran ca acelasi text generic, iar omul apasa si nu
 * intelegea de ce nu se intampla nimic.
 */
export class PracticeError extends Error {
  readonly code: string;
  readonly details: Record<string, unknown>;

  constructor(message: string, code: string, details: Record<string, unknown>) {
    super(message);
    this.name = "PracticeError";
    this.code = code;
    this.details = details;
  }
}

function citesteEroarea(corp: unknown, textImplicit: string): PracticeError {
  const plic = (corp as { error?: { code?: string; message?: string; details?: unknown } })?.error;
  const detalii =
    plic?.details && typeof plic.details === "object" && !Array.isArray(plic.details)
      ? (plic.details as Record<string, unknown>)
      : {};
  return new PracticeError(plic?.message || textImplicit, plic?.code || "unknown", detalii);
}

/**
 * Acordul la prima intrare — plicul 139. Textul vine de la server, cu codul omului în el; ecranul
 * îl arată cum e și trimite înapoi amprenta textului văzut.
 */
export type PracticeConsent = {
  acordat: boolean;
  cod: string;
  titlu: string;
  paragrafe: string[];
  bifa: string;
  amprenta: string;
};

export async function getPracticeConsent(projectId: string): Promise<PracticeConsent> {
  const res = await apiFetch(`${getApiBaseUrl()}/practice/projects/${projectId}/acord`);
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw citesteEroarea(err, "Nu am putut încărca acordul");
  }
  return (await res.json()) as PracticeConsent;
}

export async function givePracticeConsent(
  projectId: string,
  amprenta: string,
): Promise<PracticeConsent> {
  const res = await apiFetch(`${getApiBaseUrl()}/practice/projects/${projectId}/acord`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ amprenta }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw citesteEroarea(err, "Nu am putut salva acordul");
  }
  return (await res.json()) as PracticeConsent;
}

export async function startPracticeSession(payload: {
  projectId: string;
  kind: SessionKind;
  scenarioId?: string;
  peObiectiv?: boolean;
}): Promise<PracticeSession> {
  const res = await apiFetch(`${getApiBaseUrl()}/practice/sessions`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      project_id: payload.projectId,
      kind: payload.kind,
      scenario_id: payload.scenarioId,
      // Plicul 244: numai „Exersează pe obiectiv”; altfel corpul e cel de dinainte.
      ...(payload.peObiectiv === true ? { pe_obiectiv: true } : {}),
    }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw citesteEroarea(err, "Nu am putut porni sesiunea de practică");
  }
  const data = await res.json();
  return {
    id: data.id,
    participantProfileId: data.participant_profile_id,
    programSettingsId: data.program_settings_id,
    scenarioId: data.scenario_id,
    kind: data.kind,
    state: data.state,
    turnCount: data.turn_count,
    startedAt: data.started_at,
    endedAt: data.ended_at,
    createdAt: data.created_at,
    updatedAt: data.updated_at,
    codyAlias: data.cody_alias ?? null,
    textTreptat: data.text_treptat === true,
    firstTurn: data.first_turn
      ? {
          id: data.first_turn.id,
          sessionId: data.first_turn.session_id,
          ordinal: data.first_turn.ordinal,
          role: data.first_turn.role,
          text: data.first_turn.text,
          createdAt: data.first_turn.created_at,
          expiresAt: data.first_turn.expires_at,
          evaluareVine: data.first_turn.evaluare_vine === true,
          ...cuVoce(data.first_turn.voce),
        }
      : null,
  };
}

export async function submitPracticeTurn(
  sessionId: string,
  text: string,
): Promise<PracticeTurnSubmitResponse> {
  const res = await apiFetch(`${getApiBaseUrl()}/practice/sessions/${sessionId}/turns`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Nu am putut trimite mesajul");
  }
  return mapTurnSubmit(await res.json());
}

type ReplicaJson = {
  id: string;
  session_id: string;
  ordinal: number;
  role: TurnRole;
  text: string;
  created_at: string;
  expires_at: string;
  evaluare_vine?: boolean;
  voce?: unknown;
};

// Plicul 313: maparea răspunsului unei replici, folosită de ruta veche și de cea treptată.
export function mapTurnSubmit(data: {
  participant_turn: ReplicaJson;
  actor_turn?: ReplicaJson | null;
  session_state: SessionState;
}): PracticeTurnSubmitResponse {
  return {
    participantTurn: {
      id: data.participant_turn.id,
      sessionId: data.participant_turn.session_id,
      ordinal: data.participant_turn.ordinal,
      role: data.participant_turn.role,
      text: data.participant_turn.text,
      createdAt: data.participant_turn.created_at,
      expiresAt: data.participant_turn.expires_at,
      evaluareVine: data.participant_turn.evaluare_vine === true,
      ...cuVoce(data.participant_turn.voce),
    },
    actorTurn: data.actor_turn
      ? {
          id: data.actor_turn.id,
          sessionId: data.actor_turn.session_id,
          ordinal: data.actor_turn.ordinal,
          role: data.actor_turn.role,
          text: data.actor_turn.text,
          createdAt: data.actor_turn.created_at,
          expiresAt: data.actor_turn.expires_at,
          evaluareVine: data.actor_turn.evaluare_vine === true,
          ...cuVoce(data.actor_turn.voce),
        }
      : null,
    sessionState: data.session_state,
  };
}

const EROARE_TRIMITERE = "Nu am putut trimite mesajul";

/**
 * Plicul 313: ca `submitPracticeTurn`, dar replica personajului vine pe bucăți (SSE), iar
 * `laBucata` primește fiecare bucată. Textul de pe ecran la sfârșit îl dă tot evenimentul `gata`.
 * Comutatorul oprit pe server (404 `text_treptat_oprit`, nimic salvat) → o singură trimitere pe
 * ruta veche. Un răspuns JSON (fără bucăți) se citește ca la ruta veche.
 * Plicul 320: `cheie` = cheia turei; aceeași la o retrimitere, ca serverul să nu salveze de două ori.
 */
export async function submitPracticeTurnTreptat(
  sessionId: string,
  text: string,
  laBucata: (t: string) => void,
  cheie?: string,
): Promise<PracticeTurnSubmitResponse> {
  const res = await apiFetch(`${getApiBaseUrl()}/practice/sessions/${sessionId}/turns/treptat`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "text/event-stream",
      ...(cheie ? { "X-Cody-Tura": cheie } : {}),
    },
    body: JSON.stringify({ text }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    if (res.status === 404 && err?.error?.code === "text_treptat_oprit") {
      return submitPracticeTurn(sessionId, text);
    }
    throw new Error(err.detail || EROARE_TRIMITERE);
  }
  if (!(res.headers.get("content-type") ?? "").includes("text/event-stream")) {
    return mapTurnSubmit(await res.json());
  }
  if (!res.body) throw new Error(EROARE_TRIMITERE);
  const cititor = res.body.getReader();
  const decodor = new TextDecoder("utf-8");
  let tampon = "";
  let oprit = false;
  try {
    for (;;) {
      const { value, done } = await cititor.read();
      tampon += done ? decodor.decode() : decodor.decode(value, { stream: true });
      tampon = tampon.replace(/\r\n/g, "\n");
      let capat = tampon.indexOf("\n\n");
      while (capat !== -1) {
        const bloc = tampon.slice(0, capat);
        tampon = tampon.slice(capat + 2);
        let nume = "message";
        const date: string[] = [];
        for (const rand of bloc.split("\n")) {
          if (rand.startsWith("event:")) nume = rand.slice(6).trim();
          else if (rand.startsWith("data:")) date.push(rand.slice(5).replace(/^ /, ""));
        }
        if (nume === "bucata") {
          const t = JSON.parse(date.join("\n"))?.t;
          if (typeof t === "string" && t.length > 0) laBucata(t);
        } else if (nume === "gata") {
          const rezultat = mapTurnSubmit(JSON.parse(date.join("\n")));
          void cititor.cancel().catch(() => {});
          return rezultat;
        } else if (nume === "eroare") {
          oprit = true;
          break;
        }
        capat = tampon.indexOf("\n\n");
      }
      if (done || oprit) break;
    }
  } catch {
    // rețeaua s-a rupt sau un eveniment stricat: ca la orice eroare de azi
  }
  void cititor.cancel().catch(() => {});
  throw new Error(EROARE_TRIMITERE);
}

function mapSessionDetail(data: {
  session: {
    id: string;
    participant_profile_id: string;
    program_settings_id: string;
    scenario_id?: string | null;
    kind: SessionKind;
    state: SessionState;
    turn_count: number;
    started_at: string;
    ended_at?: string | null;
    created_at: string;
    updated_at: string;
    cody_alias?: string | null;
    text_treptat?: boolean;
  };
  turns?: {
    id: string;
    session_id: string;
    ordinal: number;
    role: TurnRole;
    text: string;
    created_at: string;
    expires_at: string;
    evaluare_vine?: boolean;
    voce?: string[];
  }[];
}): PracticeSessionDetail {
  return {
    session: {
      id: data.session.id,
      participantProfileId: data.session.participant_profile_id,
      programSettingsId: data.session.program_settings_id,
      scenarioId: data.session.scenario_id,
      kind: data.session.kind,
      state: data.session.state,
      turnCount: data.session.turn_count,
      startedAt: data.session.started_at,
      endedAt: data.session.ended_at,
      createdAt: data.session.created_at,
      updatedAt: data.session.updated_at,
      codyAlias: data.session.cody_alias ?? null,
      textTreptat: data.session.text_treptat === true,
    },
    turns: (data.turns || []).map((t) => ({
      id: t.id,
      sessionId: t.session_id,
      ordinal: t.ordinal,
      role: t.role,
      text: t.text,
      createdAt: t.created_at,
      expiresAt: t.expires_at,
      evaluareVine: t.evaluare_vine === true,
      ...cuVoce(t.voce),
    })),
  };
}

export async function getPracticeSessionHistory(
  sessionId: string,
): Promise<PracticeSessionDetail> {
  const res = await apiFetch(`${getApiBaseUrl()}/practice/sessions/${sessionId}`);
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Nu am putut încărca istoricul sesiunii");
  }
  return mapSessionDetail(await res.json());
}

/** Conversația neîncheiată a omului pe proiect, sau `null` dacă n-are — plicul 209. */
export async function getConversatiaNeincheiata(
  projectId: string,
): Promise<PracticeSessionDetail | null> {
  const res = await apiFetch(
    `${getApiBaseUrl()}/practice/projects/${projectId}/conversatia-neincheiata`,
  );
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw citesteEroarea(err, "Nu am putut citi conversația neîncheiată");
  }
  const data = await res.json();
  if (data === null) return null;
  return mapSessionDetail(data);
}

export type PracticeStareSummary = {
  status: string;
  statusText: string;
  promptVersion: string;
  materialBytes: number;
  provider: string;
  model: string;
  region: string;
  sessionsToday: number;
  turnsToday: number;
  cachedTurns: number;
  cachePercent: number;
  costTodayUsd: number;
  lastError?: string | null;
};

export type CompetencyDashboardItem = {
  name: string;
  level: "INTEGRARE" | "CONSOLIDARE" | "APLICARE" | "CONȘTIENTIZARE";
  levelDescription: string;
  color: string;
  totalRoleplays: number;
  scores70Count: number;
  daysSpan70: number;
  distinctDays70: number;
  averageScore: number;
  whyNotHigher: string;
  /** Punctajul nou — plicul 165. */
  points: number;
  pointsToday: number;
  interlocutorTypes: number;
  /** Nota de azi pe competență (cea mai mare, ora României) — plicul 177. */
  bestScoreToday: number | null;
};

export type InsightMomentItem = {
  id: string;
  summary: string;
  competencyName?: string | null;
  createdAt: string;
};

export type SessionSampleItem = {
  id: string;
  realWeak?: string | null;
  realImproved?: string | null;
  inventedWeak?: string | null;
  inventedImproved?: string | null;
  createdAt: string;
};

export type PracticeDashboardData = {
  participantName: string;
  /** Codul omului la Cody — plicul 138; gol până la prima ședință. */
  codyAlias?: string | null;
  xpToday: number;
  xpDailyCap: number;
  xpTotal: number;
  streakDays: number;
  /** Ședințele închise cu note, pe proiect, de la prima — plicul 201. */
  sessionsCompleted: number;
  streakBonusPct: number;
  evidenceCeiling: number;
  /** Punctajul nou — plicul 165: fără plafon, fără bonus de serie. */
  pointsToday: number;
  pointsTotal: number;
  competencies: CompetencyDashboardItem[];
  insightMoments: InsightMomentItem[];
  sessionSamples: SessionSampleItem[];
  // plicul 98: de ce e gol tabloul omului fara nicio nota; lipseste la cine are note
  emptyState: DashboardEmptyState | null;
};

export type DashboardEmptyState = {
  kind: "neinscris" | "neexersat";
  title: string;
  description: string;
};

export async function endPracticeSession(
  sessionId: string,
  payload?: { note?: string },
): Promise<{
  session: PracticeSession;
  summary: string | null;
  /** Plicul 177: cât a crescut Tabloul datorită ședinței, pe competență (numai > 0). */
  pointsEarned: { competency: string; points: number }[];
}> {
  const res = await apiFetch(`${getApiBaseUrl()}/practice/sessions/${sessionId}/end`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload || {}),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Nu am putut încheia sesiunea");
  }
  const data = await res.json();
  const sessionData = data.session || data;
  return {
    session: {
      id: sessionData.id,
      participantProfileId: sessionData.participant_profile_id,
      programSettingsId: sessionData.program_settings_id,
      scenarioId: sessionData.scenario_id,
      kind: sessionData.kind,
      state: sessionData.state,
      turnCount: sessionData.turn_count,
      startedAt: sessionData.started_at,
      endedAt: sessionData.ended_at,
      createdAt: sessionData.created_at,
      updatedAt: sessionData.updated_at,
      textTreptat: sessionData.text_treptat === true,
    },
    summary: data.summary ?? null,
    pointsEarned: data.points_earned ?? [],
  };
}

export async function getPracticeStareSummary(): Promise<PracticeStareSummary> {
  const res = await apiFetch(`${getApiBaseUrl()}/practice/stare-summary`);
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Nu am putut obține starea sistemului");
  }
  const data = await res.json();
  return {
    status: data.status,
    statusText: data.status_text,
    promptVersion: data.prompt_version,
    materialBytes: data.material_bytes,
    provider: data.provider,
    model: data.model,
    region: data.region,
    sessionsToday: data.sessions_today,
    turnsToday: data.turns_today,
    cachedTurns: data.cached_turns,
    cachePercent: data.cache_percent || 0,
    costTodayUsd: data.cost_today_usd,
    lastError: data.last_error,
  };
}

export async function transcribeAudio(
  audioBlob: Blob,
): Promise<{ text: string; estimatedUsd: number }> {
  const formData = new FormData();
  formData.append("file", audioBlob, "recording.webm");

  const res = await apiFetch(`${getApiBaseUrl()}/practice/transcribe`, {
    method: "POST",
    body: formData,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Nu am putut transcrie înregistrarea audio");
  }
  const data = await res.json();
  return {
    text: data.text,
    estimatedUsd: data.estimated_usd || 0,
  };
}

type RawCompetency = {
  name: string;
  level: CompetencyDashboardItem["level"];
  level_description: string;
  color: string;
  total_roleplays: number;
  scores_70_count: number;
  days_span_70: number;
  distinct_days_70: number;
  average_score: number;
  why_not_higher: string;
  points?: number;
  points_today?: number;
  interlocutor_types?: number;
  best_score_today?: number | null;
};

type RawInsightMoment = {
  id: string;
  summary: string;
  competency_name?: string | null;
  created_at: string;
};

type RawSessionSample = {
  id: string;
  real_weak?: string | null;
  real_improved?: string | null;
  invented_weak?: string | null;
  invented_improved?: string | null;
  created_at: string;
};

export async function getPracticeDashboard(
  projectId?: string,
): Promise<PracticeDashboardData> {
  const query = projectId ? `?project_id=${projectId}` : "";
  const res = await apiFetch(`${getApiBaseUrl()}/practice/dashboard${query}`);
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Nu am putut încărca tabloul participantului");
  }
  const data = await res.json();
  return {
    participantName: data.participant_name,
    codyAlias: data.cody_alias ?? null,
    xpToday: data.xp_today,
    xpDailyCap: data.xp_daily_cap || 100,
    xpTotal: data.xp_total,
    streakDays: data.streak_days,
    sessionsCompleted: data.sessions_completed ?? 0,
    streakBonusPct: data.streak_bonus_pct,
    evidenceCeiling: data.evidence_ceiling,
    pointsToday: data.points_today ?? 0,
    pointsTotal: data.points_total ?? 0,
    competencies: (data.competencies || []).map((c: RawCompetency) => ({
      name: c.name,
      level: c.level,
      levelDescription: c.level_description,
      color: c.color,
      totalRoleplays: c.total_roleplays,
      scores70Count: c.scores_70_count,
      daysSpan70: c.days_span_70,
      distinctDays70: c.distinct_days_70,
      averageScore: c.average_score,
      whyNotHigher: c.why_not_higher,
      points: c.points ?? 0,
      pointsToday: c.points_today ?? 0,
      interlocutorTypes: c.interlocutor_types ?? 0,
      bestScoreToday: c.best_score_today ?? null,
    })),
    insightMoments: (data.insight_moments || []).map((m: RawInsightMoment) => ({
      id: m.id,
      summary: m.summary,
      competencyName: m.competency_name,
      createdAt: m.created_at,
    })),
    sessionSamples: (data.session_samples || []).map((s: RawSessionSample) => ({
      id: s.id,
      realWeak: s.real_weak,
      realImproved: s.real_improved,
      inventedWeak: s.invented_weak,
      inventedImproved: s.invented_improved,
      createdAt: s.created_at,
    })),
    emptyState: data.empty_state
      ? {
          kind: data.empty_state.kind,
          title: data.empty_state.title,
          description: data.empty_state.description,
        }
      : null,
  };
}


// ---- evolutia competentelor pe proiect (plic 29, punctul 2) ----

export type EvolutionCompetency = {
  name: string;
  testInAverage: number | null;
  currentAverage: number | null;
  testOutAverage: number | null;
  growth: number | null;
  level: string;
  levelDescription: string;
  color: string;
  scoresCount: number;
};

export type EvolutionWeekPoint = {
  weekStart: string;
  average: number;
  scoresCount: number;
};

export type EvolutionParticipant = {
  participantProfileId: string;
  userId: string | null;
  fullName: string;
  email: string | null;
  codyAlias?: string | null;
  active: boolean;
  testInScore: number | null;
  testOutScore: number | null;
  currentAverage: number | null;
  sessionsCount: number;
  closedSessionsCount: number;
  scoresCount: number;
};

export type ProjectEvolution = {
  projectId: string;
  projectName: string;
  projectType: string | null;
  participantsTotal: number;
  participantsActive: number;
  testInCompleted: number | null;
  testOutEnabled: boolean;
  testPendingNote: string;
  competencies: EvolutionCompetency[];
  weeklyAverage: EvolutionWeekPoint[];
  participants: EvolutionParticipant[];
};

type RawEvolutionCompetency = {
  name: string;
  test_in_average: number | null;
  current_average: number | null;
  test_out_average: number | null;
  growth: number | null;
  level: string;
  level_description: string;
  color: string;
  scores_count: number;
};

type RawEvolutionWeek = { week_start: string; average: number; scores_count: number };

type RawEvolutionParticipant = {
  participant_profile_id: string;
  user_id: string | null;
  full_name: string;
  email: string | null;
  cody_alias?: string | null;
  active: boolean;
  test_in_score: number | null;
  test_out_score: number | null;
  current_average: number | null;
  sessions_count: number;
  closed_sessions_count: number;
  scores_count: number;
};

export async function getProjectEvolution(
  projectId: string,
  options: { headers?: HeadersInit } = {},
): Promise<ProjectEvolution | null> {
  // `fetch` poate ARUNCA (adresă nevalidă, rețea, backend căzut) — nu doar să
  // întoarcă un răspuns ne-OK. Excepția trecea pe lângă `!res.ok` și pe lângă
  // tratarea lui `null` din pagină, și fila crăpa cu „Ref:". Se prinde aici.
  let res: Response;
  try {
    res = await apiFetch(`${getApiBaseUrl()}/practice/projects/${projectId}/evolution`, {
      cache: "no-store",
      credentials: "include",
      ...options,
    });
  } catch {
    return null;
  }
  if (!res.ok) return null;
  const data = await res.json().catch(() => null);
  if (!data) return null;
  return {
    projectId: data.project_id,
    projectName: data.project_name,
    projectType: data.project_type ?? null,
    participantsTotal: data.participants_total,
    participantsActive: data.participants_active,
    testInCompleted: data.test_in_completed ?? null,
    testOutEnabled: Boolean(data.test_out_enabled),
    testPendingNote: data.test_pending_note,
    competencies: (data.competencies || []).map((c: RawEvolutionCompetency) => ({
      name: c.name,
      testInAverage: c.test_in_average,
      currentAverage: c.current_average,
      testOutAverage: c.test_out_average,
      growth: c.growth,
      level: c.level,
      levelDescription: c.level_description,
      color: c.color,
      scoresCount: c.scores_count,
    })),
    weeklyAverage: (data.weekly_average || []).map((w: RawEvolutionWeek) => ({
      weekStart: w.week_start,
      average: w.average,
      scoresCount: w.scores_count,
    })),
    participants: (data.participants || []).map((p: RawEvolutionParticipant) => ({
      participantProfileId: p.participant_profile_id,
      userId: p.user_id,
      fullName: p.full_name,
      email: p.email,
      codyAlias: p.cody_alias ?? null,
      active: p.active,
      testInScore: p.test_in_score,
      testOutScore: p.test_out_score,
      currentAverage: p.current_average,
      sessionsCount: p.sessions_count,
      closedSessionsCount: p.closed_sessions_count,
      scoresCount: p.scores_count,
    })),
  };
}

// ---- configurarea exersarii pe proiect (plic 29, punctele 4 si 6) ----

export type ThemeCompetency = {
  name: string;
  description: string | null;
  orderIndex: number;
};

export type PracticeTheme = {
  id: string;
  name: string;
  slug: string | null;
  competencies: ThemeCompetency[];
  hasKnowledgePack: boolean;
  scenarioCount: number;
  usable: boolean;
};

export type PracticeSetup = {
  projectId: string;
  projectName: string;
  projectType: string | null;
  configured: boolean;
  isEnabled: boolean;
  themeId: string | null;
  themeName: string | null;
  competencies: ThemeCompetency[];
  /** Cate sesiuni poate porni un om intr-o zi pe proiectul asta. */
  maxSessionsPerDay: number | null;
  /** „Verificam cat ai retinut" e aprins pe proiectul asta? — plicul 128, partea E. */
  quizEnabled: boolean;
};

type RawThemeCompetency = { name: string; description: string | null; order_index: number };

function mapCompetency(c: RawThemeCompetency): ThemeCompetency {
  return { name: c.name, description: c.description, orderIndex: c.order_index };
}

export async function getPracticeThemes(): Promise<PracticeTheme[]> {
  const res = await apiFetch(`${getApiBaseUrl()}/practice/themes`, { credentials: "include" });
  if (!res.ok) return [];
  const data = await res.json();
  return (data || []).map((t: {
    id: string;
    name: string;
    slug: string | null;
    competencies: RawThemeCompetency[];
    has_knowledge_pack: boolean;
    scenario_count: number;
    usable: boolean;
  }) => ({
    id: t.id,
    name: t.name,
    slug: t.slug,
    competencies: (t.competencies || []).map(mapCompetency),
    hasKnowledgePack: t.has_knowledge_pack,
    scenarioCount: t.scenario_count,
    usable: t.usable,
  }));
}

type RawPracticeSetup = {
  project_id: string;
  project_name: string;
  project_type: string | null;
  configured: boolean;
  is_enabled: boolean;
  theme_id: string | null;
  theme_name: string | null;
  competencies: RawThemeCompetency[];
  max_sessions_per_day: number | null;
  quiz_enabled?: boolean;
};

function mapSetup(data: RawPracticeSetup): PracticeSetup {
  return {
    projectId: data.project_id,
    projectName: data.project_name,
    projectType: data.project_type,
    configured: data.configured,
    isEnabled: data.is_enabled,
    themeId: data.theme_id,
    themeName: data.theme_name,
    competencies: (data.competencies || []).map(mapCompetency),
    maxSessionsPerDay: data.max_sessions_per_day ?? null,
    quizEnabled: data.quiz_enabled ?? false,
  };
}

export async function getPracticeSetup(projectId: string): Promise<PracticeSetup | null> {
  const res = await apiFetch(`${getApiBaseUrl()}/practice/projects/${projectId}/setup`, {
    credentials: "include",
  });
  if (!res.ok) return null;
  return mapSetup(await res.json());
}

export async function configurePracticeSetup(
  projectId: string,
  input: {
    themeId: string;
    competencies: string[];
    maxSessionsPerDay?: number | null;
    quizEnabled?: boolean | null;
  },
): Promise<PracticeSetup> {
  const res = await apiFetch(`${getApiBaseUrl()}/practice/projects/${projectId}/setup`, {
    method: "PUT",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      theme_id: input.themeId,
      competencies: input.competencies,
      is_enabled: true,
      // `null` lasa neatinsa valoarea de acum a proiectului.
      max_sessions_per_day: input.maxSessionsPerDay ?? null,
      quiz_enabled: input.quizEnabled ?? null,
    }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err?.error?.message || err.detail || "Nu am putut salva configurarea.");
  }
  return mapSetup(await res.json());
}

// ---- camera de training: ecranul proiectului (plic 30) ----

export type RoomCompetency = {
  name: string;
  testIn: number;
  acum: number;
  testOut: number | null;
  hasTestIn: boolean;
  hasData: boolean;
  delta: number | null;
};

export type RoomQuizWeakSpot = { name: string; average: number };
export type RoomWeekPoint = { weekStart: string; average: number; scoresCount: number };

export type RoomParticipant = {
  participantProfileId: string;
  userId: string | null;
  fullName: string;
  email: string | null;
  /** Codul omului la Cody — plicul 138. Corespondența cod–nume o vede numai trainerul. */
  codyAlias?: string | null;
  hasAccount: boolean;
  averageScore: number;
  sessionsCount: number;
  lastActivity: string | null;
  inactive: boolean;
  hasTestIn: boolean;
  hasTestOut: boolean;
  activeMembership: boolean;
};

export type TrainingRoom = {
  projectId: string;
  projectName: string;
  projectType: string | null;
  themeName: string | null;
  practiceConfigured: boolean;
  startsAt: string | null;
  dueAt: string | null;
  timelinePercent: number | null;
  participantsTotal: number;
  averageScore: number;
  sessionsTotal: number;
  inactiveCount: number;
  testInCompleted: number;
  testOutCompleted: number;
  activeCount: number;
  recurrentCount: number;
  testOutActive: boolean;
  competencies: RoomCompetency[];
  growthRanking: RoomCompetency[];
  quizWeakSpots: RoomQuizWeakSpot[];
  weeklyAverage: RoomWeekPoint[];
  participants: RoomParticipant[];
};

type RawRoomCompetency = {
  name: string;
  test_in: number;
  acum: number;
  test_out: number | null;
  has_test_in: boolean;
  has_data: boolean;
  delta: number | null;
};

function mapRoomCompetency(c: RawRoomCompetency): RoomCompetency {
  return {
    name: c.name,
    testIn: c.test_in,
    acum: c.acum,
    testOut: c.test_out,
    hasTestIn: c.has_test_in,
    hasData: c.has_data,
    delta: c.delta,
  };
}

export async function getTrainingRoom(
  projectId: string,
  options: { headers?: HeadersInit } = {},
): Promise<TrainingRoom | null> {
  // Ca la reparatia din 31 august: `fetch` poate ARUNCA, nu doar sa intoarca
  // un raspuns ne-OK. Camera nu are voie sa crape cu „Ref:".
  let res: Response;
  try {
    res = await apiFetch(`${getApiBaseUrl()}/practice/projects/${projectId}/room`, {
      cache: "no-store",
      credentials: "include",
      ...options,
    });
  } catch {
    return null;
  }
  if (!res.ok) return null;
  const d = await res.json().catch(() => null);
  if (!d) return null;
  return {
    projectId: d.project_id,
    projectName: d.project_name,
    projectType: d.project_type ?? null,
    themeName: d.theme_name ?? null,
    practiceConfigured: Boolean(d.practice_configured),
    startsAt: d.starts_at ?? null,
    dueAt: d.due_at ?? null,
    timelinePercent: d.timeline_percent ?? null,
    participantsTotal: d.participants_total ?? 0,
    averageScore: d.average_score ?? 0,
    sessionsTotal: d.sessions_total ?? 0,
    inactiveCount: d.inactive_count ?? 0,
    testInCompleted: d.test_in_completed ?? 0,
    testOutCompleted: d.test_out_completed ?? 0,
    activeCount: d.active_count ?? 0,
    recurrentCount: d.recurrent_count ?? 0,
    testOutActive: Boolean(d.test_out_active),
    competencies: (d.competencies || []).map(mapRoomCompetency),
    growthRanking: (d.growth_ranking || []).map(mapRoomCompetency),
    quizWeakSpots: (d.quiz_weak_spots || []).map(
      (q: RoomQuizWeakSpot) => ({ name: q.name, average: q.average }),
    ),
    weeklyAverage: (d.weekly_average || []).map(
      (w: { week_start: string; average: number; scores_count: number }) => ({
        weekStart: w.week_start,
        average: w.average,
        scoresCount: w.scores_count,
      }),
    ),
    participants: (d.participants || []).map((p: {
      participant_profile_id: string;
      user_id: string | null;
      full_name: string;
      email: string | null;
      cody_alias?: string | null;
      has_account: boolean;
      average_score: number;
      sessions_count: number;
      last_activity: string | null;
      inactive: boolean;
      has_test_in: boolean;
      has_test_out: boolean;
      active_membership: boolean;
    }) => ({
      participantProfileId: p.participant_profile_id,
      userId: p.user_id,
      fullName: p.full_name,
      email: p.email,
      codyAlias: p.cody_alias ?? null,
      hasAccount: p.has_account,
      averageScore: p.average_score,
      sessionsCount: p.sessions_count,
      lastActivity: p.last_activity,
      inactive: p.inactive,
      hasTestIn: p.has_test_in,
      hasTestOut: p.has_test_out,
      activeMembership: p.active_membership,
    })),
  };
}

// ---- pagina omului (plic 30, ecranul 2) ----

export type PersonTheory = { name: string; testIn: number | null; testOut: number | null; delta: number | null };
export type PersonEvidence = {
  name: string;
  level: string;
  levelDescription: string;
  color: string;
  averageScore: number;
  sessionsCount: number;
  scoresCount: number;
  whyNotHigher: string;
};
export type PersonText = { id: string; summary: string; createdAt: string };
export type PersonSample = {
  id: string;
  realWeak: string | null;
  realImproved: string | null;
  inventedWeak: string | null;
  inventedImproved: string | null;
  createdAt: string;
};
export type TrainerNote = { id: string; note: string; createdAt: string };

export type PracticePerson = {
  projectId: string;
  projectName: string;
  participantProfileId: string;
  userId: string | null;
  fullName: string;
  email: string | null;
  hasAccount: boolean;
  durationDays: number | null;
  testInAverage: number | null;
  progressAverage: number;
  testOutAverage: number | null;
  sessionsCount: number;
  theory: PersonTheory[];
  evidence: PersonEvidence[];
  topProgress: PersonEvidence[];
  weeklyAverage: RoomWeekPoint[];
  quizWeakSpots: RoomQuizWeakSpot[];
  insightMoments: PersonText[];
  trainerRecommendations: PersonText[];
  sessionSamples: PersonSample[];
  trainerNotes: TrainerNote[];
};

type RawEvidence = {
  name: string;
  level: string;
  level_description: string;
  color: string;
  average_score: number;
  sessions_count: number;
  scores_count: number;
  why_not_higher: string;
};

function mapEvidence(e: RawEvidence): PersonEvidence {
  return {
    name: e.name,
    level: e.level,
    levelDescription: e.level_description,
    color: e.color,
    averageScore: e.average_score,
    sessionsCount: e.sessions_count,
    scoresCount: e.scores_count,
    whyNotHigher: e.why_not_higher,
  };
}

function mapText(t: { id: string; summary: string; created_at: string }): PersonText {
  return { id: t.id, summary: t.summary, createdAt: t.created_at };
}

export async function getPracticePerson(
  projectId: string,
  profileId: string,
  options: { headers?: HeadersInit } = {},
): Promise<PracticePerson | null> {
  let res: Response;
  try {
    res = await apiFetch(
      `${getApiBaseUrl()}/practice/projects/${projectId}/participants/${profileId}`,
      { cache: "no-store", credentials: "include", ...options },
    );
  } catch {
    return null;
  }
  if (!res.ok) return null;
  const d = await res.json().catch(() => null);
  if (!d) return null;
  return {
    projectId: d.project_id,
    projectName: d.project_name,
    participantProfileId: d.participant_profile_id,
    userId: d.user_id ?? null,
    fullName: d.full_name,
    email: d.email ?? null,
    hasAccount: Boolean(d.has_account),
    durationDays: d.duration_days ?? null,
    testInAverage: d.test_in_average ?? null,
    progressAverage: d.progress_average ?? 0,
    testOutAverage: d.test_out_average ?? null,
    sessionsCount: d.sessions_count ?? 0,
    theory: (d.theory || []).map((t: { name: string; test_in: number | null; test_out: number | null; delta: number | null }) => ({
      name: t.name, testIn: t.test_in, testOut: t.test_out, delta: t.delta,
    })),
    evidence: (d.evidence || []).map(mapEvidence),
    topProgress: (d.top_progress || []).map(mapEvidence),
    weeklyAverage: (d.weekly_average || []).map(
      (w: { week_start: string; average: number; scores_count: number }) => ({
        weekStart: w.week_start, average: w.average, scoresCount: w.scores_count,
      }),
    ),
    quizWeakSpots: (d.quiz_weak_spots || []).map((q: RoomQuizWeakSpot) => ({ name: q.name, average: q.average })),
    insightMoments: (d.insight_moments || []).map(mapText),
    trainerRecommendations: (d.trainer_recommendations || []).map(mapText),
    sessionSamples: (d.session_samples || []).map((s: {
      id: string; real_weak: string | null; real_improved: string | null;
      invented_weak: string | null; invented_improved: string | null; created_at: string;
    }) => ({
      id: s.id,
      realWeak: s.real_weak,
      realImproved: s.real_improved,
      inventedWeak: s.invented_weak,
      inventedImproved: s.invented_improved,
      createdAt: s.created_at,
    })),
    trainerNotes: (d.trainer_notes || []).map(
      (n: { id: string; note: string; created_at: string }) => ({
        id: n.id, note: n.note, createdAt: n.created_at,
      }),
    ),
  };
}

export async function addTrainerNote(
  projectId: string,
  profileId: string,
  note: string,
): Promise<TrainerNote> {
  const res = await apiFetch(
    `${getApiBaseUrl()}/practice/projects/${projectId}/participants/${profileId}/notes`,
    {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ note }),
    },
  );
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err?.error?.message || err.detail || "Nu am putut salva nota.");
  }
  const n = await res.json();
  return { id: n.id, note: n.note, createdAt: n.created_at };
}

// ---- invitatiile in forma de training (plic 30) ----

export type TrainingInvitation = {
  participantProfileId: string;
  fullName: string;
  email: string | null;
  /** I s-a facut contul. */
  invited: boolean;
  invitedAt: string | null;
  /** Si-a pus parola lui, deci poate intra. */
  hasAccount: boolean;
  hasTestIn: boolean;
};

export type TrainingInvitationSent = {
  participantProfileId: string;
  fullName: string | null;
  email: string | null;
  inviteUrl: string | null;
  /** A intrat in coada — NU ca a ajuns la om. Plecarea se intampla mai tarziu si poate esua. */
  emailQueued: boolean;
  error: string | null;
};

export async function getTrainingInvitations(
  projectId: string,
  options: { headers?: HeadersInit } = {},
): Promise<TrainingInvitation[]> {
  let res: Response;
  try {
    res = await apiFetch(`${getApiBaseUrl()}/practice/projects/${projectId}/invitations`, {
      cache: "no-store",
      credentials: "include",
      ...options,
    });
  } catch {
    return [];
  }
  if (!res.ok) return [];
  const data = await res.json().catch(() => []);
  return (data || []).map((r: {
    participant_profile_id: string;
    full_name: string;
    email: string | null;
    invited: boolean;
    invited_at: string | null;
    has_account: boolean;
    has_test_in: boolean;
  }) => ({
    participantProfileId: r.participant_profile_id,
    fullName: r.full_name,
    email: r.email,
    invited: r.invited,
    invitedAt: r.invited_at,
    hasAccount: r.has_account,
    hasTestIn: r.has_test_in,
  }));
}

/**
 * Trimite invitatiile pentru un proiect de training.
 *
 * La training invitatia e la CONT, nu la un chestionar: se face contul omului si
 * i se trimite un link prin care isi pune parola. Ruta obisnuita de invitatii e
 * legata de asignari de chestionar, si asa trebuie sa ramana — la coaching
 * legatura ESTE sarcina.
 *
 * Linkul se intoarce chiar si cand emailul nu pleaca, si se poate arata o singura
 * data: in baza nu se pastreaza decat amprenta lui.
 */
export async function sendTrainingInvitations(
  projectId: string,
  participantProfileIds: string[],
): Promise<TrainingInvitationSent[]> {
  const res = await apiFetch(`${getApiBaseUrl()}/practice/projects/${projectId}/invitations`, {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ participant_profile_ids: participantProfileIds }),
  });
  if (!res.ok) {
    const detaliu = await res.json().catch(() => null);
    throw new Error(detaliu?.detail ?? "Nu am putut trimite invitatiile.");
  }
  const data = await res.json();
  return (data || []).map((r: {
    participant_profile_id: string;
    full_name: string | null;
    email: string | null;
    invite_url: string | null;
    email_queued: boolean;
    error: string | null;
  }) => ({
    participantProfileId: r.participant_profile_id,
    fullName: r.full_name,
    email: r.email,
    inviteUrl: r.invite_url,
    emailQueued: r.email_queued,
    error: r.error,
  }));
}

/** Plicul 278-A: dacă vocea e aprinsă pe server (🎧 apare numai atunci). */
export async function getVoceStare(): Promise<boolean> {
  const res = await apiFetch(`${getApiBaseUrl()}/practice/voce`);
  if (!res.ok) throw new Error("voce");
  const data = (await res.json()) as { activa?: boolean };
  return data.activa === true;
}
