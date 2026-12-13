/**
 * Plicul 170 — microfonul, partea de ecran.
 *
 * Doua lucruri, amandoua vazute de om:
 *  A. transcrierea goala (tacere, zgomot, ton) nu intra in caseta si NU se trimite singura;
 *  B. microfonul blocat de browser nu mai scrie „Eroare voce: Permission denied".
 */
import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { PLAFON_ONSTOP_MS, TEXTE_MICROFON, mesajDeMicrofon, useVoiceToText } from "@/hooks/useVoiceToText";

const transcribeAudio = vi.hoisted(() => vi.fn());
vi.mock("@/api/practice", () => ({ transcribeAudio }));

/** O eroare cu `name`, exact ce arunca `getUserMedia`. */
function eroareDom(nume: string, mesaj: string): Error {
  const e = new Error(mesaj);
  e.name = nume;
  return e;
}

/**
 * Un `MediaRecorder` de minciuna: la `stop()` da un bloc audio destul de mare ca sa treaca
 * poarta `size < 100` si cheama `onstop`, ca in browser.
 */
function pregatesteBrowserul(): { porneste: () => void } {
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
      return {
        fftSize: 512,
        frequencyBinCount: 256,
        // 128 = linie dreapta = tacere, deci porneste timerul de oprire automata
        getByteTimeDomainData: (a: Uint8Array) => a.fill(128),
        connect: () => {},
      };
    }
    createMediaStreamSource() {
      return { connect: () => {} };
    }
    createOscillator() {
      return {
        type: "", frequency: { setValueAtTime: () => {} },
        connect: () => {}, start: () => {}, stop: () => {},
      };
    }
    createGain() {
      return {
        gain: { setValueAtTime: () => {}, exponentialRampToValueAtTime: () => {} },
        connect: () => {},
      };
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
  return { porneste: () => {} };
}

describe("useVoiceToText — fara vorbire nu se inventeaza o replica (plicul 170)", () => {
  beforeEach(() => {
    vi.unstubAllGlobals();
    transcribeAudio.mockReset();
    pregatesteBrowserul();
  });

  it("transcrierea goala nu intra in caseta si NU se trimite singura", async () => {
    // Pe proba, 2 s de ton ieseau „Bună ziua." si se trimiteau singure. Cu promptul reparat
    // modelul intoarce gol — iar ecranul trebuie sa nu faca nimic cu golul.
    transcribeAudio.mockResolvedValue({ text: "", estimated_usd: 0 });
    const onTranscript = vi.fn();
    const onError = vi.fn();
    const { result } = renderHook(() => useVoiceToText({ onTranscript, onError }));

    await act(async () => {
      await result.current.startListening();
    });
    await act(async () => {
      result.current.stopListening();
    });

    await waitFor(() => expect(transcribeAudio).toHaveBeenCalledTimes(1));
    expect(onTranscript).not.toHaveBeenCalled();
    expect(result.current.transcript).toBe("");
    expect(result.current.error).toBe(TEXTE_MICROFON.nimicAuzit);
    expect(onError).toHaveBeenCalledWith(TEXTE_MICROFON.nimicAuzit, true);
  });

  it("textul numai din spatii se trateaza ca gol", async () => {
    transcribeAudio.mockResolvedValue({ text: "   \n ", estimated_usd: 0 });
    const onTranscript = vi.fn();
    const { result } = renderHook(() => useVoiceToText({ onTranscript }));

    await act(async () => {
      await result.current.startListening();
    });
    await act(async () => {
      result.current.stopListening();
    });

    await waitFor(() => expect(result.current.error).toBe(TEXTE_MICROFON.nimicAuzit));
    expect(onTranscript).not.toHaveBeenCalled();
  });

  it("vorbirea adevarata trece in caseta, ca pana acum", async () => {
    transcribeAudio.mockResolvedValue({
      text: "  Bună ziua, aș vrea să discutăm despre termenul de predare.  ",
      estimated_usd: 0,
    });
    const onTranscript = vi.fn();
    const { result } = renderHook(() => useVoiceToText({ onTranscript }));

    await act(async () => {
      await result.current.startListening();
    });
    await act(async () => {
      result.current.stopListening();
    });

    await waitFor(() =>
      expect(onTranscript).toHaveBeenCalledWith(
        "Bună ziua, aș vrea să discutăm despre termenul de predare.",
      ),
    );
    expect(result.current.error).toBeNull();
  });
});

