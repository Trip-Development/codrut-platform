import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { PracticeWorkspace } from "./PracticeWorkspace";

// Textele aprobate, scrise aici de mână (nu importate): pe bază fișierul trebuie să se încarce,
// ca paza w6 să fie verde și celelalte să pice cu motivul lor (🎧 lipsește). Amprentele lor le
// verifică b2 în ButonulConversatiei.test.tsx.
const TEXTE_VOCE = {
  porneste: "Pornește conversația cu voce",
  opreste: "Oprește conversația cu voce",
  vorbeste: "Cody vorbește...",
  eticheta: "Voce generată de AI",
} as const;

// Plicul 332 (CI-322-2): când răspunsul închide sesiunea (plafonul de replici), vocea tace odată cu
// eticheta „Voce generată de AI”. API, Audio și microfon sunt false (ca în PracticeWorkspace.voce.test.tsx).

const mic = vi.hoisted(() => ({
  onTranscript: null as null | ((t: string) => void),
  start: vi.fn(),
  stop: vi.fn(),
  renunta: vi.fn(),
}));
vi.mock("@/hooks/useVoiceToText", () => ({
  useVoiceToText: (o: { onTranscript: (t: string) => void }) => {
    mic.onTranscript = o.onTranscript;
    return {
      isListening: false,
      isTranscribing: false,
      startListening: mic.start,
      stopListening: mic.stop,
      renunta: mic.renunta,
      error: null,
    };
  },
}));

const api = vi.hoisted(() => ({
  getPracticeConsent: vi.fn(),
  givePracticeConsent: vi.fn(),
  startPracticeSession: vi.fn(),
  submitPracticeTurn: vi.fn(),
  submitPracticeTurnTreptat: vi.fn(),
  endPracticeSession: vi.fn(),
  getConversatiaNeincheiata: vi.fn(),
  getPracticeSessionHistory: vi.fn(),
  getVoceStare: vi.fn(),
}));
const { PracticeError } = vi.hoisted(() => ({
  PracticeError: class extends Error {
    code = "x";
    details = {};
  },
}));
vi.mock("@/api/practice", () => ({ ...api, PracticeError }));

class AudioFals {
  static facute: AudioFals[] = [];
  src = "";
  preload = "";
  ascultatori: Record<string, Set<() => void>> = {};
  play = vi.fn(() => Promise.resolve());
  pause = vi.fn();
  load = vi.fn();
  constructor() {
    AudioFals.facute.push(this);
  }
  setAttribute() {}
  removeAttribute(k: string) {
    if (k === "src") this.src = "";
  }
  addEventListener(t: string, f: () => void) {
    (this.ascultatori[t] ??= new Set()).add(f);
  }
  removeEventListener(t: string, f: () => void) {
    this.ascultatori[t]?.delete(f);
  }
  trimite(t: string) {
    for (const f of [...(this.ascultatori[t] ?? [])]) f();
  }
}
const el = () => AudioFals.facute[0];

const SALUT = {
  id: "cody-1",
  sessionId: "sesiune-1",
  ordinal: 1,
  role: "actor" as const,
  text: "Salut. Ești gata să începem un joc de rol?",
  createdAt: "2026-12-07T09:59:00Z",
  expiresAt: "2027-01-06T09:59:00Z",
  voce: ["scena" as const],
};
const OMUL = {
  ...SALUT,
  id: "om-2",
  ordinal: 2,
  role: "participant" as const,
  text: "Înțeleg ce spui.",
  voce: undefined,
};
const PERSONAJ = {
  ...SALUT,
  id: "cody-3",
  ordinal: 3,
  text: "Ana: „Bine, dar până vineri trebuie gata.”",
  evaluareVine: true,
  voce: ["personaj" as const],
};
function sesiune(kind = "roleplay", state = "open", textTreptat = false) {
  return {
    id: "sesiune-1",
    kind,
    state,
    turnCount: 1,
    firstTurn: SALUT,
    textTreptat,
  };
}

beforeEach(() => {
  Element.prototype.scrollIntoView = vi.fn();
  for (const f of Object.values(api)) f.mockReset();
  mic.start.mockReset();
  AudioFals.facute = [];
  vi.stubGlobal("Audio", AudioFals);
  vi.stubGlobal(
    "fetch",
    vi.fn(() => Promise.resolve({ blob: () => Promise.resolve(new Blob()) })),
  );
  URL.createObjectURL = vi.fn(() => "blob:sunet-tacut");
  api.getPracticeConsent.mockResolvedValue({ acordat: true, amprenta: "a" });
  api.getConversatiaNeincheiata.mockResolvedValue(null);
  api.getVoceStare.mockResolvedValue(true);
  api.startPracticeSession.mockResolvedValue(sesiune());
});
afterEach(() => {
  vi.useRealTimers();
  cleanup();
  vi.unstubAllGlobals();
});

