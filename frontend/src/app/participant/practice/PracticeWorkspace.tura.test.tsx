import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { PracticeWorkspace } from "./PracticeWorkspace";

// Plicul 320: după o rețea ruptă, aceeași replică pleacă cu aceeași cheie; 🎧 pornit cât curge
// textul citește numai replica nouă. API, Audio și microfon sunt false. Texte inventate.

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

const RASPUNS = { participantTurn: OMUL, actorTurn: PERSONAJ, sessionState: "open" };
const cheile = () => api.submitPracticeTurnTreptat.mock.calls.map((apel) => apel[3] as string | undefined);

/** Prima trimitere: o bucată, apoi rețeaua se rupe; textul se întoarce în căsuță. */
async function trimiteSiRupe(caseta: HTMLTextAreaElement) {
  const a = treptatAmanat();
  await trimite(caseta);
  await act(async () => a.laBucata("Mara: „Vineri"));
  await act(async () => a.respinge(new Error(EROARE)));
  expect(caseta.value).toBe(OMUL.text);
}

describe("PracticeWorkspace — o tură, o singură dată (plicul 320)", () => {
  it("t1 · eroare, apoi „Trimite” cu același text: aceeași cheie", async () => {
    const caseta = await deschide();
    await trimiteSiRupe(caseta);
    api.submitPracticeTurnTreptat.mockResolvedValue(RASPUNS);
    await trimite(caseta);
    await screen.findByText(PERSONAJ.text);
    const [prima, aDoua] = cheile();
    expect(cheile()).toHaveLength(2);
    expect(prima).toMatch(/^[A-Za-z0-9-]{16,64}$/);
    expect(aDoua).toBe(prima);
  });

  it("t2 · eroare, apoi alt text: altă cheie", async () => {
    const caseta = await deschide();
    await trimiteSiRupe(caseta);
    api.submitPracticeTurnTreptat.mockResolvedValue(RASPUNS);
    await trimite(caseta, "Vreau raportul joi.");
    await screen.findByText(PERSONAJ.text);
    const [prima, aDoua] = cheile();
    expect(aDoua).toMatch(/^[A-Za-z0-9-]{16,64}$/);
    expect(aDoua).not.toBe(prima);
  });

  it("t3 · după un succes, același text din nou: altă cheie", async () => {
    const caseta = await deschide();
    api.submitPracticeTurnTreptat.mockResolvedValue(RASPUNS);
    await trimite(caseta);
    await screen.findByText(PERSONAJ.text);
    await trimite(caseta);
    const [prima, aDoua] = cheile();
    expect(prima).toMatch(/^[A-Za-z0-9-]{16,64}$/);
    expect(aDoua).toMatch(/^[A-Za-z0-9-]{16,64}$/);
    expect(aDoua).not.toBe(prima);
  });

  it("t4 · fără textul treptat: ruta veche, cu două argumente, ca înainte", async () => {
    api.startPracticeSession.mockResolvedValue(sesiune());
    api.submitPracticeTurn.mockResolvedValue(RASPUNS);
    const caseta = await deschide();
    await trimite(caseta);
    await screen.findByText(PERSONAJ.text);
    expect(api.submitPracticeTurn.mock.calls).toEqual([["sesiune-1", OMUL.text]]);
    expect(api.submitPracticeTurnTreptat).not.toHaveBeenCalled();
  });

  it("t5 · 🎧 pornit cât curge textul: nimic din replicile vechi, apoi numai replica nouă, o dată", async () => {
    const a = treptatAmanat();
    const caseta = await deschide();
    const casca = await screen.findByRole("button", { name: "Pornește conversația cu voce" });
    await trimite(caseta);
    await act(async () => a.laBucata("Mara: „Vineri e greu"));
    fireEvent.click(casca);
    await act(async () => {});
    expect(AudioFals.redate.filter((s) => s.includes("/voce/replica/"))).toEqual([]);
    await act(async () => a.rezolva(RASPUNS));
    await waitFor(() => expect(el().src).toBe("/api/practice/voce/replica/cody-3/0"));
    expect(AudioFals.redate.filter((s) => s.includes("/voce/replica/"))).toEqual([
      "/api/practice/voce/replica/cody-3/0",
    ]);
  });
});
