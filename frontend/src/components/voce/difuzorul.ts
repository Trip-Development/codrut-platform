// Plicul 278-A: UN singur element audio pe pagină, deblocat la prima atingere (iPhone cere ca
// `play()` să fie chemat chiar în atingere). Apoi toate bucățile trec prin același element.
// Nimic nu pornește singur: fără redare automată, fără `play()` la randare.

export const TIMP_PANA_LA_SUNET_MS = 8000;

export type Difuzorul = {
  deblocheaza(url?: string): Promise<void>;
  canta(url: string): Promise<void>;
  opreste(): void;
};

let sunetulTacut: string | null = null;

// Un WAV de 0,05 s (8 kHz, 16 biți, mono, zerouri), făcut în pagină: CSP permite `blob:`.
function adresaSunetuluiTacut(): string {
  if (sunetulTacut) return sunetulTacut;
  const esantioane = 400;
  const date = esantioane * 2;
  const b = new DataView(new ArrayBuffer(44 + date));
  const scrie = (loc: number, s: string) => {
    for (let i = 0; i < s.length; i += 1) b.setUint8(loc + i, s.charCodeAt(i));
  };
  scrie(0, "RIFF");
  b.setUint32(4, 36 + date, true);
  scrie(8, "WAVE");
  scrie(12, "fmt ");
  b.setUint32(16, 16, true);
  b.setUint16(20, 1, true);
  b.setUint16(22, 1, true);
  b.setUint32(24, 8000, true);
  b.setUint32(28, 16000, true);
  b.setUint16(32, 2, true);
  b.setUint16(34, 16, true);
  scrie(36, "data");
  b.setUint32(40, date, true);
  sunetulTacut = URL.createObjectURL(new Blob([b.buffer], { type: "audio/wav" }));
  return sunetulTacut;
}

export function creeazaDifuzorul(): Difuzorul {
  let el: HTMLAudioElement | null = null;
  let curent: ((err?: Error) => void) | null = null;

  const element = (): HTMLAudioElement => {
    if (!el) {
      el = new Audio();
      el.preload = "auto";
      el.setAttribute("playsinline", "");
    }
    return el;
  };

  const golesc = () => {
    if (!el) return;
    el.pause();
    el.removeAttribute("src");
    el.load();
  };

  // `play()` e chemat sincron, în executorul promisiunii (deci și în handlerul atingerii).
  const porneste = (url: string): Promise<void> => {
    const e = element();
    if (curent) curent(new Error("oprit"));
    return new Promise<void>((resolve, reject) => {
      let terminat = false;
      const laPlaying = () => clearTimeout(ceas);
      const laEnded = () => termina();
      const laError = () => termina(new Error("voce"));
      const termina = (err?: Error) => {
        if (terminat) return;
        terminat = true;
        clearTimeout(ceas);
        e.removeEventListener("playing", laPlaying);
        e.removeEventListener("ended", laEnded);
        e.removeEventListener("error", laError);
        if (curent === termina) curent = null;
        if (err) {
          if (err.message === "voce") golesc();
          reject(err);
        } else {
          resolve();
        }
      };
      const ceas = setTimeout(() => termina(new Error("voce")), TIMP_PANA_LA_SUNET_MS);
      e.addEventListener("playing", laPlaying);
      e.addEventListener("ended", laEnded);
      e.addEventListener("error", laError);
      curent = termina;
      e.src = url;
      try {
        const p = e.play();
        if (p && typeof p.catch === "function") p.catch(() => termina(new Error("voce")));
      } catch {
        termina(new Error("voce"));
      }
    });
  };

  return {
    deblocheaza(url?: string): Promise<void> {
      if (url) return porneste(url);
      const e = element();
      e.src = adresaSunetuluiTacut();
      try {
        const p = e.play();
        if (p && typeof p.catch === "function") p.catch(() => {});
      } catch {
        // la sunetul tăcut, o respingere nu e eroare
      }
      return Promise.resolve();
    },
    canta: porneste,
    opreste() {
      if (curent) curent(new Error("oprit"));
      golesc();
    },
  };
}
