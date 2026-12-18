/**
 * Plicul 285 — primul semn sub o secundă (varianta simplă).
 *
 * Pentru fiecare fel de trimitere, semnul că lucrează Cody trebuie să fie pe ecran înainte de
 * PRAG_PRIMUL_SEMN_MS, cât serverul încă nu a răspuns. Ceasul e fals (`Date` inclus), deci „0 ms”
 * înseamnă „în aceeași randare cu atingerea”; cifra reală vine numai din măsurarea în Chrome.
 *
 * Ecranul întreg, cu cârligul ADEVĂRAT al microfonului (CI-285-4: `useVoiceToText` NU se imită).
 * False sunt numai browserul (copiat din `PracticeWorkspace.microfon.test.tsx` r. 42–94, cu un
 * `MediaRecorder` „lent”: `onstop` vine după INTARZIERE_ONSTOP_MS) și API-ul. 0 apeluri plătite.
 */
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { PracticeWorkspace } from "./PracticeWorkspace";

const PRAG_PRIMUL_SEMN_MS = 1000;
const INTARZIERE_ONSTOP_MS = 1500;
const S1 = "Cody scrie...";
const S2 = "Se transcrie mesajul audio...";
const S3 = "Se inițializează...";
const T9 = "Exersează pe obiectiv";
const T11 = "Bifează întâi acordul de mai jos.";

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
    details: Record<string, unknown> = {};
  },
}));
vi.mock("@/api/practice", () => ({ ...api, PracticeError }));

const obiective = vi.hoisted(() => ({
  getObiectiveleProiectului: vi.fn(),
  getObiectivulMeu: vi.fn(),
  alegeObiectivul: vi.fn(),
}));
vi.mock("@/api/obiective", () => obiective);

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

/** Momentul (pe ceasul fals) în care ecranul a oprit înregistrarea. */
const oprire = { la: -1 };

