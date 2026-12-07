import { createHash } from "node:crypto";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { ButonulConversatiei, RandulVocii } from "./ButonulConversatiei";
import { TEXTE_VOCE } from "./texte-voce";

// Plicul 278-A: etichetele 🎧 și textele aprobate de Andrei (6 dec 11:31), cu amprentele lor.

afterEach(cleanup);

const AMPRENTE: Record<string, string> = {
  porneste: "bd84b551b4a447d3ff55ee0dabd2d435488af34f35c46950c0ffc291bdee6fd9",
  opreste: "28f4fb4f0fe15330b75e456ffb43e7dacf1aa318bf47678b5ee5f0d57005f159",
  vorbeste: "a45b411cf2bfe1111dda7a5802bfa2e0309f1958f40811ea23cd490dfd9880a3",
  nuMerge: "4cb7b1ba23a1dd02ab99463bff564f841a4021b678ea9bb638d8f87736ac7630",
  eticheta: "0d452f40c9fec5fafec66c383749c4a6f8e4aacbc43190e33c2e2cae1d3ad1ef",
};

describe("ButonulConversatiei (plicul 278-A)", () => {
  it("b1 · etichetele: oprit/pornit, rândul mereu cu „Voce generată de AI”, starea", () => {
    const { rerender } = render(<ButonulConversatiei activ={false} onComuta={() => {}} />);
    let b = screen.getByRole("button");
    expect(b.getAttribute("aria-label")).toBe(TEXTE_VOCE.porneste);
    expect(b.getAttribute("title")).toBe(TEXTE_VOCE.porneste);
    expect(b.getAttribute("aria-pressed")).toBe("false");
    rerender(<ButonulConversatiei activ onComuta={() => {}} />);
    b = screen.getByRole("button");
    expect(b.getAttribute("aria-label")).toBe(TEXTE_VOCE.opreste);
    expect(b.getAttribute("aria-pressed")).toBe("true");
    cleanup();
    const r = render(<RandulVocii vorbeste={false} eroare={null} />);
    expect(screen.getByText(TEXTE_VOCE.eticheta)).toBeTruthy();
    expect(screen.getByRole("status").textContent).toBe("");
    r.rerender(<RandulVocii vorbeste eroare={null} />);
    expect(screen.getByRole("status").textContent).toBe(TEXTE_VOCE.vorbeste);
    r.rerender(<RandulVocii vorbeste={false} eroare={TEXTE_VOCE.nuMerge} />);
    expect(screen.getByRole("status").textContent).toBe(TEXTE_VOCE.nuMerge);
    expect(screen.getByText(TEXTE_VOCE.eticheta)).toBeTruthy();
  });

  it("b2 · textele: exact 5 chei, fiecare cu amprenta aprobată", () => {
    expect(Object.keys(TEXTE_VOCE).sort()).toEqual(Object.keys(AMPRENTE).sort());
    for (const [cheie, text] of Object.entries(TEXTE_VOCE)) {
      expect(createHash("sha256").update(text, "utf8").digest("hex"), cheie).toBe(AMPRENTE[cheie]);
    }
  });
});
