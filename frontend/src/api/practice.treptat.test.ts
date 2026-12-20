import { beforeEach, describe, expect, it, vi } from "vitest";

// Plicul 313: textul care apare treptat, partea de ecran — citirea răspunsului pe bucăți (SSE).
// `apiFetch` e fals; corpul e un `ReadableStream` construit aici. Texte inventate.
const http = vi.hoisted(() => ({ apiFetch: vi.fn() }));
vi.mock("./http", () => http);
vi.mock("./runtime", () => ({ getApiBaseUrl: () => "http://test.local/api" }));

const REPLICA = (id: string, rol: "participant" | "actor", text: string, ordinal: number) => ({
  id,
  session_id: "s-1",
  ordinal,
  role: rol,
  text,
  created_at: "2026-12-20T10:00:00Z",
  expires_at: "2027-01-19T10:00:00Z",
  evaluare_vine: rol === "actor",
  voce: rol === "actor" ? ["personaj"] : [],
});
const GATA = {
  participant_turn: REPLICA("om-2", "participant", "Vreau raportul vineri.", 2),
  actor_turn: REPLICA("cody-3", "actor", "Mara: „Vineri e greu, dar încerc.”", 3),
  session_state: "open" as const,
};

const enc = new TextEncoder();

function flux(bucati: (string | Uint8Array)[]) {
  return new ReadableStream<Uint8Array>({
    start(c) {
      for (const b of bucati) c.enqueue(typeof b === "string" ? enc.encode(b) : b);
      c.close();
    },
  });
}

function raspunsSse(bucati: (string | Uint8Array)[]) {
  return {
    ok: true,
    status: 200,
    headers: new Headers({ "content-type": "text/event-stream; charset=utf-8" }),
    body: flux(bucati),
    json: async () => {
      throw new Error("nu e JSON");
    },
  } as unknown as Response;
}

function raspunsJson(corp: unknown, status = 200) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: new Headers({ "content-type": "application/json" }),
    body: null,
    json: async () => corp,
  } as unknown as Response;
}

const ev = (nume: string, date: unknown) =>
  `event: ${nume}\ndata: ${typeof date === "string" ? date : JSON.stringify(date)}\n\n`;

beforeEach(() => {
  http.apiFetch.mockReset();
});

