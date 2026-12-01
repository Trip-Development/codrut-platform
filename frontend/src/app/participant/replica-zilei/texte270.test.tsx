import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as texte from "./texte";
import { TEXTE } from "./texte";

// Plicul 270, §6.3: textele ecranului aprobate de Andrei (25 nov 14:35, [replica-zilei-texte-ecran];
// T11 = [replica-zilei-cartonas] „DA”, 1 dec). API-ul e prefăcut: niciun apel real.
const api = vi.hoisted(() => ({ getReplicaZilei: vi.fn(), trimiteReplicaZilei: vi.fn() }));
vi.mock("@/api/replicaZilei", () => api);
vi.mock("@/hooks/useVoiceToText", () => ({
  useVoiceToText: () => ({
    isListening: false,
    isTranscribing: false,
    transcript: "",
    error: null,
    startListening: vi.fn(),
    stopListening: vi.fn(),
    resetTranscript: vi.fn(),
  }),
}));

// Blocul de mai jos e scris de .audit/cody-plic270/regenereaza_j0.py din J0 (nu se tastează).
const J0_270 = {
  T3: "O situație de la birou, o singură replică. Scrii exact ce i-ai spune omului din situație, iar Cody îți arată cum o poți spune mai bine.",
  PREFIX_T10: "Exersezi ce ți-ai ales la training: ",
  PREFIX_T11: "Exersezi o temă din training: ",
  T12: "Ce îi spui? Scrie replica ta, cu cuvintele pe care le-ai folosi.",
} as const;
// sfârșitul blocului generat

const TITLU = "Să spun „nu” unei sarcini în plus, fără să mă scuz.";
const IN_PROPOZITIE = "să spun „nu” unei sarcini în plus, fără să mă scuz";
const SITUATIE = { id: "s-1", text: "cineva îți cere să rămâi peste program.", obiectivNr: 2, obiectivTitlu: TITLU };
function stare(extra: Record<string, unknown> = {}) {
  return { situatie: SITUATIE, motiv: null, dinObiectivulMeu: true, azi: null, serie: 0, ...extra };
}
async function randeaza() {
  const { ReplicaZilei } = await import("./ReplicaZilei");
  return render(<ReplicaZilei projectId="proiect-1" exerseazaHref="/participant/practice?project=proiect-1" />);
}
// funcția nouă se ia prin modul, ca roșul pe bază să fie al testului, nu al importului
const inPropozitie = (t: string): string =>
  (texte as unknown as { obiectivInPropozitie: (t: string) => string }).obiectivInPropozitie(t);

beforeEach(() => {
  api.getReplicaZilei.mockReset();
  api.trimiteReplicaZilei.mockReset();
});
afterEach(cleanup);

describe("textele ecranului — plicul 270", () => {
  it("f1. obiectivInPropozitie: literă mică, fără punctul final, sigla neatinsă", () => {
    expect(inPropozitie(TITLU)).toBe(IN_PROPOZITIE);
    expect(inPropozitie("HR cere un raport.")).toBe("HR cere un raport");
    expect(inPropozitie("")).toBe("");
    expect(inPropozitie("Șeful îți cere ceva.")).toBe("șeful îți cere ceva");
    expect(inPropozitie("Spune nu fără vină")).toBe("spune nu fără vină");
    expect(inPropozitie("Gata..")).toBe("gata.");
  });

  it("f2. T3, T10, T11, T12 literă cu literă din J0", () => {
    expect(TEXTE.T3).toBe(J0_270.T3);
    expect(TEXTE.T10(TITLU)).toBe(`${J0_270.PREFIX_T10}${IN_PROPOZITIE}.`);
    expect(TEXTE.T11(TITLU)).toBe(`${J0_270.PREFIX_T11}${IN_PROPOZITIE}.`);
    expect(TEXTE.T11(TITLU).endsWith("scuz.")).toBe(true);
    expect(TEXTE.T11(TITLU).endsWith("..")).toBe(false);
    expect(TEXTE.T12).toBe(J0_270.T12);
  });

  it("f3. omul și-a ales obiectivul: T10 cu titlul, caseta cu eticheta T12", async () => {
    api.getReplicaZilei.mockResolvedValue(stare());
    await randeaza();
    await screen.findByText(TEXTE.T10(TITLU));
    expect(screen.getByText(`${J0_270.PREFIX_T10}${IN_PROPOZITIE}.`)).toBeTruthy();
    expect(screen.queryByText(/Din obiectivul tău/)).toBeNull();
    expect(screen.getByLabelText(J0_270.T12)).toBeTruthy();
  });

  it("f4. omul nu și-a ales obiectivul: T11", async () => {
    api.getReplicaZilei.mockResolvedValue(stare({ dinObiectivulMeu: false }));
    await randeaza();
    await screen.findByText(`${J0_270.PREFIX_T11}${IN_PROPOZITIE}.`);
    expect(screen.queryByText(/Din trainingul tău/)).toBeNull();
    expect(screen.queryByText(TEXTE.T10(TITLU))).toBeNull();
  });
});
