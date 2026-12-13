import { readFileSync } from "node:fs";
import path from "node:path";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as texte from "./texte";
import { TEXTE } from "./texte";

// Plicul 286, §5.2: întrebarea cu rolul (Andrei, 25 nov 14:35, [replica-zilei-texte-ecran]).
// API-ul e prefăcut: niciun apel real. Pentru f5 se ia modulul adevărat, peste `apiFetch` prefăcut.
const api = vi.hoisted(() => ({ getReplicaZilei: vi.fn(), trimiteReplicaZilei: vi.fn() }));
const http = vi.hoisted(() => ({ apiFetch: vi.fn() }));
vi.mock("@/api/replicaZilei", () => api);
vi.mock("@/api/http", () => http);
vi.mock("@/api/runtime", () => ({ getApiBaseUrl: () => "http://test.local/api" }));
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

// Blocul de mai jos e scris de .audit/cody-plic286/j0_intrebarea_286.py din J0 (nu se tastează).
const J0_286 = {
  INTREBAREA: "Ce îi spui <rolului>? Scrie replica ta, cu cuvintele pe care le-ai folosi.",
  PREFIX: "Ce îi spui ",
  SUFIX: "? Scrie replica ta, cu cuvintele pe care le-ai folosi.",
} as const;
// sfârșitul blocului generat

const TITLU = "Să spun „nu” unei sarcini în plus, fără să mă scuz.";
const SITUATIE = { id: "s-1", text: "Un coleg îți cere ceva.", obiectivNr: 9, obiectivTitlu: TITLU };
function stare(situatie: Record<string, unknown>) {
  return { situatie, motiv: null, dinObiectivulMeu: true, azi: null, serie: 0 };
}
async function randeaza() {
  const { ReplicaZilei } = await import("./ReplicaZilei");
  return render(<ReplicaZilei projectId="proiect-1" exerseazaHref="/participant/practice?project=proiect-1" />);
}
// funcția nouă se ia prin modul, ca roșul pe bază să fie al testului, nu al importului
const cuRol = (r: string): string =>
  (texte as unknown as { T12_CU_ROL: (r: string) => string }).T12_CU_ROL(r);
const raspuns = (corp: unknown) => ({ ok: true, json: async () => corp }) as Response;
const CONTRACT = (extra: Record<string, unknown>) => ({
  situatie: { id: "s-1", text: "Un coleg îți cere ceva.", obiectiv_nr: 9, obiectiv_titlu: "T", ...extra },
  motiv: null,
  din_obiectivul_meu: true,
  azi: null,
  serie: 0,
});

beforeEach(() => {
  api.getReplicaZilei.mockReset();
  api.trimiteReplicaZilei.mockReset();
  http.apiFetch.mockReset();
});
afterEach(cleanup);

describe("întrebarea cu rolul — plicul 286", () => {
  it("f1. T12_CU_ROL = întrebarea aprobată, cu <rolului> înlocuit", () => {
    expect(cuRol("șefului")).toBe(J0_286.INTREBAREA.replace("<rolului>", "șefului"));
    expect(cuRol("șefului")).toBe(`${J0_286.PREFIX}șefului${J0_286.SUFIX}`);
  });

  it("f2. TEXTE.T12 rămâne neschimbat", () => {
    expect(TEXTE.T12).toBe("Ce îi spui? Scrie replica ta, cu cuvintele pe care le-ai folosi.");
  });

  it("f3. situația cu rol: eticheta casetei numește omul", async () => {
    api.getReplicaZilei.mockResolvedValue(stare({ ...SITUATIE, rolDativ: "colegului de la alt departament" }));
    await randeaza();
    expect(
      await screen.findByLabelText(
        "Ce îi spui colegului de la alt departament? Scrie replica ta, cu cuvintele pe care le-ai folosi.",
      ),
    ).toBeTruthy();
  });

  it("f4. situația fără rol: eticheta rămâne TEXTE.T12", async () => {
    api.getReplicaZilei.mockResolvedValue(stare(SITUATIE));
    await randeaza();
    expect(await screen.findByLabelText(TEXTE.T12)).toBeTruthy();
  });

  it("f5. contractul: rol_dativ → rolDativ; fără el, undefined", async () => {
    const real = await vi.importActual<typeof import("@/api/replicaZilei")>("@/api/replicaZilei");
    http.apiFetch.mockResolvedValueOnce(raspuns(CONTRACT({ rol_dativ: "șefului" })));
    const cu = (await real.getReplicaZilei("p")).situatie as Record<string, unknown> | null;
    expect(cu?.rolDativ).toBe("șefului");
    http.apiFetch.mockResolvedValueOnce(raspuns(CONTRACT({})));
    const fara = (await real.getReplicaZilei("p")).situatie as Record<string, unknown> | null;
    expect(fara?.rolDativ).toBeUndefined();
  });

  it("f6. textul întrebării stă numai în texte.ts", () => {
    const radacina = path.resolve(__dirname, "../../..");
    for (const f of ["app/participant/replica-zilei/ReplicaZilei.tsx", "api/replicaZilei.ts"]) {
      const sursa = readFileSync(path.join(radacina, f), "utf8");
      expect(sursa.includes(J0_286.PREFIX.trim())).toBe(false);
      expect(sursa.includes(J0_286.SUFIX)).toBe(false);
    }
  });
});