describe("submitPracticeTurnTreptat (plicul 313)", () => {
  it("a1 · trei bucăți și `gata`: laBucata de 3 ori, în ordine; rezultatul = maparea lui `gata`", async () => {
    const { submitPracticeTurnTreptat, mapTurnSubmit } = await import("./practice");
    http.apiFetch.mockResolvedValue(
      raspunsSse([
        ev("bucata", { t: "Mara: " }),
        ev("bucata", { t: "„Vineri e greu, " }),
        ev("bucata", { t: "dar încerc.”" }),
        ev("gata", JSON.stringify(GATA)),
      ]),
    );
    const primite: string[] = [];
    const rez = await submitPracticeTurnTreptat("s-1", "Vreau raportul vineri.", (t) => primite.push(t));
    expect(primite).toEqual(["Mara: ", "„Vineri e greu, ", "dar încerc.”"]);
    expect(rez).toEqual(mapTurnSubmit(GATA));
    const [url, init] = http.apiFetch.mock.calls[0];
    expect(url).toBe("http://test.local/api/practice/sessions/s-1/turns/treptat");
    expect((init as RequestInit).method).toBe("POST");
    expect((init as RequestInit).body).toBe(JSON.stringify({ text: "Vreau raportul vineri." }));
    expect(((init as RequestInit).headers as Record<string, string>).Accept).toBe("text/event-stream");
  });

  it("a2 · eveniment tăiat în două citiri și „ă” tăiat între octeți: textul ajunge întreg", async () => {
    const { submitPracticeTurnTreptat } = await import("./practice");
    const primul = ev("bucata", { t: "Mă gândesc." });
    const octeti = enc.encode(primul);
    // „ă” = 0xC4 0x83: tăiem între cei doi octeți
    const taietura = octeti.indexOf(0xc4) + 1;
    http.apiFetch.mockResolvedValue(
      raspunsSse([
        octeti.slice(0, taietura),
        octeti.slice(taietura),
        "event: bucata\ndata: {\"t\": \" Bine",
        ".\"}\n\n",
        ev("gata", JSON.stringify(GATA)),
      ]),
    );
    const primite: string[] = [];
    await submitPracticeTurnTreptat("s-1", "x", (t) => primite.push(t));
    expect(primite).toEqual(["Mă gândesc.", " Bine."]);
  });

  it("a3 · răspuns JSON (fără bucăți): același rezultat ca `submitPracticeTurn`; laBucata nechemat", async () => {
    const { submitPracticeTurnTreptat, submitPracticeTurn } = await import("./practice");
    http.apiFetch.mockResolvedValue(raspunsJson(GATA));
    const laBucata = vi.fn();
    const nou = await submitPracticeTurnTreptat("s-1", "x", laBucata);
    http.apiFetch.mockResolvedValue(raspunsJson(GATA));
    const vechi = await submitPracticeTurn("s-1", "x");
    expect(nou).toEqual(vechi);
    expect(laBucata).not.toHaveBeenCalled();
  });

  it("a4 · `eroare`, corp fără `gata`, 404: erorile de azi; 404 `text_treptat_oprit` → o singură trimitere pe ruta veche", async () => {
    const { submitPracticeTurnTreptat } = await import("./practice");
    const laBucata = vi.fn();
    http.apiFetch.mockResolvedValue(
      raspunsSse([ev("bucata", { t: "Mara: " }), ev("eroare", { error: { code: "vertex_timeout" } })]),
    );
    await expect(submitPracticeTurnTreptat("s-1", "x", laBucata)).rejects.toThrow(
      new Error("Nu am putut trimite mesajul"),
    );
    expect(laBucata).toHaveBeenCalledTimes(1);

    http.apiFetch.mockResolvedValue(raspunsSse([ev("bucata", { t: "Mara: " })]));
    await expect(submitPracticeTurnTreptat("s-1", "x", vi.fn())).rejects.toThrow(
      new Error("Nu am putut trimite mesajul"),
    );

    http.apiFetch.mockResolvedValue(raspunsJson({ detail: "Sesiunea s-a închis" }, 404));
    await expect(submitPracticeTurnTreptat("s-1", "x", vi.fn())).rejects.toThrow(
      new Error("Sesiunea s-a închis"),
    );
    http.apiFetch.mockResolvedValue(raspunsJson({ error: { code: "not_found" } }, 404));
    await expect(submitPracticeTurnTreptat("s-1", "x", vi.fn())).rejects.toThrow(
      new Error("Nu am putut trimite mesajul"),
    );

    // CI-313-1: comutatorul oprit pe server → serverul n-a salvat nimic → o singură trimitere veche.
    http.apiFetch.mockReset();
    http.apiFetch
      .mockResolvedValueOnce(raspunsJson({ error: { code: "text_treptat_oprit", message: "x" } }, 404))
      .mockResolvedValueOnce(raspunsJson(GATA));
    const { mapTurnSubmit } = await import("./practice");
    const rez = await submitPracticeTurnTreptat("s-1", "Vreau raportul vineri.", laBucata);
    expect(rez).toEqual(mapTurnSubmit(GATA));
    expect(http.apiFetch).toHaveBeenCalledTimes(2);
    expect(http.apiFetch.mock.calls[1][0]).toBe("http://test.local/api/practice/sessions/s-1/turns");
    expect((http.apiFetch.mock.calls[1][1] as RequestInit).body).toBe(
      JSON.stringify({ text: "Vreau raportul vineri." }),
    );
  });

  it("a5 · `textTreptat` e adevărat numai la `text_treptat: true`; lipsă → false", async () => {
    const { startPracticeSession, getConversatiaNeincheiata } = await import("./practice");
    const SESIUNE = {
      id: "s-1",
      participant_profile_id: "pp-1",
      program_settings_id: "ps-1",
      scenario_id: null,
      kind: "roleplay",
      state: "open",
      turn_count: 1,
      started_at: "2026-12-20T10:00:00Z",
      first_turn: null,
    };
    http.apiFetch.mockResolvedValue(raspunsJson({ ...SESIUNE, text_treptat: true }));
    expect((await startPracticeSession({ projectId: "p", kind: "roleplay" })).textTreptat).toBe(true);
    http.apiFetch.mockResolvedValue(raspunsJson(SESIUNE));
    expect((await startPracticeSession({ projectId: "p", kind: "roleplay" })).textTreptat).toBe(false);
    http.apiFetch.mockResolvedValue(raspunsJson({ ...SESIUNE, text_treptat: "da" }));
    expect((await startPracticeSession({ projectId: "p", kind: "roleplay" })).textTreptat).toBe(false);

    http.apiFetch.mockResolvedValue(raspunsJson({ session: { ...SESIUNE, text_treptat: true }, turns: [] }));
    expect((await getConversatiaNeincheiata("p"))?.session.textTreptat).toBe(true);
    http.apiFetch.mockResolvedValue(raspunsJson({ session: SESIUNE, turns: [] }));
    expect((await getConversatiaNeincheiata("p"))?.session.textTreptat).toBe(false);
  });
});
