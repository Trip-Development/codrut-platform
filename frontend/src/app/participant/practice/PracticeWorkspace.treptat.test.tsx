import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { PracticeWorkspace } from "./PracticeWorkspace";

// Plicul 313: textul care apare treptat, partea de ecran. API, Audio și microfon sunt false;
// `submitPracticeTurnTreptat` primește bucățile din test. Texte inventate.

const mic = vi.hoisted(() => ({ start: vi.fn() }));
vi.mock("@/hooks/useVoiceToText", () => ({
  useVoiceToText: () => ({
    isListening: false,
    isTranscribing: false,
    startListening: mic.start,
    stopListening: vi.fn(),
    renunta: vi.fn(),
    error: null,
  }),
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
  static redate: string[] = [];
  src = "";
  preload = "";
  ascultatori: Record<string, Set<() => void>> = {};
  play = vi.fn(() => {
    AudioFals.redate.push(this.src);
    return Promise.resolve();
  });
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
  text: "Salut. Începem jocul de rol?",
  createdAt: "2026-12-20T09:59:00Z",
  expiresAt: "2027-01-19T09:59:00Z",
  voce: ["scena" as const],
};
const OMUL = { ...SALUT, id: "om-2", ordinal: 2, role: "participant" as const, text: "Vreau raportul vineri.", voce: undefined };
const PERSONAJ = {
  ...SALUT,
  id: "cody-3",
  ordinal: 3,
  text: "Mara: „Vineri e greu, dar o să încerc.”",
  evaluareVine: false,
  voce: ["personaj" as const],
};

const S1 = "Cody scrie...";
const EROARE = "Nu am putut trimite mesajul";

function sesiune(textTreptat?: boolean, kind = "roleplay") {
  return {
    id: "sesiune-1",
    kind,
    state: "open",
    turnCount: 1,
    firstTurn: SALUT,
    ...(textTreptat === undefined ? {} : { textTreptat }),
  };
}

type Amanat = {
  laBucata: (t: string) => void;
  rezolva: (r: unknown) => void;
  respinge: (e: Error) => void;
};

function treptatAmanat(): Amanat {
  const a = {} as Amanat;
  api.submitPracticeTurnTreptat.mockImplementation(
    (_id: string, _text: string, laBucata: (t: string) => void) =>
      new Promise((rezolva, respinge) => {
        a.laBucata = laBucata;
        a.rezolva = rezolva;
        a.respinge = respinge;
      }),
  );
  return a;
}

beforeEach(() => {
  Element.prototype.scrollIntoView = vi.fn();
  for (const f of Object.values(api)) f.mockReset();
  mic.start.mockReset();
  AudioFals.facute = [];
  AudioFals.redate = [];
  vi.stubGlobal("Audio", AudioFals);
  vi.stubGlobal("fetch", vi.fn(() => Promise.resolve({ blob: () => Promise.resolve(new Blob()) })));
  URL.createObjectURL = vi.fn(() => "blob:sunet-tacut");
  api.getPracticeConsent.mockResolvedValue({ acordat: true, amprenta: "a" });
  api.getConversatiaNeincheiata.mockResolvedValue(null);
  api.getVoceStare.mockResolvedValue(true);
  api.startPracticeSession.mockResolvedValue(sesiune(true));
  api.getPracticeSessionHistory.mockResolvedValue({ session: sesiune(true), turns: [SALUT, OMUL, PERSONAJ] });
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

async function deschide() {
  render(<PracticeWorkspace projectId="proiect-1" />);
  fireEvent.click(screen.getByRole("button", { name: "Începe conversația" }));
  return (await screen.findByPlaceholderText(/Scrie un mesaj/)) as HTMLTextAreaElement;
}

async function trimite(caseta: HTMLTextAreaElement, text = OMUL.text) {
  fireEvent.change(caseta, { target: { value: text } });
  fireEvent.click(screen.getByRole("button", { name: "Trimite" }));
  await act(async () => {});
}

describe("PracticeWorkspace — textul treptat (plicul 313)", () => {
  it("t1 · „Cody scrie...”, apoi bula personajului crește cu fiecare bucată; caseta rămâne blocată", async () => {
    const a = treptatAmanat();
    const caseta = await deschide();
    await trimite(caseta);
    // Plicul 320: al patrulea argument e cheia turei.
    expect(api.submitPracticeTurnTreptat).toHaveBeenCalledWith("sesiune-1", OMUL.text, expect.any(Function), expect.any(String));
    expect(screen.getByText(S1)).toBeTruthy();
    await act(async () => a.laBucata("Mara: „Vineri "));
    expect(screen.getByText(/Mara: „Vineri/)).toBeTruthy();
    expect(screen.queryByText(S1)).toBeNull();
    await act(async () => a.laBucata("e greu.”"));
    expect(screen.getByText("Mara: „Vineri e greu.”")).toBeTruthy();
    expect(caseta.disabled).toBe(true);
  });

  it("t2 · după `gata`: rândurile de la server, nicio bulă provizorie rămasă", async () => {
    const a = treptatAmanat();
    const caseta = await deschide();
    await trimite(caseta);
    await act(async () => a.laBucata("Mara: „Vineri e greu"));
    await act(async () => a.rezolva({ participantTurn: OMUL, actorTurn: PERSONAJ, sessionState: "open" }));
    expect(screen.getByText(PERSONAJ.text)).toBeTruthy();
    expect(screen.queryByText("Mara: „Vineri e greu")).toBeNull();
    expect(screen.getAllByText(OMUL.text)).toHaveLength(1);
    expect(screen.queryByText(S1)).toBeNull();
    await waitFor(() => expect(caseta.disabled).toBe(false));
  });

  it("t3 · eroare după o bucată: mesajul de azi, ambele bule scoase, textul înapoi în căsuță", async () => {
    const a = treptatAmanat();
    const caseta = await deschide();
    await trimite(caseta);
    await act(async () => a.laBucata("Mara: „Vineri"));
    await act(async () => a.respinge(new Error(EROARE)));
    expect(screen.getByText(EROARE)).toBeTruthy();
    expect(screen.queryByText(/Mara: „Vineri/)).toBeNull();
    expect(screen.queryAllByText(OMUL.text, { ignore: "textarea, script, style" })).toHaveLength(0);
    expect(caseta.value).toBe(OMUL.text);
  });

  it("t4 · fără `textTreptat`, sau în afara jocului de rol: drumul de azi", async () => {
    api.startPracticeSession.mockResolvedValue(sesiune());
    api.submitPracticeTurn.mockResolvedValue({ participantTurn: OMUL, actorTurn: PERSONAJ, sessionState: "open" });
    let caseta = await deschide();
    await trimite(caseta);
    await screen.findByText(PERSONAJ.text);
    expect(api.submitPracticeTurn).toHaveBeenCalledWith("sesiune-1", OMUL.text);
    expect(api.submitPracticeTurnTreptat).not.toHaveBeenCalled();

    cleanup();
    api.submitPracticeTurn.mockClear();
    api.startPracticeSession.mockResolvedValue(sesiune(true, "knowledge"));
    caseta = await deschide();
    await trimite(caseta);
    await screen.findByText(PERSONAJ.text);
    expect(api.submitPracticeTurn).toHaveBeenCalledWith("sesiune-1", OMUL.text);
    expect(api.submitPracticeTurnTreptat).not.toHaveBeenCalled();
  });

  it("t5 · cu 🎧: vocea citește o singură dată rândul final, niciodată bula provizorie", async () => {
    const a = treptatAmanat();
    const caseta = await deschide();
    fireEvent.click(await screen.findByRole("button", { name: "Pornește conversația cu voce" }));
    expect(el().play).toHaveBeenCalledTimes(1);
    expect(el().src).toBe("/api/practice/voce/replica/cody-1/0");
    await act(async () => {
      el().trimite("playing");
      el().trimite("ended");
      await Promise.resolve();
    });
    await trimite(caseta);
    await act(async () => a.laBucata("Mara: „Vineri e greu"));
    await act(async () => a.laBucata(", dar o să încerc.”"));
    expect(el().play).toHaveBeenCalledTimes(1);
    await act(async () => a.rezolva({ participantTurn: OMUL, actorTurn: PERSONAJ, sessionState: "open" }));
    await waitFor(() => expect(el().src).toBe("/api/practice/voce/replica/cody-3/0"));
    expect(AudioFals.redate.filter((s) => s.includes("cody-3"))).toEqual(["/api/practice/voce/replica/cody-3/0"]);
    expect(AudioFals.redate.some((s) => s.includes("treptat"))).toBe(false);
    expect(AudioFals.redate).toHaveLength(2);
  });
});
