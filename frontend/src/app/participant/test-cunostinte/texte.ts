// Plicul 282-A: textele ecranului omului, aprobate de Andrei cuvânt cu cuvânt (9 dec 06:06,
// [282-texte-ecran]). Ce e între acolade îl pune `umple`; șabloanele nu se schimbă aici.
export const TEXTE = {
  TO1: "Testul de la început",
  TO2: "Testul de la final",
  TO3: "Testul de după 6 săptămâni",
  TO4: "{n} întrebări din curs, cam 10 minute. Merge și pe telefon.",
  TO5: "Se închide pe {zi}, la {ora}.",
  TO6: "Începe testul",
  TO7: "Ai trimis testul de la început.",
  TO8: "Testul de la final se deschide pe {zi}, la 16:00.",
  TO9: "Testul de după 6 săptămâni se deschide pe {zi}.",
  TO10: "Ai răspuns corect la {x} din {n}.",
  TO11: "La început: {x} din {n}.",
  TO12: "După training: {x} din {n}.",
  TO13: "Răspunsurile corecte le poți vedea după {zi}.",
  TO14: "Vezi răspunsurile corecte",
  TO15: "Scorul îl vedeți doar tu și trainerul. Nu intră în notele de la Cody.",
  TO16: "Pot fi corecte una sau două variante. Bifează-le pe toate cele corecte.",
  TO17: "O singură variantă e corectă.",
  TO18: "Întrebarea {i} din {n}",
  TO19: "Poți bifa cel mult două variante.",
  TO20: "Înapoi",
  TO21: "Mai departe",
  TO22: "Ai răspuns la toate cele {n} întrebări. După ce trimiți, nu mai poți schimba răspunsurile.",
  TO23: "Trimite testul",
  TO24: "Mulțumim! Testul a fost trimis.",
  TO25: "Testul s-a închis între timp. Răspunsurile nu s-au trimis.",
  TO26: "Nu am putut trimite testul. Încearcă din nou.",
  TO27: "Acum nu ai niciun test deschis.",
  TO28: "Se încarcă testul…",
  TO29: "Răspunsurile corecte",
  TO30: "Corect",
  TO31: "Ai bifat",
  TO32: "Nu am putut încărca testul. Încearcă din nou mai târziu.",
} as const;

/** Pune valorile în locul lui {cheie}; restul textului rămâne octet cu octet. */
export function umple(text: string, valori: Record<string, string | number>): string {
  return text.replace(/\{(\w+)\}/g, (tot, cheie: string) => (cheie in valori ? String(valori[cheie]) : tot));
}
