/**
 * Plicul 285 — primul semn sub o secundă, la „O replică pe zi”.
 *
 * Cârligul microfonului e cel ADEVĂRAT (CI-285-4); din `ReplicaZilei.test.tsx` se copiază numai
 * imitațiile serverului. Browserul e fals, cu un `MediaRecorder` „lent”. Ceasul e fals. 0 apeluri.
 */
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { TEXTE } from "./texte";

const PRAG_PRIMUL_SEMN_MS = 1000;
const INTARZIERE_ONSTOP_MS = 1500;

const api = vi.hoisted(() => ({ getReplicaZilei: vi.fn(), trimiteReplicaZilei: vi.fn() }));
vi.mock("@/api/replicaZilei", () => api);
const practica = vi.hoisted(() => ({ getVoceStare: vi.fn(), transcribeAudio: vi.fn() }));
vi.mock("@/api/practice", () => ({ ...practica, PracticeError: class extends Error {} }));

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
}

const SITUATIE = { id: "s-1", text: "cineva îți cere să rămâi peste program.", obiectivNr: 2, obiectivTitlu: "Spune nu fără vină" };
function stare(extra: Record<string, unknown> = {}) {
  return { situatie: SITUATIE, motiv: null, dinObiectivulMeu: true, azi: null, serie: 0, ...extra };
}
async function randeaza() {
  const { ReplicaZilei } = await import("./ReplicaZilei");
  return render(<ReplicaZilei projectId="proiect-1" exerseazaHref="/participant/practice?project=proiect-1" />);
}
const caseta = () => screen.getByLabelText(TEXTE.T12) as HTMLTextAreaElement;
function ceasFals() {
  vi.useFakeTimers({ shouldAdvanceTime: false, toFake: ["setTimeout", "clearTimeout", "Date"] });
}
function msPanaLaSemn(atinge: () => void, gaseste: () => HTMLElement | Element | null, test: string): number {
  const t0 = Date.now();
  atinge();
  const semn = gaseste();
  const ms = Date.now() - t0;
  expect(semn, `${test}: semnul lipsește imediat după atingere`).toBeTruthy();
  console.info("primul-semn", test, ms);
  expect(ms).toBeLessThan(PRAG_PRIMUL_SEMN_MS);
  return ms;
}

beforeEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
  api.getReplicaZilei.mockReset();
  api.trimiteReplicaZilei.mockReset();
  practica.getVoceStare.mockReset();
  practica.transcribeAudio.mockReset();
  practica.getVoceStare.mockResolvedValue(false);
  practica.transcribeAudio.mockResolvedValue({ text: "Azi nu pot rămâne.", estimated_usd: 0 });
  api.getReplicaZilei.mockResolvedValue(stare());
  pregatesteBrowserul();
});
afterEach(() => {
  vi.useRealTimers();
  cleanup();
  vi.unstubAllGlobals();
});

describe("ReplicaZilei — primul semn sub o secundă (plicul 285)", () => {
  it("r1 · Trimite replica: „Cody citește replica ta…” la 0 ms; încă acolo la +5 s", async () => {
    api.trimiteReplicaZilei.mockReturnValue(new Promise(() => {}));
    await randeaza();
    await screen.findByText(TEXTE.T9);
    fireEvent.change(caseta(), { target: { value: "Azi nu pot rămâne." } });
    ceasFals();
    msPanaLaSemn(
      () => fireEvent.click(screen.getByRole("button", { name: TEXTE.T18 })),
      () => screen.queryByText(TEXTE.T19),
      "r1",
    );
    await act(() => vi.advanceTimersByTimeAsync(5000));
    expect(screen.getByText(TEXTE.T19)).toBeTruthy();
  });

  it("r2 · dictat, `onstop` lent: la 0 ms „Se transcrie...” și rotița; după transcriere, textul în căsuță", async () => {
    await randeaza();
    await screen.findByText(TEXTE.T9);
    await act(async () => {
      fireEvent.click(screen.getByTitle(TEXTE.T16));
    });
    await waitFor(() => expect(screen.getByTitle(TEXTE.T17)).toBeTruthy());
    ceasFals();
    msPanaLaSemn(
      () => fireEvent.click(screen.getByTitle(TEXTE.T17)),
      () => (caseta().placeholder === TEXTE.T15 ? screen.getByTitle(TEXTE.T16).querySelector(".animate-spin") : null),
      "r2",
    );
    await act(() => vi.advanceTimersByTimeAsync(INTARZIERE_ONSTOP_MS));
    vi.useRealTimers();
    await waitFor(() => expect(caseta().value).toBe("Azi nu pot rămâne."));
    expect(practica.transcribeAudio).toHaveBeenCalledTimes(1);
    expect(api.trimiteReplicaZilei).not.toHaveBeenCalled();
  });
});
