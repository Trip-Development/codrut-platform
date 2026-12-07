import { act, cleanup, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { ReplicaPentruVoce } from "./coada-vocii";
import { TEXTE_VOCE } from "./texte-voce";
import { useConversatiaCuVoce } from "./useConversatiaCuVoce";

// Plicul 278-A, §4.3: 🎧 citește replicile lui Cody pe măsură ce vin. Audio și fetch sunt false.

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
const U = (id: string, nr: number) => `/api/practice/voce/replica/${id}/${nr}`;
const cody = (id: string, ordinal: number, voce: ReplicaPentruVoce["voce"], evaluareVine = false) =>
  ({ id, ordinal, role: "actor", voce, evaluareVine }) as ReplicaPentruVoce;
const om = (id: string, ordinal: number) => ({ id, ordinal, role: "participant" }) as ReplicaPentruVoce;
let fetchFals: ReturnType<typeof vi.fn>;

async function sfarsit() {
  await act(async () => {
    el().trimite("playing");
    el().trimite("ended");
    await Promise.resolve();
  });
}

function porneste(replici: ReplicaPentruVoce[], poateVorbi = true) {
  return renderHook((p: { replici: ReplicaPentruVoce[]; poateVorbi: boolean }) =>
    useConversatiaCuVoce({ replici: p.replici, sursa: "replica", poateVorbi: p.poateVorbi }),
    { initialProps: { replici, poateVorbi } },
  );
}

beforeEach(() => {
  AudioFals.facute = [];
  vi.stubGlobal("Audio", AudioFals);
  URL.createObjectURL = vi.fn(() => "blob:sunet-tacut");
  fetchFals = vi.fn(() => Promise.resolve({ blob: () => Promise.resolve(new Blob()) }));
  vi.stubGlobal("fetch", fetchFals);
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("useConversatiaCuVoce (plicul 278-A)", () => {
  it("h1 · atingerea citește ultima replică: play sincron cu /0, apoi /1, apoi nimic", async () => {
    const { result } = porneste([cody("c1", 1, ["scena", "personaj"])]);
    act(() => result.current.comuta());
    expect(el().play).toHaveBeenCalledTimes(1);
    expect(el().src).toBe(U("c1", 0));
    expect(result.current.activ).toBe(true);
    await sfarsit();
    expect(el().src).toBe(U("c1", 1));
    await sfarsit();
    expect(el().play).toHaveBeenCalledTimes(2);
    expect(result.current.vorbeste).toBe(false);
    expect(result.current.gataDeAscultat).toBe(true);
  });

  it("h2 · replicile noi: personajul, apoi nota când sosește", async () => {
    const r1 = cody("c1", 1, ["scena"]);
    const { result, rerender } = porneste([r1]);
    act(() => result.current.comuta());
    await sfarsit();
    rerender({ replici: [r1, om("o2", 2), cody("c3", 3, ["personaj"], true)], poateVorbi: true });
    await act(async () => {});
    expect(el().src).toBe(U("c3", 0));
    await sfarsit();
    expect(el().play).toHaveBeenCalledTimes(2);
    rerender({ replici: [r1, om("o2", 2), cody("c3", 3, ["personaj", "profesor"], false)], poateVorbi: true });
    await act(async () => {});
    expect(el().src).toBe(U("c3", 1));
    expect(el().play).toHaveBeenCalledTimes(3);
  });

  it("h3 · oprirea: a doua atingere → pause, activ fals; o replică nouă nu se mai citește", async () => {
    const r1 = cody("c1", 1, ["scena"]);
    const { result, rerender } = porneste([r1]);
    act(() => result.current.comuta());
    await act(async () => result.current.comuta());
    expect(el().pause).toHaveBeenCalled();
    expect(result.current.activ).toBe(false);
    rerender({ replici: [r1, om("o2", 2), cody("c3", 3, ["personaj"])], poateVorbi: true });
    await act(async () => {});
    expect(el().play).toHaveBeenCalledTimes(1);
  });

  it("h4 · eroarea de voce: activ fals, T-V4, nicio bucată nouă; o nouă atingere golește eroarea", async () => {
    const r1 = cody("c1", 1, ["scena", "personaj"]);
    const { result } = porneste([r1]);
    act(() => result.current.comuta());
    await act(async () => {
      el().trimite("error");
      await Promise.resolve();
    });
    expect(result.current.activ).toBe(false);
    expect(result.current.eroare).toBe(TEXTE_VOCE.nuMerge);
    expect(el().play).toHaveBeenCalledTimes(1);
    act(() => result.current.comuta());
    expect(result.current.eroare).toBeNull();
  });

  it("h5 · încălzirea: cât sună bucata 0, fetch o dată pe bucata 1, nu și la randări noi", async () => {
    const r1 = cody("c1", 1, ["scena", "personaj"]);
    const { result, rerender } = porneste([r1]);
    act(() => result.current.comuta());
    await act(async () => {});
    expect(fetchFals).toHaveBeenCalledTimes(1);
    expect(fetchFals).toHaveBeenCalledWith(U("c1", 1), { credentials: "same-origin" });
    rerender({ replici: [r1], poateVorbi: true });
    rerender({ replici: [{ ...r1 }], poateVorbi: true });
    await act(async () => {});
    expect(fetchFals).toHaveBeenCalledTimes(1);
  });

  it("h6 · poateVorbi: fals → nu pornește; adevărat → pornește", async () => {
    const r1 = cody("c1", 1, ["scena"]);
    const { result, rerender } = porneste([r1], false);
    act(() => result.current.comuta());
    await sfarsit();
    rerender({ replici: [r1, om("o2", 2), cody("c3", 3, ["personaj"])], poateVorbi: false });
    await act(async () => {});
    expect(el().play).toHaveBeenCalledTimes(1);
    rerender({ replici: [r1, om("o2", 2), cody("c3", 3, ["personaj"])], poateVorbi: true });
    await act(async () => {});
    expect(el().src).toBe(U("c3", 0));
  });

  it("h6b · microfonul pornește cât sună o bucată → sunetul se oprește, fără T-V4, modul rămâne (CI-278A-6)", async () => {
    const r1 = cody("c1", 1, ["scena"]);
    const { result, rerender } = porneste([r1]);
    act(() => result.current.comuta());
    rerender({ replici: [r1], poateVorbi: false });
    await act(async () => {});
    expect(el().pause).toHaveBeenCalled();
    expect(result.current.eroare).toBeNull();
    expect(result.current.activ).toBe(true);
    rerender({ replici: [r1, om("o2", 2), cody("c3", 3, ["personaj"])], poateVorbi: true });
    await act(async () => {});
    expect(el().src).toBe(U("c3", 0));
  });

  it("h7 · fără nimic de citit: deblocare pe sunetul tăcut, apoi replica lui Cody când vine", async () => {
    const r1 = cody("c1", 1, ["scena"]);
    const { result, rerender } = porneste([r1, om("o2", 2)]);
    act(() => result.current.comuta());
    expect(el().play).toHaveBeenCalledTimes(1);
    expect(el().src.startsWith("blob:")).toBe(true);
    rerender({ replici: [r1, om("o2", 2), cody("c3", 3, ["personaj"])], poateVorbi: true });
    await act(async () => {});
    expect(el().src).toBe(U("c3", 0));
  });

  it("h8 · unmount → pause", async () => {
    const { result, unmount } = porneste([cody("c1", 1, ["scena"])]);
    act(() => result.current.comuta());
    unmount();
    expect(el().pause).toHaveBeenCalled();
  });
});