async function deschide() {
  render(<PracticeWorkspace projectId="proiect-1" />);
  fireEvent.click(screen.getByRole("button", { name: "Începe conversația" }));
  return (await screen.findByPlaceholderText(
    /Scrie un mesaj/,
  )) as HTMLTextAreaElement;
}
describe("PracticeWorkspace — vocea tace la închiderea venită din răspuns (plicul 332)", () => {
  async function trimiteCuVoceaPornita(caseta: HTMLTextAreaElement) {
    fireEvent.click(
      await screen.findByRole("button", { name: TEXTE_VOCE.porneste }),
    );
    expect(el().play).toHaveBeenCalledTimes(1);
    expect(el().src).toBe("/api/practice/voce/replica/cody-1/0");
    expect(el().pause).not.toHaveBeenCalled();
    fireEvent.change(caseta, { target: { value: OMUL.text } });
    fireEvent.click(screen.getByRole("button", { name: "Trimite" }));
  }

  it("i1 · plafonul închide sesiunea cât vocea citește: sunetul se oprește și eticheta dispare", async () => {
    api.submitPracticeTurn.mockResolvedValue({
      participantTurn: OMUL,
      actorTurn: null,
      sessionState: "closed",
    });
    const caseta = await deschide();
    await trimiteCuVoceaPornita(caseta);
    await waitFor(() =>
      expect(api.submitPracticeTurn).toHaveBeenCalledTimes(1),
    );
    await waitFor(() =>
      expect(screen.queryByText(TEXTE_VOCE.eticheta)).toBeNull(),
    );
    expect(el().pause).toHaveBeenCalled();
    expect(el().play).toHaveBeenCalledTimes(1);
  });

  it("i2 · același lucru pe drumul textului treptat", async () => {
    api.startPracticeSession.mockResolvedValue(
      sesiune("roleplay", "open", true),
    );
    api.submitPracticeTurnTreptat.mockResolvedValue({
      participantTurn: OMUL,
      actorTurn: null,
      sessionState: "closed",
    });
    const caseta = await deschide();
    await trimiteCuVoceaPornita(caseta);
    await waitFor(() =>
      expect(api.submitPracticeTurnTreptat).toHaveBeenCalledTimes(1),
    );
    await waitFor(() =>
      expect(screen.queryByText(TEXTE_VOCE.eticheta)).toBeNull(),
    );
    expect(el().pause).toHaveBeenCalled();
  });

  it("i3 · pază: un răspuns care lasă sesiunea deschisă NU oprește vocea", async () => {
    api.submitPracticeTurn.mockResolvedValue({
      participantTurn: OMUL,
      actorTurn: PERSONAJ,
      sessionState: "open",
    });
    const caseta = await deschide();
    await trimiteCuVoceaPornita(caseta);
    await screen.findByText(/Ana: „Bine/);
    expect(screen.getByText(TEXTE_VOCE.eticheta)).toBeTruthy();
    expect(
      screen.getByRole("button", { name: TEXTE_VOCE.opreste }),
    ).toBeTruthy();
    expect(el().pause).not.toHaveBeenCalled();
  });

  it("i4 · pază: o trimitere care pică NU oprește vocea", async () => {
    api.submitPracticeTurn.mockRejectedValue(new Error("Rețeaua a căzut"));
    const caseta = await deschide();
    await trimiteCuVoceaPornita(caseta);
    await screen.findByText("Rețeaua a căzut");
    expect(screen.getByText(TEXTE_VOCE.eticheta)).toBeTruthy();
    expect(el().pause).not.toHaveBeenCalled();
  });

  it("i5 · 🎧 apăsat cât se încheie sesiunea de mână: la închidere sunetul se oprește și eticheta dispare", async () => {
    let incheie!: (v: unknown) => void;
    api.endPracticeSession.mockReturnValue(
      new Promise((ok) => {
        incheie = ok;
      }),
    );
    await deschide();
    fireEvent.click(screen.getByRole("button", { name: "Încheie sesiunea" }));
    await waitFor(() =>
      expect(api.endPracticeSession).toHaveBeenCalledTimes(1),
    );
    fireEvent.click(
      await screen.findByRole("button", { name: TEXTE_VOCE.porneste }),
    );
    expect(el().play).toHaveBeenCalledTimes(1);
    expect(el().pause).not.toHaveBeenCalled();
    incheie({
      session: sesiune("roleplay", "closed"),
      summary: "Gata.",
      pointsEarned: [],
    });
    await waitFor(() =>
      expect(screen.queryByText(TEXTE_VOCE.eticheta)).toBeNull(),
    );
    expect(el().pause).toHaveBeenCalled();
    expect(el().play).toHaveBeenCalledTimes(1);
  });
});
