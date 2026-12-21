/**
 * Plicul 278-B — conversația cu voce, partea B: cu 🎧 pornit, microfonul pornește singur după ce
 * Cody termină de vorbit, iar replica transcrisă pleacă singură.
 *
 * Ecranul întreg, cu cârligul ADEVĂRAT al microfonului și conversația ADEVĂRATĂ cu voce. False sunt
 * numai browserul (`MediaRecorder`, `getUserMedia`, `AudioContext`, `Audio`) și API-ul. Analizorul dă
 * linie dreaptă (tăcere), deci oprirea pe tăcere vine singură după 6 s, ca în
 * `PracticeWorkspace.microfon.test.tsx`. 0 apeluri plătite.
 *
 * CI-278B-5: fișierul nu importă niciun modul nou; pauza dinainte de microfon e scrisă ca număr.
 */
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi, type Mock } from "vitest";

import { TEXTE_MICROFON } from "@/hooks/useVoiceToText";
import { PracticeWorkspace } from "./PracticeWorkspace";

const PAUZA_MS = 300;
const TEXTE_VOCE = {
  porneste: "Pornește conversația cu voce",
  opreste: "Oprește conversația cu voce",
  nuMerge: "Vocea nu merge acum. Continuăm în scris.",
} as const;

const api = vi.hoisted(() => ({
  getPracticeConsent: vi.fn(),
  givePracticeConsent: vi.fn(),
  startPracticeSession: vi.fn(),
  submitPracticeTurn: vi.fn(),
  endPracticeSession: vi.fn(),
  transcribeAudio: vi.fn(),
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

function pregatesteBrowserul() {
  let onstop: (() => void) | null = null;
  class RecorderFals {
    state = "recording";
    ondataavailable: ((e: { data: Blob }) => void) | null = null;
    set onstop(f: () => void) {
      onstop = f;
    }
    start() {}
    stop() {
      this.state = "inactive";
      onstop?.();
    }
    static isTypeSupported() {
      return true;
    }
  }
  vi.stubGlobal("MediaRecorder", RecorderFals);
  vi.stubGlobal("Blob", class extends Blob {
    get size() {
      return 5000;
    }
  });
  vi.stubGlobal("navigator", {
    ...navigator,
    mediaDevices: { getUserMedia: vi.fn().mockResolvedValue({ getTracks: () => [] }) },
  });
  vi.stubGlobal("AudioContext", class {
    state = "running";
    currentTime = 0;
    createAnalyser() {
      return { fftSize: 512, frequencyBinCount: 256, getByteTimeDomainData: (a: Uint8Array) => a.fill(128), connect: () => {} };
    }
    createMediaStreamSource() {
      return { connect: () => {} };
    }
    createOscillator() {
      return { type: "", frequency: { setValueAtTime: () => {} }, connect: () => {}, start: () => {}, stop: () => {} };
    }
    createGain() {
      return { gain: { setValueAtTime: () => {}, exponentialRampToValueAtTime: () => {} }, connect: () => {} };
    }
    close() {
      return Promise.resolve();
    }
    get destination() {
      return {};
    }
  });
  vi.stubGlobal("requestAnimationFrame", () => 1);
  vi.stubGlobal("cancelAnimationFrame", () => {});
  vi.stubGlobal("Audio", AudioFals);
  vi.stubGlobal("fetch", vi.fn(() => Promise.resolve({ blob: () => Promise.resolve(new Blob()) })));
  URL.createObjectURL = vi.fn(() => "blob:sunet-tacut");
}
const getUserMedia = () => navigator.mediaDevices.getUserMedia as unknown as Mock;

const VORBIT = "Vreau raportul vineri.";
const SALUT = {
  id: "cody-1",
  sessionId: "sesiune-1",
  ordinal: 1,
  role: "actor" as const,
  text: "Salut. Ești gata să începem un joc de rol?",
  createdAt: "2026-12-08T09:59:00Z",
  expiresAt: "2027-01-07T09:59:00Z",
  voce: ["scena" as const],
};
const SCENA = { ...SALUT, text: "Scena: ești la birou. Ana: „Ai un minut?”", voce: ["scena" as const, "personaj" as const] };
const PERSONAJ = {
  ...SALUT,
  id: "cody-3",
  ordinal: 3,
  text: "Ana: „Bine, dar până vineri trebuie gata.”",
  evaluareVine: true,
  voce: ["personaj" as const],
};
const PERSONAJ_GATA = { ...PERSONAJ, evaluareVine: false };
const CU_NOTA = {
  ...PERSONAJ,
  text: "Ana: „Bine, dar până vineri trebuie gata.”\n\n***\n\nAi cerut clar un termen.",
  evaluareVine: false,
  voce: ["personaj" as const, "profesor" as const],
};
function raspuns(text: string, actorTurn: unknown = PERSONAJ_GATA, sessionState = "open") {
  return {
    participantTurn: {
      ...SALUT, id: "om-2", ordinal: 2, role: "participant" as const, text, voce: undefined,
    },
    actorTurn,
    sessionState,
  };
}
function amanat<T>() {
  let rezolva!: (v: T) => void;
  let respinge!: (e: unknown) => void;
  const p = new Promise<T>((ok, nu) => {
    rezolva = ok;
    respinge = nu;
  });
  return { p, rezolva, respinge };
}

async function deschide(firstTurn: unknown = SALUT) {
  api.startPracticeSession.mockResolvedValue({ id: "sesiune-1", kind: "roleplay", state: "open", turnCount: 1, firstTurn });
  render(<PracticeWorkspace projectId="proiect-1" />);
  fireEvent.click(screen.getByRole("button", { name: "Începe conversația" }));
  return (await screen.findByPlaceholderText(/Scrie un mesaj/)) as HTMLTextAreaElement;
}
async function pornesteCasca() {
  fireEvent.click(await screen.findByRole("button", { name: TEXTE_VOCE.porneste }));
}
async function sfarsit() {
  await act(async () => {
    el().trimite("playing");
    el().trimite("ended");
    await Promise.resolve();
  });
}
async function avanseaza(ms: number) {
  await act(() => vi.advanceTimersByTimeAsync(ms));
}
async function asculta() {
  await waitFor(() => expect(screen.getByTitle("Oprește înregistrarea")).toBeTruthy());
}

beforeEach(() => {
  vi.unstubAllGlobals();
  vi.useFakeTimers({ shouldAdvanceTime: true, toFake: ["setTimeout", "clearTimeout", "Date"] });
  Element.prototype.scrollIntoView = vi.fn();
  for (const f of Object.values(api)) f.mockReset();
  AudioFals.facute = [];
  pregatesteBrowserul();
  api.getPracticeConsent.mockResolvedValue({ acordat: true, amprenta: "a" });
  api.getConversatiaNeincheiata.mockResolvedValue(null);
  api.getVoceStare.mockResolvedValue(true);
  api.transcribeAudio.mockResolvedValue({ text: VORBIT, estimated_usd: 0 });
  api.submitPracticeTurn.mockImplementation(async (_id: string, text: string) => raspuns(text));
  api.getPracticeSessionHistory.mockResolvedValue({ turns: [SALUT, PERSONAJ] });
});
afterEach(() => {
  vi.useRealTimers();
  cleanup();
  vi.unstubAllGlobals();
});

describe("PracticeWorkspace — bucla microfonului cu 🎧 (plicul 278-B)", () => {
  it("c1 · cap-coadă: Cody citește, microfonul pornește singur, replica pleacă la tăcere, apoi iar", async () => {
    await deschide(SCENA);
    await pornesteCasca();
    expect(el().src).toBe("/api/practice/voce/replica/cody-1/0");
    await sfarsit();
    await waitFor(() => expect(el().src).toBe("/api/practice/voce/replica/cody-1/1"));
    expect(getUserMedia()).not.toHaveBeenCalled();
    await sfarsit();
    await avanseaza(PAUZA_MS);
    await asculta();
    expect(getUserMedia()).toHaveBeenCalledTimes(1);
    await avanseaza(6000);
    await waitFor(() => expect(api.submitPracticeTurn).toHaveBeenCalledTimes(1));
    expect(api.transcribeAudio).toHaveBeenCalledTimes(1);
    expect(api.submitPracticeTurn).toHaveBeenCalledWith("sesiune-1", VORBIT);
    await screen.findByText(PERSONAJ_GATA.text);
    await waitFor(() => expect(el().src).toBe("/api/practice/voce/replica/cody-3/0"));
    expect(getUserMedia()).toHaveBeenCalledTimes(1);
    await sfarsit();
    await avanseaza(PAUZA_MS);
    await waitFor(() => expect(getUserMedia()).toHaveBeenCalledTimes(2));
  });

  it("c2 · ordinea cu nota: personajul, nota, abia apoi microfonul", async () => {
    const caseta = await deschide();
    api.submitPracticeTurn.mockResolvedValue(raspuns("Înțeleg.", PERSONAJ));
    fireEvent.change(caseta, { target: { value: "Înțeleg." } });
    fireEvent.click(screen.getByRole("button", { name: "Trimite" }));
    await screen.findByText(PERSONAJ.text);
    await pornesteCasca();
    expect(el().src).toBe("/api/practice/voce/replica/cody-3/0");
    await sfarsit();
    await avanseaza(1000);
    expect(getUserMedia()).not.toHaveBeenCalled();
    api.getPracticeSessionHistory.mockResolvedValue({ turns: [SALUT, CU_NOTA] });
    await avanseaza(2100);
    await waitFor(() => expect(el().src).toBe("/api/practice/voce/replica/cody-3/1"));
    await avanseaza(1000);
    expect(getUserMedia()).not.toHaveBeenCalled();
    await sfarsit();
    await avanseaza(PAUZA_MS);
    await waitFor(() => expect(getUserMedia()).toHaveBeenCalledTimes(1));
  });

  it("c2b · nota nu mai vine: după 45 s (plicul 247) microfonul pornește o dată", async () => {
    const caseta = await deschide();
    api.submitPracticeTurn.mockResolvedValue(raspuns("Înțeleg.", PERSONAJ));
    fireEvent.change(caseta, { target: { value: "Înțeleg." } });
    fireEvent.click(screen.getByRole("button", { name: "Trimite" }));
    await screen.findByText(PERSONAJ.text);
    await pornesteCasca();
    await sfarsit();
    await avanseaza(30000);
    expect(getUserMedia()).not.toHaveBeenCalled();
    await avanseaza(18500);
    await waitFor(() => expect(getUserMedia()).toHaveBeenCalledTimes(1));
    await avanseaza(2000);
    expect(getUserMedia()).toHaveBeenCalledTimes(1);
  });

  it("c3 · fără ecou: cât vorbește Cody microfonul tace; cât ascultă microfonul, nota nu sună", async () => {
    await deschide();
    await pornesteCasca();
    await avanseaza(2000);
    expect(getUserMedia()).not.toHaveBeenCalled();
    await sfarsit();
    await avanseaza(PAUZA_MS);
    await asculta();
    api.submitPracticeTurn.mockResolvedValue(raspuns(VORBIT, PERSONAJ));
    await avanseaza(6000);
    await screen.findByText(PERSONAJ.text);
    await waitFor(() => expect(el().src).toBe("/api/practice/voce/replica/cody-3/0"));
    await sfarsit();
    // nota încă vine → omul atinge 🎤 singur
    await act(async () => {
      fireEvent.click(screen.getByTitle("Vorbește (microfon)"));
    });
    await asculta();
    const cantate = el().play.mock.calls.length;
    api.getPracticeSessionHistory.mockResolvedValue({ turns: [SALUT, CU_NOTA] });
    api.submitPracticeTurn.mockResolvedValue(raspuns("Și încă ceva.", null));
    await avanseaza(2100);
    await screen.findByText(/Ai cerut clar un termen/);
    expect(el().play.mock.calls.length).toBe(cantate);
    await avanseaza(4000);
    await waitFor(() => expect(api.submitPracticeTurn).toHaveBeenCalledTimes(2));
    await waitFor(() => expect(el().src).toBe("/api/practice/voce/replica/cody-3/1"));
    expect(el().play.mock.calls.length).toBe(cantate + 1);
  });

  it("c4 · scris de mână cât vorbește Cody: microfonul nu pornește; după răspuns, da", async () => {
    const caseta = await deschide();
    await pornesteCasca();
    fireEvent.change(caseta, { target: { value: "Bine." } });
    await sfarsit();
    await avanseaza(1000);
    expect(getUserMedia()).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Trimite" }));
    await waitFor(() => expect(api.submitPracticeTurn).toHaveBeenCalledWith("sesiune-1", "Bine."));
    await waitFor(() => expect(el().src).toBe("/api/practice/voce/replica/cody-3/0"));
    await sfarsit();
    await avanseaza(PAUZA_MS);
    await waitFor(() => expect(getUserMedia()).toHaveBeenCalledTimes(1));
  });

  it("c5 · vocea cade: T-V4, 🎧 oprit, microfonul neatins; scrisul merge ca azi", async () => {
    const caseta = await deschide();
    await pornesteCasca();
    await act(async () => {
      el().trimite("error");
      await Promise.resolve();
    });
    expect(await screen.findByText(TEXTE_VOCE.nuMerge)).toBeTruthy();
    expect(screen.getByRole("button", { name: TEXTE_VOCE.porneste })).toBeTruthy();
    await avanseaza(1000);
    expect(getUserMedia()).not.toHaveBeenCalled();
    fireEvent.change(caseta, { target: { value: "Bine." } });
    fireEvent.click(screen.getByRole("button", { name: "Trimite" }));
    await waitFor(() => expect(api.submitPracticeTurn).toHaveBeenCalledWith("sesiune-1", "Bine."));
    await avanseaza(1000);
    expect(getUserMedia()).not.toHaveBeenCalled();
  });

  it("c6 · microfonul refuzat: mesajul de azi, 🎧 oprit, nu se mai încearcă", async () => {
    const e = new Error("Permission denied");
    e.name = "NotAllowedError";
    getUserMedia().mockRejectedValue(e);
    const caseta = await deschide();
    await pornesteCasca();
    await sfarsit();
    await avanseaza(PAUZA_MS);
    expect(await screen.findByText(TEXTE_MICROFON.faraPermisiune)).toBeTruthy();
    expect(getUserMedia()).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("button", { name: TEXTE_VOCE.porneste })).toBeTruthy();
    fireEvent.change(caseta, { target: { value: "Bine." } });
    fireEvent.click(screen.getByRole("button", { name: "Trimite" }));
    await screen.findByText(PERSONAJ_GATA.text);
    await avanseaza(1000);
    expect(getUserMedia()).toHaveBeenCalledTimes(1);
  });

  it("c7 · „Nu s-a auzit nimic”: 🎧 rămâne, microfonul nu mai pornește în runda asta; 🎤 de mână trimite singur", async () => {
    api.transcribeAudio.mockResolvedValueOnce({ text: "", estimated_usd: 0 });
    await deschide();
    await pornesteCasca();
    await sfarsit();
    await avanseaza(PAUZA_MS);
    await asculta();
    await avanseaza(6000);
    expect(await screen.findByText(TEXTE_MICROFON.nimicAuzit)).toBeTruthy();
    expect(screen.getByRole("button", { name: TEXTE_VOCE.opreste })).toBeTruthy();
    await avanseaza(2000);
    expect(getUserMedia()).toHaveBeenCalledTimes(1);
    expect(api.submitPracticeTurn).not.toHaveBeenCalled();
    await act(async () => {
      fireEvent.click(screen.getByTitle("Vorbește (microfon)"));
    });
    await asculta();
    expect(getUserMedia()).toHaveBeenCalledTimes(2);
    await avanseaza(6000);
    await waitFor(() => expect(api.submitPracticeTurn).toHaveBeenCalledWith("sesiune-1", VORBIT));
    await waitFor(() => expect(el().src).toBe("/api/practice/voce/replica/cody-3/0"));
    await sfarsit();
    await avanseaza(PAUZA_MS);
    await waitFor(() => expect(getUserMedia()).toHaveBeenCalledTimes(3));
  });

  it("c8 · 🎧 atins cât ascultă: nicio transcriere, nimic trimis, sunetul oprit", async () => {
    await deschide();
    await pornesteCasca();
    await sfarsit();
    await avanseaza(PAUZA_MS);
    await asculta();
    fireEvent.click(screen.getByRole("button", { name: TEXTE_VOCE.opreste }));
    await avanseaza(7000);
    expect(api.transcribeAudio).not.toHaveBeenCalled();
    expect(api.submitPracticeTurn).not.toHaveBeenCalled();
    expect(el().pause).toHaveBeenCalled();
    expect(screen.getByTitle("Vorbește (microfon)")).toBeTruthy();
  });

  it("c9 · pază: cu 🎧 oprit, 🎤 + transcriere → textul în căsuță, nimic trimis (plicul 176)", async () => {
    const caseta = await deschide();
    await act(async () => {
      fireEvent.click(screen.getByTitle("Vorbește (microfon)"));
    });
    await waitFor(() => expect(screen.getByTitle("Oprește înregistrarea")).toBeTruthy());
    await act(() => vi.advanceTimersByTimeAsync(6000));
    await waitFor(() => expect(caseta.value).toBe(VORBIT));
    expect(api.submitPracticeTurn).not.toHaveBeenCalled();
  });

  it("c10 · ieșirile: „Încheie sesiunea” și pagina ascunsă aruncă înregistrarea", async () => {
    api.endPracticeSession.mockResolvedValue({
      session: { id: "sesiune-1", kind: "roleplay", state: "closed", turnCount: 1 },
      summary: null,
      pointsEarned: [],
    });
    await deschide();
    await pornesteCasca();
    await sfarsit();
    await avanseaza(PAUZA_MS);
    await asculta();
    fireEvent.click(screen.getByRole("button", { name: /Încheie sesiunea/ }));
    await avanseaza(7000);
    expect(api.transcribeAudio).not.toHaveBeenCalled();
    expect(el().pause).toHaveBeenCalled();
    cleanup();
    AudioFals.facute = [];
    getUserMedia().mockClear();
    await deschide();
    await pornesteCasca();
    await sfarsit();
    await avanseaza(PAUZA_MS);
    await asculta();
    const vizibil = Object.getOwnPropertyDescriptor(Document.prototype, "visibilityState");
    Object.defineProperty(document, "visibilityState", { configurable: true, get: () => "hidden" });
    try {
      await act(async () => {
        document.dispatchEvent(new Event("visibilitychange"));
      });
      await avanseaza(7000);
      expect(api.transcribeAudio).not.toHaveBeenCalled();
      expect(api.submitPracticeTurn).not.toHaveBeenCalled();
      expect(el().pause).toHaveBeenCalled();
      expect(screen.getByRole("button", { name: TEXTE_VOCE.porneste })).toBeTruthy();
      expect(screen.getByTitle("Vorbește (microfon)")).toBeTruthy();
    } finally {
      delete (document as unknown as Record<string, unknown>).visibilityState;
      if (vizibil) Object.defineProperty(Document.prototype, "visibilityState", vizibil);
    }
  });

  it("c11 · trimiterea picată: textul înapoi în căsuță, mesajul de azi, microfonul nu mai pornește", async () => {
    api.submitPracticeTurn.mockRejectedValue(new Error("Rețeaua a căzut"));
    const caseta = await deschide();
    await pornesteCasca();
    await sfarsit();
    await avanseaza(PAUZA_MS);
    await asculta();
    await avanseaza(6000);
    await waitFor(() => expect(api.submitPracticeTurn).toHaveBeenCalledTimes(1));
    expect(await screen.findByText("Rețeaua a căzut")).toBeTruthy();
    await waitFor(() => expect(caseta.value).toBe(VORBIT));
    await avanseaza(1000);
    expect(getUserMedia()).toHaveBeenCalledTimes(1);
  });

  // Plicul 332 (CI-322-2): la închiderea venită din răspuns vocea tace odată cu eticheta, deci replica
  // de final rămâne numai scrisă pe ecran (înainte: se citea fără eticheta „Voce generată de AI”).
  it("c12 · sesiunea închisă de server: replica rămâne scrisă, vocea tace, microfonul nu pornește", async () => {
    api.submitPracticeTurn.mockResolvedValue(raspuns(VORBIT, PERSONAJ_GATA, "closed"));
    await deschide();
    await pornesteCasca();
    await sfarsit();
    await avanseaza(PAUZA_MS);
    await asculta();
    await avanseaza(6000);
    await screen.findByText(PERSONAJ_GATA.text);
    await avanseaza(1000);
    expect(el().src).not.toBe("/api/practice/voce/replica/cody-3/0");
    expect(el().pause).toHaveBeenCalled();
    expect(getUserMedia()).toHaveBeenCalledTimes(1);
  });

  it("c13 · „Da, hai” cât ascultă: nicio transcriere, o singură trimitere", async () => {
    await deschide();
    await pornesteCasca();
    await sfarsit();
    await avanseaza(PAUZA_MS);
    await asculta();
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Da, hai" }));
    });
    await avanseaza(7000);
    expect(api.transcribeAudio).not.toHaveBeenCalled();
    expect(api.submitPracticeTurn).toHaveBeenCalledTimes(1);
    expect(api.submitPracticeTurn).toHaveBeenCalledWith("sesiune-1", "Da, hai.");
  });

  it("c14 · 🎧 oprit cât getUserMedia așteaptă: nimic nu se înregistrează", async () => {
    const opreste = vi.fn();
    const gum = amanat<unknown>();
    getUserMedia().mockReturnValue(gum.p);
    await deschide();
    await pornesteCasca();
    await sfarsit();
    await avanseaza(PAUZA_MS);
    await waitFor(() => expect(getUserMedia()).toHaveBeenCalledTimes(1));
    fireEvent.click(screen.getByRole("button", { name: TEXTE_VOCE.opreste }));
    await act(async () => {
      gum.rezolva({ getTracks: () => [{ stop: opreste }] });
      await Promise.resolve();
    });
    await avanseaza(7000);
    expect(opreste).toHaveBeenCalledTimes(1);
    expect(screen.queryByTitle("Oprește înregistrarea")).toBeNull();
    expect(api.transcribeAudio).not.toHaveBeenCalled();
    expect(api.submitPracticeTurn).not.toHaveBeenCalled();
  });

  it("c15 · „Da, hai” cât se transcrie: o singură trimitere, cu „Da, hai.”", async () => {
    const tr = amanat<{ text: string; estimated_usd: number }>();
    api.transcribeAudio.mockReturnValue(tr.p);
    await deschide();
    await pornesteCasca();
    await sfarsit();
    await avanseaza(PAUZA_MS);
    await asculta();
    await avanseaza(6000);
    await waitFor(() => expect(api.transcribeAudio).toHaveBeenCalledTimes(1));
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Da, hai" }));
    });
    await act(async () => {
      tr.rezolva({ text: VORBIT, estimated_usd: 0 });
      await Promise.resolve();
    });
    await avanseaza(1000);
    expect(api.submitPracticeTurn).toHaveBeenCalledTimes(1);
    expect(api.submitPracticeTurn).toHaveBeenCalledWith("sesiune-1", "Da, hai.");
  });

  it("c16 · transcrierea sosește cât se trimite altceva: textul în căsuță, fără a doua trimitere", async () => {
    const trimis = amanat<unknown>();
    api.submitPracticeTurn.mockReturnValue(trimis.p);
    const caseta = await deschide({ ...SALUT, voce: [] });
    await act(async () => {
      fireEvent.click(screen.getByTitle("Vorbește (microfon)"));
    });
    await asculta();
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Da, hai" }));
    });
    expect(api.submitPracticeTurn).toHaveBeenCalledTimes(1);
    await pornesteCasca();
    await avanseaza(6000);
    await waitFor(() => expect(api.transcribeAudio).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(caseta.value).toBe(VORBIT));
    expect(api.submitPracticeTurn).toHaveBeenCalledTimes(1);
  });
});
