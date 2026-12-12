import { readFileSync } from "node:fs";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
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

// Plicul 278-A: 🎧 conversația cu voce pe ecranul de exersare. API, Audio și microfon sunt false.

const mic = vi.hoisted(() => ({
  onTranscript: null as null | ((t: string) => void),
  start: vi.fn(),
  stop: vi.fn(),
  renunta: vi.fn(),
}));
vi.mock("@/hooks/useVoiceToText", () => ({
  useVoiceToText: (o: { onTranscript: (t: string) => void }) => {
    mic.onTranscript = o.onTranscript;
    return { isListening: false, isTranscribing: false, startListening: mic.start, stopListening: mic.stop, renunta: mic.renunta, error: null };
  },
}));

const api = vi.hoisted(() => ({
  getPracticeConsent: vi.fn(),
  givePracticeConsent: vi.fn(),
  startPracticeSession: vi.fn(),
  submitPracticeTurn: vi.fn(),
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
const OMUL = { ...SALUT, id: "om-2", ordinal: 2, role: "participant" as const, text: "Înțeleg ce spui.", voce: undefined };
const PERSONAJ = {
  ...SALUT,
  id: "cody-3",
  ordinal: 3,
  text: "Ana: „Bine, dar până vineri trebuie gata.”",
  evaluareVine: true,
  voce: ["personaj" as const],
};
const CU_NOTA = {
  ...PERSONAJ,
  text: "Ana: „Bine, dar până vineri trebuie gata.”\n\n***\n\nAi cerut clar un termen.",
  evaluareVine: false,
  voce: ["personaj" as const, "profesor" as const],
};

function sesiune(kind = "roleplay", state = "open") {
  return { id: "sesiune-1", kind, state, turnCount: 1, firstTurn: SALUT };
}

beforeEach(() => {
  Element.prototype.scrollIntoView = vi.fn();
  for (const f of Object.values(api)) f.mockReset();
  mic.start.mockReset();
  AudioFals.facute = [];
  vi.stubGlobal("Audio", AudioFals);
  vi.stubGlobal("fetch", vi.fn(() => Promise.resolve({ blob: () => Promise.resolve(new Blob()) })));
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
  return (await screen.findByPlaceholderText(/Scrie un mesaj/)) as HTMLTextAreaElement;
}
const casca = () => screen.queryByRole("button", { name: TEXTE_VOCE.porneste });
async function sfarsit() {
  await act(async () => {
    el().trimite("playing");
    el().trimite("ended");
    await Promise.resolve();
  });
}

describe("PracticeWorkspace — 🎧 (plicul 278-A)", () => {
  it("w1 · 🎧 apare numai în role-play deschis, cu vocea aprinsă", async () => {
    await deschide();
    expect(await screen.findByRole("button", { name: TEXTE_VOCE.porneste })).toBeTruthy();
    expect(screen.getByText(TEXTE_VOCE.eticheta)).toBeTruthy();
    cleanup();
    api.getVoceStare.mockResolvedValue(false);
    await deschide();
    await act(async () => {});
    expect(casca()).toBeNull();
    expect(screen.queryByText(TEXTE_VOCE.eticheta)).toBeNull();
    cleanup();
    api.getVoceStare.mockRejectedValue(new Error("x"));
    await deschide();
    await act(async () => {});
    expect(casca()).toBeNull();
    cleanup();
    api.getVoceStare.mockResolvedValue(true);
    api.startPracticeSession.mockResolvedValue(sesiune("knowledge"));
    await deschide().catch(() => null);
    await act(async () => {});
    expect(casca()).toBeNull();
    cleanup();
    api.startPracticeSession.mockResolvedValue(sesiune("roleplay", "closed"));
    render(<PracticeWorkspace projectId="proiect-1" />);
    fireEvent.click(screen.getByRole("button", { name: "Începe conversația" }));
    await act(async () => {});
    expect(casca()).toBeNull();
  });

  it("w2 · fără butoane la replici: niciun „Ascultă”, textul baloanelor neschimbat", async () => {
    await deschide();
    await screen.findByRole("button", { name: TEXTE_VOCE.porneste });
    expect(screen.queryByText(/Ascultă/)).toBeNull();
    expect(screen.getByText(SALUT.text)).toBeTruthy();
  });

  it("w3 · cap-coadă: 🎧 → ultima replică; replica nouă se citește singură; nota din fundal se citește", async () => {
    const caseta = await deschide();
    fireEvent.click(await screen.findByRole("button", { name: TEXTE_VOCE.porneste }));
    expect(el().play).toHaveBeenCalledTimes(1);
    expect(el().src).toBe("/api/practice/voce/replica/cody-1/0");
    await sfarsit();
    vi.useFakeTimers({
      shouldAdvanceTime: true,
      toFake: ["setTimeout", "clearTimeout", "setInterval", "clearInterval", "Date"],
    });
    api.submitPracticeTurn.mockResolvedValue({ participantTurn: OMUL, actorTurn: PERSONAJ, sessionState: "open" });
    api.getPracticeSessionHistory.mockResolvedValue({ session: sesiune(), turns: [SALUT, OMUL, CU_NOTA] });
    fireEvent.change(caseta, { target: { value: "Înțeleg ce spui." } });
    fireEvent.click(screen.getByRole("button", { name: "Trimite" }));
    await screen.findByText(/Ana: „Bine/);
    await waitFor(() => expect(el().src).toBe("/api/practice/voce/replica/cody-3/0"));
    await sfarsit();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(2100);
    });
    await waitFor(() => expect(el().src).toBe("/api/practice/voce/replica/cody-3/1"));
    expect(screen.getByText(TEXTE_VOCE.vorbeste)).toBeTruthy();
  });

  it("w4 · ieșirile: „Încheie sesiunea” și „← Înapoi” opresc vocea", async () => {
    api.endPracticeSession.mockResolvedValue({ session: sesiune("roleplay", "closed"), summary: null, pointsEarned: [] });
    await deschide();
    fireEvent.click(await screen.findByRole("button", { name: TEXTE_VOCE.porneste }));
    expect(screen.getByRole("button", { name: TEXTE_VOCE.opreste })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "← Înapoi" }));
    expect(el().pause).toHaveBeenCalled();
    cleanup();
    AudioFals.facute = [];
    await deschide();
    fireEvent.click(await screen.findByRole("button", { name: TEXTE_VOCE.porneste }));
    fireEvent.click(screen.getByRole("button", { name: /Încheie sesiunea/ }));
    expect(el().pause).toHaveBeenCalled();
  });

  it("w5 · fără pornire singură: cu 🎧 oprit nimic nu sună; nicăieri redare automată", async () => {
    const caseta = await deschide();
    await screen.findByRole("button", { name: TEXTE_VOCE.porneste });
    api.submitPracticeTurn.mockResolvedValue({ participantTurn: OMUL, actorTurn: CU_NOTA, sessionState: "open" });
    fireEvent.change(caseta, { target: { value: "Înțeleg ce spui." } });
    fireEvent.click(screen.getByRole("button", { name: "Trimite" }));
    await screen.findByText(/Ana: „Bine/);
    expect(AudioFals.facute).toHaveLength(0);
    for (const f of [
      "src/components/voce/difuzorul.ts",
      "src/components/voce/useConversatiaCuVoce.ts",
      "src/components/voce/ButonulConversatiei.tsx",
      "src/app/participant/practice/PracticeWorkspace.tsx",
      "src/app/participant/replica-zilei/ReplicaZilei.tsx",
    ]) {
      expect(readFileSync(f, "utf8").toLowerCase().includes("auto" + "play"), f).toBe(false);
    }
  });

  it("w6 · pază: microfonul ca azi — transcrierea intră în casetă și nu pleacă", async () => {
    const caseta = await deschide();
    fireEvent.click(screen.getByTitle("Vorbește (microfon)"));
    expect(mic.start).toHaveBeenCalledTimes(1);
    act(() => mic.onTranscript?.("Bună ziua."));
    expect(caseta.value).toBe("Bună ziua.");
    expect(api.submitPracticeTurn).not.toHaveBeenCalled();
  });

  it("w7 · cu 🎧 pornit, 🎤 atins de om: pornește la atingere, transcrierea pleacă singură, o singură dată (278-B)", async () => {
    api.submitPracticeTurn.mockResolvedValue({ participantTurn: { ...OMUL, text: "Bună ziua." }, actorTurn: null, sessionState: "open" });
    const caseta = await deschide();
    fireEvent.click(await screen.findByRole("button", { name: TEXTE_VOCE.porneste }));
    expect(mic.start).not.toHaveBeenCalled();
    fireEvent.click(screen.getByTitle("Vorbește (microfon)"));
    expect(mic.start).toHaveBeenCalledTimes(1);
    await act(async () => mic.onTranscript?.("Bună ziua."));
    await waitFor(() => expect(api.submitPracticeTurn).toHaveBeenCalledTimes(1));
    expect(api.submitPracticeTurn).toHaveBeenCalledWith("sesiune-1", "Bună ziua.");
    expect(caseta.value).toBe("");
  });
});
