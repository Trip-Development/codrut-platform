import { describe, expect, it } from "vitest";

// Plicul 282-A: zilele și orele vin gata socotite de server, în ora României („YYYY-MM-DDTHH:MM”).
describe("zile", () => {
  it("ziua și ora din șirul local", async () => {
    const { ziua, ora } = await import("./zile");
    expect(ziua("2027-01-19T23:59")).toBe("19 ianuarie");
    expect(ora("2027-01-12T09:00")).toBe("09:00");
    expect(ziua("2027-03-02T23:59")).toBe("2 martie");
  });

  it("toate cele 12 luni", async () => {
    const { ziua } = await import("./zile");
    const luni = ["ianuarie", "februarie", "martie", "aprilie", "mai", "iunie", "iulie", "august",
      "septembrie", "octombrie", "noiembrie", "decembrie"];
    luni.forEach((luna, i) => {
      expect(ziua(`2027-${String(i + 1).padStart(2, "0")}-01T10:00`)).toBe(`1 ${luna}`);
    });
  });

  it("nu folosește Date și nici fusul", async () => {
    const fs = await import("node:fs");
    const path = await import("node:path");
    const sursa = fs.readFileSync(path.resolve(__dirname, "zile.ts"), "utf8");
    expect(sursa).not.toMatch(/new Date|Date\.|Intl|timeZone/);
  });
});