function pregatesteBrowserul() {
  let onstop: (() => void) | null = null;
  class RecorderLent {
    state = "recording";
    ondataavailable: ((e: { data: Blob }) => void) | null = null;
    set onstop(f: () => void) {
      onstop = f;
    }
    start() {}
    stop() {
      this.state = "inactive";
      oprire.la = Date.now();
      const f = onstop;
      setTimeout(() => f?.(), INTARZIERE_ONSTOP_MS);
    }
    static isTypeSupported() {
      return true;
    }
  }
  vi.stubGlobal("MediaRecorder", RecorderLent);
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

const SALUT = {
  id: "cody-1", sessionId: "sesiune-1", ordinal: 1, role: "actor" as const,
  text: "Salut! Ești gata să începem un joc de rol?",
  createdAt: "2026-12-08T09:59:00Z", expiresAt: "2027-01-07T09:59:00Z",
};
const SCENA = { ...SALUT, text: "Scena: ești la birou. Ana: „Ai un minut?”", voce: ["scena" as const, "personaj" as const] };
const RASPUNS_CODY = "Ana: „Bine, dar până vineri trebuie gata.”";

function raspunsCu(text: string) {
  return {
    participantTurn: {
      id: "om-salvat", sessionId: "sesiune-1", ordinal: 2, role: "participant" as const,
      text, createdAt: "2026-12-08T10:00:00Z", expiresAt: "2027-01-07T10:00:00Z",
    },
    actorTurn: {
      id: "cody-2", sessionId: "sesiune-1", ordinal: 3, role: "actor" as const,
      text: RASPUNS_CODY, createdAt: "2026-12-08T10:00:05Z", expiresAt: "2027-01-07T10:00:05Z",
    },
    sessionState: "open" as const,
  };
}
function amanat<T>() {
  let rezolva!: (v: T) => void;
  const p = new Promise<T>((ok) => {
    rezolva = ok;
  });
  return { p, rezolva };
}

/** Ceasul fals, fără să curgă singur: semnul trebuie să apară fără să avanseze ceasul. */
function ceasFals() {
  vi.useFakeTimers({ shouldAdvanceTime: false, toFake: ["setTimeout", "clearTimeout", "Date"] });
}
async function avanseaza(ms: number) {
  await act(() => vi.advanceTimersByTimeAsync(ms));
}

/** Atinge, apoi caută semnul FĂRĂ să avanseze ceasul. Întoarce milisecundele pe ceasul fals. */
function msPanaLaSemn(atinge: () => void, gaseste: () => HTMLElement | null, test: string): number {
  const t0 = Date.now();
  atinge();
  const semn = gaseste();
  const ms = Date.now() - t0;
  expect(semn, `${test}: semnul lipsește imediat după atingere`).toBeTruthy();
  console.info("primul-semn", test, ms);
  expect(ms).toBeLessThan(PRAG_PRIMUL_SEMN_MS);
  return ms;
}
const semnulS1 = () => screen.queryByText(S1);
const spinPeMicrofon = () => {
  const buton = screen.queryByTitle("Vorbește (microfon)") ?? screen.queryByTitle("Oprește înregistrarea");
  return buton?.querySelector(".animate-spin") ?? null;
};

async function deschide(kind: "roleplay" | "coaching" | "knowledge" = "roleplay", firstTurn: unknown = SALUT) {
  api.startPracticeSession.mockResolvedValue({ id: "sesiune-1", kind, state: "open", turnCount: 1, firstTurn });
  render(<PracticeWorkspace projectId="proiect-1" quizEnabled={true} />);
  fireEvent.click(screen.getByRole("button", { name: "Începe conversația" }));
  await waitFor(() => expect(api.startPracticeSession).toHaveBeenCalled());
  return (await screen.findByPlaceholderText(/Scrie un mesaj/)) as HTMLTextAreaElement;
}

/** Scrie și trimite cu butonul, cu `submitPracticeTurn` amânat; verifică semnul și că rămâne. */
async function scrisSiTrimis(test: string) {
  const caseta = await deschide();
  const raspuns = amanat<ReturnType<typeof raspunsCu>>();
  api.submitPracticeTurn.mockReturnValue(raspuns.p);
  fireEvent.change(caseta, { target: { value: "Vreau raportul vineri." } });
  ceasFals();
  msPanaLaSemn(() => fireEvent.click(screen.getByRole("button", { name: "Trimite" })), semnulS1, test);
  expect(screen.getByText("Vreau raportul vineri.")).toBeTruthy();
  return raspuns;
}

beforeEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
  Element.prototype.scrollIntoView = vi.fn();
  for (const f of [...Object.values(api), ...Object.values(obiective)]) f.mockReset();
  AudioFals.facute = [];
  oprire.la = -1;
  pregatesteBrowserul();
  api.getPracticeConsent.mockResolvedValue({ acordat: true, amprenta: "a" });
  api.getConversatiaNeincheiata.mockResolvedValue(null);
  api.getVoceStare.mockResolvedValue(false);
  api.transcribeAudio.mockResolvedValue({ text: "Vreau raportul vineri.", estimated_usd: 0 });
  api.getPracticeSessionHistory.mockResolvedValue({ turns: [SALUT] });
});
afterEach(() => {
  vi.useRealTimers();
  cleanup();
  vi.unstubAllGlobals();
});

describe("primul semn sub o secundă — scris (plicul 285)", () => {
  it("p1a · Trimite: bula „Tu” și „Cody scrie...” la 0 ms; rămân la 999 ms, 5 s, 45 s; apoi replica lui Cody", async () => {
    const raspuns = await scrisSiTrimis("p1a");
    for (const pas of [999, 5000 - 999, 45000 - 5000]) {
      await avanseaza(pas);
      expect(semnulS1()).toBeTruthy();
    }
    // findBy/waitFor nu merg pe un ceas fals care nu curge (RTL așteaptă un setTimeout(0)).
    vi.useRealTimers();
    await act(async () => {
      raspuns.rezolva(raspunsCu("Vreau raportul vineri."));
    });
    expect(await screen.findByText(RASPUNS_CODY)).toBeTruthy();
    expect(semnulS1()).toBeNull();
  });

  it("p1b · semnul are rol de stare (cititorul de ecran îl poate anunța)", async () => {
    await scrisSiTrimis("p1b");
    const semn = screen.getByText(S1);
    expect(semn.closest('[role="status"]')).not.toBeNull();
  });

  it("p2 · Enter și „Da, hai”: „Cody scrie...” la 0 ms, de fiecare dată", async () => {
    const caseta = await deschide();
    api.submitPracticeTurn.mockReturnValue(new Promise(() => {}));
    fireEvent.change(caseta, { target: { value: "Vreau raportul vineri." } });
    ceasFals();
    msPanaLaSemn(() => fireEvent.keyDown(caseta, { key: "Enter" }), semnulS1, "p2-enter");
    vi.useRealTimers();
    cleanup();

    await deschide();
    const daHai = await screen.findByRole("button", { name: "Da, hai" });
    ceasFals();
    msPanaLaSemn(() => fireEvent.click(daHai), semnulS1, "p2-da-hai");
    expect(api.submitPracticeTurn).toHaveBeenLastCalledWith("sesiune-1", "Da, hai.");
  });

  it("p3 · quiz și coaching: semnul la 0 ms", async () => {
    for (const kind of ["knowledge", "coaching"] as const) {
      const caseta = await deschide(kind);
      api.submitPracticeTurn.mockReturnValue(new Promise(() => {}));
      fireEvent.change(caseta, { target: { value: "Răspunsul meu." } });
      ceasFals();
      msPanaLaSemn(() => fireEvent.click(screen.getByRole("button", { name: "Trimite" })), semnulS1, `p3-${kind}`);
      vi.useRealTimers();
      cleanup();
    }
  });
});

