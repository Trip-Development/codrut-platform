import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

// Plicul 278-A, §4.3: un singur element audio, deblocat în atingere; 8 s până la sunet.

class AudioFals {
  static facute: AudioFals[] = [];
  src = "";
  preload = "";
  atribute: Record<string, string> = {};
  ascultatori: Record<string, Set<() => void>> = {};
  play = vi.fn(() => Promise.resolve());
  pause = vi.fn();
  load = vi.fn();
  constructor() {
    AudioFals.facute.push(this);
  }
  setAttribute(k: string, v: string) {
    this.atribute[k] = v;
  }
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

async function difuzor() {
  const m = await import("./difuzorul");
  return { d: m.creeazaDifuzorul(), TIMP: m.TIMP_PANA_LA_SUNET_MS };
}

beforeEach(() => {
  AudioFals.facute = [];
  vi.stubGlobal("Audio", AudioFals);
  URL.createObjectURL = vi.fn(() => "blob:sunet-tacut");
  vi.useFakeTimers();
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("difuzorul (plicul 278-A)", () => {
  it("d1 · deblocarea cheamă play SINCRON cu adresa; fără adresă, sunetul tăcut blob:", async () => {
    const { d } = await difuzor();
    d.deblocheaza("/api/practice/voce/replica/r1/0").catch(() => {});
    const el = AudioFals.facute[0];
    expect(el.play).toHaveBeenCalledTimes(1);
    expect(el.src).toBe("/api/practice/voce/replica/r1/0");
    expect(el.atribute.playsinline).toBe("");
    const { d: d2 } = await difuzor();
    await d2.deblocheaza();
    const el2 = AudioFals.facute[1];
    expect(el2.src.startsWith("blob:")).toBe(true);
    expect(el2.play).toHaveBeenCalledTimes(1);
  });

  it("d1b · prima bucată are sfârșit: se rezolvă la ended; fără playing în 8 s pică (CI-278A-5)", async () => {
    const { d, TIMP } = await difuzor();
    const prima = d.deblocheaza("/a/0");
    const el = AudioFals.facute[0];
    let gata = false;
    prima.then(() => (gata = true));
    el.trimite("playing");
    el.trimite("ended");
    await vi.advanceTimersByTimeAsync(0);
    expect(gata).toBe(true);
    const p = d.deblocheaza("/a/1");
    const r = expect(p).rejects.toThrow("voce");
    await vi.advanceTimersByTimeAsync(TIMP);
    await r;
  });

  it("d2 · un singur element: deblocare + trei cântări → new Audio o dată, src schimbat pe același", async () => {
    const { d } = await difuzor();
    await d.deblocheaza();
    for (const u of ["/a/0", "/a/1", "/a/2"]) {
      const p = d.canta(u);
      const el = AudioFals.facute[0];
      expect(el.src).toBe(u);
      el.trimite("playing");
      el.trimite("ended");
      await p;
    }
    expect(AudioFals.facute).toHaveLength(1);
  });

  it("d3 · sfârșitul: canta se rezolvă la ended, nu mai devreme", async () => {
    const { d } = await difuzor();
    let gata = false;
    const p = d.canta("/a/0").then(() => (gata = true));
    const el = AudioFals.facute[0];
    el.trimite("playing");
    await vi.advanceTimersByTimeAsync(20000);
    expect(gata).toBe(false);
    el.trimite("ended");
    await p;
    expect(gata).toBe(true);
  });

  it("d4 · 8 secunde: fără playing → respinsă cu „voce” + pause; cu playing la 7.900 ms → nimic", async () => {
    const { d, TIMP } = await difuzor();
    expect(TIMP).toBe(8000);
    const p = d.canta("/a/0");
    const r = expect(p).rejects.toThrow("voce");
    await vi.advanceTimersByTimeAsync(8000);
    await r;
    const el = AudioFals.facute[0];
    expect(el.pause).toHaveBeenCalled();
    el.pause.mockClear();
    let stare = "asteapta";
    d.canta("/a/1").then(
      () => (stare = "gata"),
      () => (stare = "picat"),
    );
    await vi.advanceTimersByTimeAsync(7900);
    el.trimite("playing");
    await vi.advanceTimersByTimeAsync(5000);
    expect(stare).toBe("asteapta");
    expect(el.pause).not.toHaveBeenCalled();
  });

  it("d5 · eroarea: evenimentul error sau play respins → „voce”", async () => {
    const { d } = await difuzor();
    const p = d.canta("/a/0");
    AudioFals.facute[0].trimite("error");
    await expect(p).rejects.toThrow("voce");
    AudioFals.facute[0].play.mockImplementationOnce(() => Promise.reject(new Error("NotAllowedError")));
    await expect(d.canta("/a/1")).rejects.toThrow("voce");
  });

  it("d6 · oprirea în timpul unei cântări → pause, respinsă cu „oprit”", async () => {
    const { d } = await difuzor();
    const p = d.canta("/a/0");
    const r = expect(p).rejects.toThrow("oprit");
    d.opreste();
    await r;
    expect(AudioFals.facute[0].pause).toHaveBeenCalled();
  });
});
