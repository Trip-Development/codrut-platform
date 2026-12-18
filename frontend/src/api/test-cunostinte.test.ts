import { beforeEach, describe, expect, it, vi } from "vitest";

// Plicul 282-A: cererile testului de cunoștințe; corpul trimis e în forma serverului (CI-282-8 b).
const http = vi.hoisted(() => ({ apiFetch: vi.fn() }));
vi.mock("./http", () => http);
vi.mock("./runtime", () => ({ getApiBaseUrl: () => "http://test.local/api" }));

function raspuns(corp: unknown, ok = true) {
  return { ok, json: async () => corp } as Response;
}
const BAZA = "http://test.local/api/practice/projects/p/test-cunostinte";
const STARE = { test: { titlu: "T", n: 20, cel_mult_bife: 2 }, deschis: { moment: "inainte",
  se_inchide_la: "2027-01-12T07:00:00Z", se_inchide_la_local: "2027-01-12T09:00" },
  trimis: [{ moment: "inainte", trimis_la: "2027-01-12T06:00:00Z" }], urmatorul: null,
  scoruri: [], corectura_de_la_local: "2027-01-19T23:59", corectura_deschisa: false };

beforeEach(() => {
  http.apiFetch.mockReset();
});

describe("api/test-cunostinte", () => {
  it("getTestulMeu: GET …/test-cunostinte, în forma ecranului", async () => {
    const { getTestulMeu } = await import("./test-cunostinte");
    http.apiFetch.mockResolvedValue(raspuns(STARE));
    const s = await getTestulMeu("p");
    expect(http.apiFetch).toHaveBeenCalledWith(BAZA);
    expect(s.test).toEqual({ titlu: "T", n: 20, celMultBife: 2 });
    expect(s.deschis).toEqual({ moment: "inainte", seInchideLaLocal: "2027-01-12T09:00" });
    expect(s.trimis).toEqual(["inainte"]);
    expect(s.corecturaDeLaLocal).toBe("2027-01-19T23:59");
  });

  it("getIntrebarile și getCorectura: GET …/intrebari și …/corectura", async () => {
    const { getIntrebarile, getCorectura } = await import("./test-cunostinte");
    http.apiFetch.mockResolvedValue(raspuns({ moment: "dupa", cel_mult_bife: 1, intrebari: [] }));
    expect((await getIntrebarile("p")).celMultBife).toBe(1);
    expect(http.apiFetch).toHaveBeenCalledWith(`${BAZA}/intrebari`);
    http.apiFetch.mockResolvedValue(raspuns({ intrebari: [] }));
    await getCorectura("p");
    expect(http.apiFetch).toHaveBeenCalledWith(`${BAZA}/corectura`);
  });

  it("trimiteTestul: POST cu moment și răspunsuri", async () => {
    const { trimiteTestul } = await import("./test-cunostinte");
    http.apiFetch.mockResolvedValue(raspuns(STARE));
    await trimiteTestul("p", "inainte", [{ nr: 1, litere: ["b", "d"] }]);
    const [url, init] = http.apiFetch.mock.calls[0];
    expect(url).toBe(BAZA);
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body)).toEqual({ moment: "inainte", raspunsuri: [{ nr: 1, litere: ["b", "d"] }] });
  });

  it("o eroare a serverului își păstrează codul", async () => {
    const { trimiteTestul, EroareTest } = await import("./test-cunostinte");
    http.apiFetch.mockResolvedValue(raspuns({ error: { code: "knowledge_test_closed", message: "m" } }, false));
    const e = await trimiteTestul("p", "inainte", []).catch((x) => x);
    expect(e).toBeInstanceOf(EroareTest);
    expect(e.cod).toBe("knowledge_test_closed");
  });

  it("setările: GET și PUT …/setari, corpul în forma serverului", async () => {
    const { getSetarileTestului, salveazaSetarileTestului } = await import("./test-cunostinte");
    const corp = { curs: "c", curs_nume: "C", cursuri: [], teste: [], test_id: null, test_folosit: null,
      data: null, ora: null, zile: 1, sase_saptamani: false, are_raspunsuri: false, sase_blocat: false,
      ferestre: [{ moment: "inainte", de_la: null, pana_la: "x", de_la_local: null, pana_la_local: "2027-01-12T09:00" }] };
    http.apiFetch.mockResolvedValue(raspuns(corp));
    const s = await getSetarileTestului("p");
    expect(http.apiFetch).toHaveBeenCalledWith(`${BAZA}/setari`);
    expect(s.ferestre[0]).toEqual({ moment: "inainte", deLaLocal: null, panaLaLocal: "2027-01-12T09:00" });
    await salveazaSetarileTestului("p", { curs: "c", testId: "t2", data: "2027-01-12", ora: "09:00", zile: 2, saseSaptamani: true });
    const [url, init] = http.apiFetch.mock.calls[1];
    expect(url).toBe(`${BAZA}/setari`);
    expect(init.method).toBe("PUT");
    expect(JSON.parse(init.body)).toEqual({ curs: "c", test_id: "t2", data: "2027-01-12", ora: "09:00", zile: 2, sase_saptamani: true });
  });

  it("getRezultateleTestului (282-B): GET …/rezultate cu antetele serverului; null la eroare", async () => {
    const { getRezultateleTestului } = await import("./test-cunostinte");
    http.apiFetch.mockResolvedValue(raspuns({ are_ora: true, test: { titlu: "T", versiune: 2 },
      oameni: [{ participant_profile_id: "a", inainte: { x: 12, n: 20, trimis_la: "z" }, dupa: null, sase_saptamani: null }],
      grup: [{ moment: "dupa", trimis: 2, din: 3, media: 15.5, n: 20 }] }));
    const r = await getRezultateleTestului("p", { headers: { cookie: "c=1" } });
    const [url, init] = http.apiFetch.mock.calls[0];
    expect(url).toBe(`${BAZA}/rezultate`);
    expect(init.headers).toEqual({ cookie: "c=1" });
    expect(r?.oameni[0]).toEqual({ participantProfileId: "a", inainte: { x: 12, n: 20, trimisLa: "z" },
      dupa: null, saseSaptamani: null });
    expect(r?.grup[0].media).toBe(15.5);
    http.apiFetch.mockResolvedValue(raspuns({}, false));
    expect(await getRezultateleTestului("p")).toBeNull();
    http.apiFetch.mockRejectedValue(new Error("rețea"));
    expect(await getRezultateleTestului("p")).toBeNull();
  });
});