describe("primul semn sub o secundă — dictat (plicul 285)", () => {
  it("p4 · 🎧 oprit, `onstop` lent: rotița și „Se transcrie...” din clipa opririi; textul în căsuță, nimic trimis", async () => {
    const caseta = await deschide();
    await act(async () => {
      fireEvent.click(screen.getByTitle("Vorbește (microfon)"));
    });
    await waitFor(() => expect(screen.getByTitle("Oprește înregistrarea")).toBeTruthy());
    ceasFals();
    msPanaLaSemn(
      () => fireEvent.click(screen.getByTitle("Oprește înregistrarea")),
      () => (caseta.placeholder === S2 && spinPeMicrofon() ? caseta : null),
      "p4",
    );
    expect(api.transcribeAudio).not.toHaveBeenCalled();
    await avanseaza(INTARZIERE_ONSTOP_MS);
    expect(api.transcribeAudio).toHaveBeenCalledTimes(1);
    vi.useRealTimers();
    await waitFor(() => expect(caseta.value).toBe("Vreau raportul vineri."));
    expect(spinPeMicrofon()).toBeNull();
    expect(api.submitPracticeTurn).not.toHaveBeenCalled();
  });

  it("p5 · 🎧 pornit, `onstop` lent: la oprirea pe tăcere apar rotița și „Se transcrie...”; la transcriere pleacă și „Cody scrie...” în aceeași randare", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true, toFake: ["setTimeout", "clearTimeout", "Date"] });
    api.getVoceStare.mockResolvedValue(true);
    api.getPracticeSessionHistory.mockResolvedValue({ turns: [SCENA] });
    const transcriere = amanat<{ text: string; estimated_usd: number }>();
    api.transcribeAudio.mockReturnValue(transcriere.p);
    api.submitPracticeTurn.mockReturnValue(new Promise(() => {}));
    const caseta = await deschide("roleplay", SCENA);
    fireEvent.click(await screen.findByRole("button", { name: "Pornește conversația cu voce" }));
    const el = () => AudioFals.facute[0];
    const sfarsit = async () => {
      await act(async () => {
        el().trimite("playing");
        el().trimite("ended");
        await Promise.resolve();
      });
    };
    await sfarsit();
    await waitFor(() => expect(el().src).toBe("/api/practice/voce/replica/cody-1/1"));
    await sfarsit();
    await avanseaza(300);
    await waitFor(() => expect(screen.getByTitle("Oprește înregistrarea")).toBeTruthy());

    // tăcerea de 6 s oprește microfonul; `onstop` vine abia după INTARZIERE_ONSTOP_MS
    await avanseaza(6000);
    expect(oprire.la).toBeGreaterThan(0);
    const ms = Date.now() - oprire.la;
    expect(caseta.placeholder, "p5: „Se transcrie...” lipsește după oprire").toBe(S2);
    expect(spinPeMicrofon(), "p5: rotița lipsește după oprire").toBeTruthy();
    console.info("primul-semn", "p5-oprire", ms);
    expect(ms).toBeLessThan(PRAG_PRIMUL_SEMN_MS);

    await avanseaza(INTARZIERE_ONSTOP_MS);
    await waitFor(() => expect(api.transcribeAudio).toHaveBeenCalledTimes(1));
    // de la rezolvarea transcrierii: replica pleacă singură și „Cody scrie...” e în aceeași randare
    const t0 = Date.now();
    await act(async () => {
      transcriere.rezolva({ text: "Vreau raportul vineri.", estimated_usd: 0 });
    });
    expect(api.submitPracticeTurn).toHaveBeenCalledWith("sesiune-1", "Vreau raportul vineri.");
    expect(semnulS1()).toBeTruthy();
    const msTrimis = Date.now() - t0;
    console.info("primul-semn", "p5-trimis", msTrimis);
    expect(msTrimis).toBeLessThan(PRAG_PRIMUL_SEMN_MS);
  });
});

