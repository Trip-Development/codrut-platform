import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { TEXTE_VOCE } from "@/components/voce/texte-voce";
import { TEXTE } from "./texte";

// Plicul 278-A: la „O replică pe zi”, 🎧 citește numai răspunsul profesorului. API, Audio false.

const api = vi.hoisted(() => ({ getReplicaZilei: vi.fn(), trimiteReplicaZilei: vi.fn() }));
vi.mock("@/api/replicaZilei", () => api);
const practica = vi.hoisted(() => ({ getVoceStare: vi.fn() }));
vi.mock("@/api/practice", () => ({ ...practica, PracticeError: class extends Error {} }));
const mic = vi.hoisted(() => ({ start: vi.fn() }));
vi.mock("@/hooks/useVoiceToText", () => ({
  useVoiceToText: () => ({ isListening: false, isTranscribing: false, startListening: mic.start, stopListening: vi.fn() }),
}));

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
}
const el = () => AudioFals.facute[0];

const SITUATIE = { id: "s-1", text: "cineva îți cere să rămâi peste program.", obiectivNr: 2, obiectivTitlu: "Spune nu" };
const IN_LUCRU = { id: "rz-1", situatieId: "s-1", replica: "Azi nu pot.", raspuns: "", nota: null, trimisaLa: "2026-12-07T08:00:00Z", inLucru: true };
const GATA = { ...IN_LUCRU, raspuns: "Ai spus clar ce poți. [🏆 Scor: 7.5/10]", nota: 7.5, inLucru: false, voce: ["profesor"] };
const stare = (azi: unknown = null) => ({ situatie: SITUATIE, motiv: null, dinObiectivulMeu: true, azi, serie: 0 });
const URL_RZ = "/api/practice/voce/replica-zilei/rz-1/0";

async function curge(ms = 0) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
}
async function randeaza() {
  const { ReplicaZilei } = await import("./ReplicaZilei");
  render(<ReplicaZilei projectId="proiect-1" exerseazaHref="/participant/practice?project=proiect-1" />);
  await curge();
}
const casca = () => screen.queryByRole("button", { name: TEXTE_VOCE.porneste });

beforeEach(() => {
  vi.useFakeTimers();
  api.getReplicaZilei.mockReset();
  api.trimiteReplicaZilei.mockReset();
  practica.getVoceStare.mockReset().mockResolvedValue(true);
  mic.start.mockReset();
  AudioFals.facute = [];
  vi.stubGlobal("Audio", AudioFals);
  vi.stubGlobal("fetch", vi.fn(() => Promise.resolve({ blob: () => Promise.resolve(new Blob()) })));
  URL.createObjectURL = vi.fn(() => "blob:sunet-tacut");
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("ReplicaZilei — 🎧 (plicul 278-A)", () => {
  it("z1a · înainte de trimitere 🎧 lângă 🎤; pornit, răspunsul care vine se citește", async () => {
    api.getReplicaZilei.mockResolvedValueOnce(stare()).mockResolvedValue(stare(GATA));
    api.trimiteReplicaZilei.mockResolvedValue(stare(IN_LUCRU));
    await randeaza();
    expect(casca()).toBeTruthy();
    expect(screen.getAllByRole("button", { name: TEXTE_VOCE.porneste })).toHaveLength(1);
    fireEvent.click(casca()!);
    expect(el().play).toHaveBeenCalledTimes(1);
    expect(el().src.startsWith("blob:")).toBe(true); // nimic de citit încă: doar deblocarea
    fireEvent.change(screen.getByLabelText(TEXTE.T12), { target: { value: "Azi nu pot." } });
    fireEvent.click(screen.getByRole("button", { name: TEXTE.T18 }));
    await curge();
    expect(el().play).toHaveBeenCalledTimes(1); // în lucru: nimic
    expect(screen.getAllByRole("button", { name: TEXTE_VOCE.opreste })).toHaveLength(1);
    await curge(2100);
    expect(screen.getByTestId("raspunsul-lui-cody")).toBeTruthy();
    expect(el().src).toBe(URL_RZ);
    expect(el().play).toHaveBeenCalledTimes(2);
    expect(mic.start).not.toHaveBeenCalled();
  });

  it("z1b · cu răspunsul pe ecran: 🎧 sub răspuns, atingerea citește imediat", async () => {
    api.getReplicaZilei.mockResolvedValue(stare(GATA));
    await randeaza();
    expect(screen.getAllByRole("button", { name: TEXTE_VOCE.porneste })).toHaveLength(1);
    fireEvent.click(casca()!);
    expect(el().play).toHaveBeenCalledTimes(1);
    expect(el().src).toBe(URL_RZ);
  });

  it("z1c · în lucru: atingerea nu citește nimic; vocea oprită pe server: niciun 🎧", async () => {
    api.getReplicaZilei.mockResolvedValue(stare(IN_LUCRU));
    await randeaza();
    fireEvent.click(casca()!);
    expect(el().src.startsWith("blob:")).toBe(true);
    cleanup();
    practica.getVoceStare.mockResolvedValue(false);
    api.getReplicaZilei.mockResolvedValue(stare(GATA));
    await randeaza();
    expect(casca()).toBeNull();
    expect(screen.queryByText(TEXTE_VOCE.eticheta)).toBeNull();
    expect(mic.start).not.toHaveBeenCalled();
  });
});
