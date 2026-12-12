import { describe, expect, it } from "vitest";
import { deLaCe, urmatoareaBucata, type ReplicaPentruVoce } from "./coada-vocii";

// Plicul 278-A, §4.3: ce se citește și în ce ordine. Funcții curate, fără browser.

const cody = (id: string, ordinal: number, voce?: ReplicaPentruVoce["voce"], evaluareVine?: boolean) =>
  ({ id, ordinal, role: "actor", voce, evaluareVine }) as ReplicaPentruVoce;
const om = (id: string, ordinal: number) => ({ id, ordinal, role: "participant" }) as ReplicaPentruVoce;

function toate(replici: ReplicaPentruVoce[], dela = 0) {
  const citite = new Set<string>();
  const pasi: string[] = [];
  for (;;) {
    const p = urmatoareaBucata(replici, citite, dela);
    if (p.fel !== "citeste") {
      pasi.push(p.fel);
      return pasi;
    }
    pasi.push(`${p.id}:${p.nr}`);
    citite.add(`${p.id}:${p.nr}`);
  }
}

describe("coada vocii (plicul 278-A)", () => {
  it("q1 · ordinea: bucățile în ordinea ordinalului și a lui nr; replica omului nu apare", () => {
    const replici = [cody("c1", 1, ["scena", "personaj"]), om("o2", 2), cody("c3", 3, ["personaj", "profesor"])];
    expect(toate(replici)).toEqual(["c1:0", "c1:1", "c3:0", "c3:1", "gata"]);
  });

  it("q2 · nota care vine: așteaptă; când vine profesorul, îl citește", () => {
    const citite = new Set(["c1:0"]);
    expect(urmatoareaBucata([cody("c1", 1, ["personaj"], true)], citite, 0)).toEqual({ fel: "asteapta" });
    expect(urmatoareaBucata([cody("c1", 1, ["personaj", "profesor"], false)], citite, 0)).toEqual({
      fel: "citeste",
      id: "c1",
      nr: 1,
    });
  });

  it("q3 · nota care nu mai vine: gata, nu așteaptă la nesfârșit", () => {
    expect(urmatoareaBucata([cody("c1", 1, ["personaj"], false)], new Set(["c1:0"]), 0)).toEqual({ fel: "gata" });
  });

  it("q4 · deLaCe: ultima a lui Cody → ordinalul ei; ultima a omului → +1; goală → 0; cele vechi nu se citesc", () => {
    expect(deLaCe([cody("c1", 1, ["scena"]), om("o2", 2), cody("c3", 3, ["personaj"])])).toBe(3);
    expect(deLaCe([cody("c1", 1, ["scena"]), om("o2", 2)])).toBe(3);
    expect(deLaCe([])).toBe(0);
    const replici = [cody("c1", 1, ["scena"]), om("o2", 2), cody("c3", 3, ["personaj"])];
    expect(toate(replici, deLaCe(replici))).toEqual(["c3:0", "gata"]);
  });

  it("q5 · fără voce: replica se sare, fără eroare", () => {
    expect(toate([cody("c1", 1), cody("c2", 2, []), cody("c3", 3, ["scena"])])).toEqual(["c3:0", "gata"]);
  });

  it("q6 · replica provizorie a omului la coadă: deLaCe = ultimul ordinal salvat + 1 (CI-278A-4)", () => {
    const replici = [
      cody("c1", 1, ["scena"]),
      om("o2", 2),
      cody("c3", 3, ["personaj"]),
      om("o4", 4),
      { id: "in-asteptare-2026-12-07T10:00:00Z", ordinal: 0, role: "participant" } as ReplicaPentruVoce,
    ];
    expect(deLaCe(replici)).toBe(5);
    expect(toate(replici, 5)).toEqual(["gata"]);
  });
});