describe("mesajDeMicrofon — microfonul blocat, pe limba omului (plicul 170)", () => {
  it("permisiunea refuzata spune ce sa apese, nu „Permission denied”", () => {
    const { text, pentruOm } = mesajDeMicrofon(eroareDom("NotAllowedError", "Permission denied"));
    expect(pentruOm).toBe(true);
    expect(text).toBe(TEXTE_MICROFON.faraPermisiune);
    expect(text).toContain("Permite microfonul pentru acest site");
    expect(text).not.toContain("Permission denied");
  });

  it("SecurityError primeste acelasi text", () => {
    expect(mesajDeMicrofon(eroareDom("SecurityError", "blocked")).text).toBe(
      TEXTE_MICROFON.faraPermisiune,
    );
  });

  it("niciun microfon la dispozitiv", () => {
    const { text, pentruOm } = mesajDeMicrofon(
      eroareDom("NotFoundError", "Requested device not found"),
    );
    expect(pentruOm).toBe(true);
    expect(text).toBe(TEXTE_MICROFON.faraMicrofon);
  });

  it("o eroare neprevazuta ramane tehnica, cu prefix", () => {
    const { text, pentruOm } = mesajDeMicrofon(eroareDom("AbortError", "ceva neasteptat"));
    expect(pentruOm).toBe(false);
    expect(text).toBe("ceva neasteptat");
  });

  it("ce nu e eroare deloc nu darama ecranul", () => {
    expect(mesajDeMicrofon("sir gol")).toEqual({
      text: "Nu am putut accesa microfonul",
      pentruOm: false,
    });
  });
});

describe("useVoiceToText — microfonul doar scrie (plicul 176)", () => {
  beforeEach(() => {
    vi.unstubAllGlobals();
    vi.useRealTimers();
    transcribeAudio.mockReset();
    pregatesteBrowserul();
  });

  it("oprit singur pe tăcere: textul merge numai în casetă, niciun alt apel invers", async () => {
    // Analizorul fals n-are citirea în virgulă mobilă → pragul lui 174 cade deschis („trimite la
    // transcriere”); aici se verifică numai drumul textului, nu dacă e vorbire.
    transcribeAudio.mockResolvedValue({
      text: "Bună ziua, aș vrea să discutăm despre termenul de predare.",
      estimated_usd: 0,
    });
    const onTranscript = vi.fn();
    const onError = vi.fn();
    // Opțiunile cârligului sunt numai acestea două: altă cale a textului n-are pe unde ieși.
    const { result } = renderHook(() => useVoiceToText({ onTranscript, onError }));

    vi.useFakeTimers({ shouldAdvanceTime: true, toFake: ["setTimeout", "clearTimeout"] });
    await act(async () => {
      await result.current.startListening();
    });
    expect(result.current.isListening).toBe(true);
    await act(() => vi.advanceTimersByTimeAsync(6000)); // oprirea pe tăcere a aplicației
    vi.useRealTimers();

    await waitFor(() => expect(transcribeAudio).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(result.current.isTranscribing).toBe(false));
    expect(result.current.isListening).toBe(false);
    expect(onTranscript).toHaveBeenCalledTimes(1);
    expect(onTranscript).toHaveBeenCalledWith("Bună ziua, aș vrea să discutăm despre termenul de predare.");
    expect(onError).not.toHaveBeenCalled();
  });
});

