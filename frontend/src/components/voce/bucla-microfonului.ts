import { TEXTE_MICROFON } from "@/hooks/useVoiceToText";

// Plicul 278-B: conversația cu voce, partea B. Funcții curate, fără React și fără browser:
// când pornește microfonul singur, ce se trimite și ce eroare oprește 🎧.

/** Coada sunetului lui Cody să nu intre în microfon. */
export const PAUZA_INAINTE_DE_MICROFON_MS = 300;

export type StareaBuclei = {
  modulPornit: boolean;
  gataDeAscultat: boolean;
  sesiuneDeschisa: boolean;
  seTrimite: boolean;
  asculta: boolean;
  transcrie: boolean;
  casetaGoala: boolean;
  ultimaEsteACody: boolean;
  notaVine: boolean;
  opritInRunda: boolean;
  paginaVizibila: boolean;
};

/**
 * Microfonul pornește singur numai când toate sunt adevărate: 🎧 pornit, Cody a terminat de citit,
 * sesiunea e deschisă, nu se trimite nimic, microfonul nu ascultă și nu transcrie, căsuța e goală,
 * ultima replică e a lui Cody și nota ei nu mai vine, în runda asta n-a pornit și nu s-a oprit deja,
 * pagina se vede. Așteptarea notei are plafonul ecranului de azi (plicul 247, 45 s; CI-278B-3).
 */
export function trebuieSaAsculte(s: StareaBuclei): boolean {
  return (
    s.modulPornit &&
    s.gataDeAscultat &&
    s.sesiuneDeschisa &&
    !s.seTrimite &&
    !s.asculta &&
    !s.transcrie &&
    s.casetaGoala &&
    s.ultimaEsteACody &&
    !s.notaVine &&
    !s.opritInRunda &&
    s.paginaVizibila
  );
}

/** Ce pleacă: ce era în căsuță, apoi transcrierea, cu un spațiu între; fără spații la capete. */
export function textulDeTrimis(caseta: string, transcriere: string): string {
  return [caseta.trim(), transcriere.trim()].filter((t) => t.length > 0).join(" ");
}

/** Fără permisiune sau fără microfon, 🎧 se oprește (altfel ar încerca la fiecare rundă). */
export function eroareCareOpresteModul(text: string): boolean {
  return text === TEXTE_MICROFON.faraPermisiune || text === TEXTE_MICROFON.faraMicrofon;
}
