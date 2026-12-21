import { describe, expect, it } from "vitest";

import { deLaCe, urmatoareaBucata, type ReplicaPentruVoce } from "./coada-vocii";

// Plicul 320: 🎧 pornit cât curge textul. Bula provizorie a personajului (plicul 313, id
// `treptat-in-asteptare-…`, ordinal 0) nu e o replică salvată. Funcții curate, fără browser.

const SALVATE: ReplicaPentruVoce[] = [
  { id: "c1", ordinal: 1, role: "actor", voce: ["scena"] },
  { id: "o2", ordinal: 2, role: "participant" },
  { id: "c3", ordinal: 3, role: "actor", voce: ["personaj"] },
];
const PROVIZORII: ReplicaPentruVoce[] = [
  { id: "in-asteptare-2026-12-21T10:00:00Z", ordinal: 0, role: "participant" },
  { id: "treptat-in-asteptare-2026-12-21T10:00:00Z", ordinal: 0, role: "actor", voce: [], evaluareVine: false },
];

describe("coada vocii, cu bula care crește (plicul 320)", () => {
  it("v1 · cât curge textul: deLaCe = după ultima replică salvată, nu 0", () => {
    expect(deLaCe([...SALVATE, ...PROVIZORII])).toBe(4);
  });

  it("v2 · bula nu se citește", () => {
    expect(urmatoareaBucata([...SALVATE, ...PROVIZORII], new Set(), 4)).toEqual({ fel: "gata" });
  });

  it("v3 · fără bulă: ca înainte, ultima replică a personajului", () => {
    expect(deLaCe(SALVATE)).toBe(3);
  });
});