describe("useVoiceToText — renunta (plicul 278-B)", () => {
  beforeEach(() => {
    vi.unstubAllGlobals();
    vi.useRealTimers();
    transcribeAudio.mockReset();
    transcribeAudio.mockResolvedValue({ text: "Vreau raportul vineri.", estimated_usd: 0 });
    pregatesteBrowserul();
  });

  it("m1 · pornit, apoi renunta: nicio transcriere, niciun apel invers, microfonul oprit", async () => {
    const onTranscript = vi.fn();
    const onError = vi.fn();
    const { result } = renderHook(() => useVoiceToText({ onTranscript, onError }));
    await act(async () => {
      await result.current.startListening();
    });
    expect(result.current.isListening).toBe(true);
    await act(async () => {
      result.current.renunta();
    });
    await act(async () => {
      await new Promise((r) => setTimeout(r, 20));
    });
    expect(result.current.isListening).toBe(false);
    expect(transcribeAudio).not.toHaveBeenCalled();
    expect(onTranscript).not.toHaveBeenCalled();
    expect(onError).not.toHaveBeenCalled();
  });

  it("m2 · după renunta, o pornire nouă transcrie ca azi (steagul nu rămâne agățat)", async () => {
    const onTranscript = vi.fn();
    const { result } = renderHook(() => useVoiceToText({ onTranscript }));
    await act(async () => {
      await result.current.startListening();
    });
    await act(async () => {
      result.current.renunta();
    });
    await act(async () => {
      await result.current.startListening();
    });
    await act(async () => {
      result.current.stopListening();
    });
    await waitFor(() => expect(onTranscript).toHaveBeenCalledWith("Vreau raportul vineri."));
    expect(transcribeAudio).toHaveBeenCalledTimes(1);
  });

  it("m3 · renunta cât getUserMedia așteaptă: la răspuns pistele se opresc, nimic nu se înregistrează", async () => {
    let rezolva!: (s: unknown) => void;
    const opreste = vi.fn();
    const getUserMedia = vi.fn(() => new Promise((ok) => (rezolva = ok)));
    vi.stubGlobal("navigator", { ...navigator, mediaDevices: { getUserMedia } });
    const onTranscript = vi.fn();
    const onError = vi.fn();
    const { result } = renderHook(() => useVoiceToText({ onTranscript, onError }));
    let pornire!: Promise<void>;
    act(() => {
      pornire = result.current.startListening();
    });
    expect(getUserMedia).toHaveBeenCalledTimes(1);
    act(() => {
      result.current.renunta();
    });
    await act(async () => {
      rezolva({ getTracks: () => [{ stop: opreste }] });
      await pornire;
    });
    expect(opreste).toHaveBeenCalledTimes(1);
    expect(result.current.isListening).toBe(false);
    expect(transcribeAudio).not.toHaveBeenCalled();
    expect(onTranscript).not.toHaveBeenCalled();
    expect(onError).not.toHaveBeenCalled();
  });

  it("m4 · renunta cât transcribeAudio așteaptă: nici onTranscript, nici onError", async () => {
    let rezolva!: (v: unknown) => void;
    transcribeAudio.mockReturnValue(new Promise((ok) => (rezolva = ok)));
    const onTranscript = vi.fn();
    const onError = vi.fn();
    const { result } = renderHook(() => useVoiceToText({ onTranscript, onError }));
    await act(async () => {
      await result.current.startListening();
    });
    await act(async () => {
      result.current.stopListening();
    });
    await waitFor(() => expect(transcribeAudio).toHaveBeenCalledTimes(1));
    expect(result.current.isTranscribing).toBe(true);
    act(() => {
      result.current.renunta();
    });
    await act(async () => {
      rezolva({ text: "Vreau raportul vineri.", estimated_usd: 0 });
      await new Promise((r) => setTimeout(r, 20));
    });
    expect(onTranscript).not.toHaveBeenCalled();
    expect(onError).not.toHaveBeenCalled();
    expect(result.current.isTranscribing).toBe(false);
  });
});

/**
 * Plicul 285 — semnul la oprirea microfonului. Un `MediaRecorder` „lent”: `onstop` vine după
 * `intarziere` ms (ceas fals) sau deloc (`null`). Ceasul nu curge singur.
 */