describe("primul semn sub o secundă — pornirea (plicul 285)", () => {
  const OBIECTIV = { id: "ob-1", nr: 1, titlu: "Un obiectiv inventat", situatie: "o situație inventată.", semnDeReusita: "un semn inventat." };
  const HREF = "/participant/obiectiv?project=proiect-1";

  function cuObiectiv() {
    obiective.getObiectiveleProiectului.mockResolvedValue({ catalog: "c", catalogName: "C", obiective: [OBIECTIV] });
    obiective.getObiectivulMeu.mockResolvedValue({
      curent: { obiectiv: OBIECTIV, aleasaLa: "2026-11-19T10:00:00Z" },
      primaAlegereLa: "2026-11-19T10:00:00Z",
      istoric: [],
    });
  }
  const cartonas = async () => (await screen.findByText("Obiectivul tău")).closest(".border-2") as HTMLElement;

  it("p6 · „Exersează pe obiectiv”: la 0 ms butonul arată „Se inițializează...”, dezactivat, fără îndemnul la acord; apoi prima replică", async () => {
    cuObiectiv();
    const pornire = amanat<unknown>();
    api.startPracticeSession.mockReturnValue(pornire.p);
    render(<PracticeWorkspace projectId="proiect-1" obiectivHref={HREF} />);
    const c = await cartonas();
    const buton = within(c).getByRole("button", { name: T9 });
    await waitFor(() => expect((buton as HTMLButtonElement).disabled).toBe(false));
    ceasFals();
    msPanaLaSemn(() => fireEvent.click(buton), () => within(c).queryByRole("button", { name: S3 }), "p6");
    expect((within(c).getByRole("button", { name: S3 }) as HTMLButtonElement).disabled).toBe(true);
    expect(screen.queryByText(T11)).toBeNull();
    vi.useRealTimers();
    await act(async () => {
      pornire.rezolva({ id: "sesiune-1", kind: "roleplay", state: "open", turnCount: 1, firstTurn: SALUT });
    });
    expect(await screen.findByText(SALUT.text)).toBeTruthy();
  });

  it("p7 · obiectivul fără acord: îndemnul se vede, butonul arată textul lui, dezactivat (ca azi)", async () => {
    cuObiectiv();
    api.getPracticeConsent.mockResolvedValue({
      acordat: false, cod: "Fox 34", titlu: "Exersează cu Cody", paragrafe: ["Un paragraf inventat."],
      bifa: "Am înțeles și vreau să încep.", amprenta: "a",
    });
    render(<PracticeWorkspace projectId="proiect-1" obiectivHref={HREF} />);
    const c = await cartonas();
    const buton = within(c).getByRole("button", { name: T9 });
    await waitFor(() => expect((buton as HTMLButtonElement).disabled).toBe(true));
    expect(screen.getByText(T11)).toBeTruthy();
  });

  it("p8 · „Începe conversația”: „Se inițializează...” pe buton la 0 ms", async () => {
    api.startPracticeSession.mockReturnValue(new Promise(() => {}));
    render(<PracticeWorkspace projectId="proiect-1" />);
    const buton = await screen.findByRole("button", { name: "Începe conversația" });
    await waitFor(() => expect(api.getConversatiaNeincheiata).toHaveBeenCalled());
    ceasFals();
    msPanaLaSemn(() => fireEvent.click(buton), () => screen.queryByRole("button", { name: S3 }), "p8");
  });

  it("p9 · după „Începe conversația”, butonul obiectivului arată textul lui, dezactivat, fără îndemnul la acord", async () => {
    cuObiectiv();
    api.startPracticeSession.mockReturnValue(new Promise(() => {}));
    render(<PracticeWorkspace projectId="proiect-1" obiectivHref={HREF} />);
    const c = await cartonas();
    await waitFor(() => expect((within(c).getByRole("button", { name: T9 }) as HTMLButtonElement).disabled).toBe(false));
    fireEvent.click(screen.getByRole("button", { name: "Începe conversația" }));
    const buton = within(c).getByRole("button", { name: T9 }) as HTMLButtonElement;
    expect(buton.disabled).toBe(true);
    expect(within(c).queryByRole("button", { name: S3 })).toBeNull();
    expect(screen.queryByText(T11)).toBeNull();
  });
});
