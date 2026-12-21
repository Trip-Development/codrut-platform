import type { RolVoce } from "./adresa-vocii";

// Plicul 278-A: ce se citește și în ce ordine. Funcții curate, fără React și fără browser.

export type ReplicaPentruVoce = {
  id: string;
  ordinal: number;
  role: string;
  voce?: RolVoce[];
  evaluareVine?: boolean;
};

export type PasulVocii = { fel: "citeste"; id: string; nr: number } | { fel: "asteapta" } | { fel: "gata" };

// Replica omului pusă în fir înainte de răspunsul serverului (plicul 83) nu se citește niciodată
// și nu contează la ordinale (CI-278A-4).
function provizorie(r: ReplicaPentruVoce): boolean {
  // Plicul 320: nici bula personajului care crește cât curge textul (plicul 313).
  return r.id.startsWith("in-asteptare-") || r.id.startsWith("treptat-in-asteptare-");
}

/** Ordinalul de la care se citește când pornește 🎧. */
export function deLaCe(replici: readonly ReplicaPentruVoce[]): number {
  const salvate = replici.filter((r) => !provizorie(r));
  if (salvate.length === 0) return 0;
  const ultima = replici[replici.length - 1];
  if (!provizorie(ultima) && ultima.role === "actor") return ultima.ordinal;
  return Math.max(...salvate.map((r) => r.ordinal)) + 1;
}

/** Următoarea bucată de citit: prima necitită, în ordinea ordinalului și a lui `nr`. */
export function urmatoareaBucata(
  replici: readonly ReplicaPentruVoce[],
  citite: ReadonlySet<string>,
  dela: number,
): PasulVocii {
  const aleLuiCody = replici
    .filter((r) => r.role === "actor" && !provizorie(r) && r.ordinal >= dela)
    .sort((a, b) => a.ordinal - b.ordinal);
  for (const r of aleLuiCody) {
    const voce = r.voce ?? [];
    for (let nr = 0; nr < voce.length; nr += 1) {
      if (!citite.has(`${r.id}:${nr}`)) return { fel: "citeste", id: r.id, nr };
    }
    if (r.evaluareVine === true) return { fel: "asteapta" };
  }
  return { fel: "gata" };
}
