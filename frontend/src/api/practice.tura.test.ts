import { beforeEach, describe, expect, it, vi } from "vitest";

// Plicul 320: cheia unei ture, trimisă pe ruta treptată ca antet. `apiFetch` e fals. Texte inventate.
const http = vi.hoisted(() => ({ apiFetch: vi.fn() }));
vi.mock("./http", () => http);
vi.mock("./runtime", () => ({ getApiBaseUrl: () => "http://test.local/api" }));

const REPLICA = (id: string, rol: "participant" | "actor", text: string, ordinal: number) => ({
  id,
  session_id: "s-1",
  ordinal,
  role: rol,
  text,
  created_at: "2026-12-21T10:00:00Z",
  expires_at: "2027-01-20T10:00:00Z",
  evaluare_vine: false,
  voce: [],
});
const SALVATA = {
  participant_turn: REPLICA("om-2", "participant", "Vreau raportul vineri.", 2),
  actor_turn: REPLICA("cody-3", "actor", "Mara: „Vineri e greu, dar încerc.”", 3),
  session_state: "open" as const,
};
const CHEIE = "0f8b2c1e-3d4a-4b5c-8d6e-7f8091a2b3c4";

beforeEach(() => {
  http.apiFetch.mockReset();
  http.apiFetch.mockResolvedValue({
    ok: true,
    status: 200,
    headers: new Headers({ "content-type": "application/json" }),
    body: null,
    json: async () => SALVATA,
  } as unknown as Response);
});

const antetele = (apel: number) => (http.apiFetch.mock.calls[apel][1] as RequestInit).headers as Record<string, string>;

describe("submitPracticeTurnTreptat, cu cheia turei (plicul 320)", () => {
  it("k1 · cu cheie: antetul X-Cody-Tura; fără cheie: cererea de dinainte", async () => {
    const { submitPracticeTurnTreptat } = await import("./practice");
    await submitPracticeTurnTreptat("s-1", "x", vi.fn(), CHEIE);
    await submitPracticeTurnTreptat("s-1", "x", vi.fn());
    const deBaza = { "Content-Type": "application/json", Accept: "text/event-stream" };
    expect(antetele(0)).toEqual({ ...deBaza, "X-Cody-Tura": CHEIE });
    expect(antetele(1)).toEqual(deBaza);
  });

  it("k2 · tura găsită pe server vine ca JSON: rezultatul e cel salvat, laBucata nechemat", async () => {
    const { submitPracticeTurnTreptat, mapTurnSubmit } = await import("./practice");
    const laBucata = vi.fn();
    const rez = await submitPracticeTurnTreptat("s-1", "x", laBucata, CHEIE);
    expect(rez).toEqual(mapTurnSubmit(SALVATA));
    expect(laBucata).not.toHaveBeenCalled();
  });
});