describe("useVoiceToText — semnul la oprire (plicul 285)", () => {
  function recorderLent(intarziere: number | null) {
    class RecorderLent {
      state = "recording";
      ondataavailable: ((e: { data: Blob }) => void) | null = null;
      onstop: (() => void) | null = null;
      start() {}
      stop() {
        this.state = "inactive";
        const f = this.onstop;
        if (intarziere !== null) setTimeout(() => f?.(), intarziere);
      }
      static isTypeSupported() {
        return true;
      }
    }
    vi.stubGlobal("MediaRecorder", RecorderLent);
  }
  async function pornit(intarziere: number | null) {
    recorderLent(intarziere);
    const onTranscript = vi.fn();
    const onError = vi.fn();
    const { result } = renderHook(() => useVoiceToText({ onTranscript, onError }));
    await act(async () => {
      await result.current.startListening();
    });
    vi.useFakeTimers({ shouldAdvanceTime: false, toFake: ["setTimeout", "clearTimeout", "Date"] });
    return { result, onTranscript, onError };
  }

  beforeEach(() => {
    vi.unstubAllGlobals();
    vi.useRealTimers();
    transcribeAudio.mockReset();
    transcribeAudio.mockResolvedValue({ text: "Vreau raportul vineri.", estimated_usd: 0 });
    pregatesteBrowserul();
  });
  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it("h1 · oprit: isTranscribing e adevărat imediat, înainte de onstop", async () => {
    const { result, onTranscript } = await pornit(1500);
    act(() => {
      result.current.stopListening();
    });
    expect(result.current.isTranscribing).toBe(true);
    expect(transcribeAudio).not.toHaveBeenCalled();
    await act(() => vi.advanceTimersByTimeAsync(1500));
    expect(transcribeAudio).toHaveBeenCalledTimes(1);
    await act(async () => {
      await Promise.resolve();
    });
    expect(onTranscript).toHaveBeenCalledWith("Vreau raportul vineri.");
    expect(result.current.isTranscribing).toBe(false);
  });

  it("h2 · clip prea scurt: după onstop isTranscribing e fals, fără transcriere și fără mesaj", async () => {
    vi.stubGlobal("Blob", class extends Blob {
      get size() {
        return 50;
      }
    });
    const { result, onError } = await pornit(1500);
    act(() => {
      result.current.stopListening();
    });
    await act(() => vi.advanceTimersByTimeAsync(1500));
    expect(result.current.isTranscribing).toBe(false);
    expect(transcribeAudio).not.toHaveBeenCalled();
    expect(onError).not.toHaveBeenCalled();
    expect(result.current.error).toBeNull();
  });

  it("h3 · renunta: isTranscribing rămâne fals înainte și după onstop; nicio transcriere", async () => {
    const { result } = await pornit(1500);
    act(() => {
      result.current.renunta();
    });
    expect(result.current.isTranscribing).toBe(false);
    await act(() => vi.advanceTimersByTimeAsync(1500));
    expect(result.current.isTranscribing).toBe(false);
    expect(transcribeAudio).not.toHaveBeenCalled();
  });

  it("h4 · onstop nu vine: semnul imediat, încă acolo la PLAFON − 1, dispărut la PLAFON; nicio transcriere", async () => {
    const { result } = await pornit(null);
    act(() => {
      result.current.stopListening();
    });
    expect(result.current.isTranscribing).toBe(true);
    expect(PLAFON_ONSTOP_MS).toBe(5000);
    await act(() => vi.advanceTimersByTimeAsync(PLAFON_ONSTOP_MS - 1));
    expect(result.current.isTranscribing).toBe(true);
    await act(() => vi.advanceTimersByTimeAsync(1));
    expect(result.current.isTranscribing).toBe(false);
    expect(transcribeAudio).not.toHaveBeenCalled();
  });

  it("h5 · onstop vine după plasă (6000 ms): nicio transcriere, isTranscribing rămâne fals (CI-285-2)", async () => {
    const { result, onTranscript } = await pornit(6000);
    act(() => {
      result.current.stopListening();
    });
    await act(() => vi.advanceTimersByTimeAsync(6000));
    await act(async () => {
      await Promise.resolve();
    });
    expect(transcribeAudio).not.toHaveBeenCalled();
    expect(onTranscript).not.toHaveBeenCalled();
    expect(result.current.isTranscribing).toBe(false);
  });
});
