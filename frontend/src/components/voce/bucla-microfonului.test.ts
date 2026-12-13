import { describe, expect, it } from "vitest";

import { TEXTE_MICROFON } from "@/hooks/useVoiceToText";
import {
  PAUZA_INAINTE_DE_MICROFON_MS,
  eroareCareOpresteModul,
  textulDeTrimis,
  trebuieSaAsculte,
  type StareaBuclei,
} from "./bucla-microfonului";

// Plicul 278-B: când pornește microfonul singur, ce se trimite, ce eroare oprește 🎧.

const TOATE: StareaBuclei = {
  modulPornit: true,
  gataDeAscultat: true,
  sesiuneDeschisa: true,
  seTrimite: false,
  asculta: false,
  transcrie: false,
  casetaGoala: true,
  ultimaEsteACody: true,
  notaVine: false,
  opritInRunda: false,
  paginaVizibila: true,
};

describe("bucla microfonului (plicul 278-B)", () => {
  it("d1 · trebuieSaAsculte: toate condițiile → da; oricare schimbată → nu", () => {
    expect(PAUZA_INAINTE_DE_MICROFON_MS).toBe(300);
    expect(trebuieSaAsculte(TOATE)).toBe(true);
    const schimbate: Partial<StareaBuclei>[] = [
      { modulPornit: false },
      { gataDeAscultat: false },
      { sesiuneDeschisa: false },
      { seTrimite: true },
      { asculta: true },
      { transcrie: true },
      { casetaGoala: false },
      { ultimaEsteACody: false },
      { notaVine: true },
      { opritInRunda: true },
      { paginaVizibila: false },
    ];
    expect(schimbate).toHaveLength(Object.keys(TOATE).length);
    for (const s of schimbate) {
      expect(trebuieSaAsculte({ ...TOATE, ...s }), JSON.stringify(s)).toBe(false);
    }
  });

  it("d2 · textulDeTrimis: căsuța + transcrierea, fără spații la capete", () => {
    expect(textulDeTrimis("", "Bună")).toBe("Bună");
    expect(textulDeTrimis("Deci", "vreau vineri")).toBe("Deci vreau vineri");
    expect(textulDeTrimis("  Deci  ", "  vreau vineri. ")).toBe("Deci vreau vineri.");
    expect(textulDeTrimis("   ", " Bună ")).toBe("Bună");
  });

  it("d3 · eroareCareOpresteModul: numai fără permisiune și fără microfon", () => {
    expect(eroareCareOpresteModul(TEXTE_MICROFON.faraPermisiune)).toBe(true);
    expect(eroareCareOpresteModul(TEXTE_MICROFON.faraMicrofon)).toBe(true);
    expect(eroareCareOpresteModul(TEXTE_MICROFON.nimicAuzit)).toBe(false);
    expect(eroareCareOpresteModul("Eroare voce: x")).toBe(false);
  });
});
