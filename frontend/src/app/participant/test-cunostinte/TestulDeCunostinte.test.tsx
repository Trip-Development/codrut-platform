import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

// Plicul 282-A: ecranul testului — o întrebare pe ecran, bifele, trimiterea (§A4.6).
const api = vi.hoisted(() => ({ getTestulMeu: vi.fn(), getIntrebarile: vi.fn(), trimiteTestul: vi.fn() }));
vi.mock("@/api/test-cunostinte", async (orig) => ({ ...(await orig<object>()), ...api }));

const HREF = "/participant/test-cunostinte?project=p1";
const CHEIE = "test-cunostinte:p1:inainte";

function intrebari(n: number, trei: number[] = []) {
  return Array.from({ length: n }, (_, i) => ({
    nr: i + 1,
    text: `Întrebarea inventată ${i + 1}?`,
    variante: ["a", "b", "c", "d"].slice(0, trei.includes(i + 1) ? 3 : 4)
      .map((l) => ({ litera: l, text: `Varianta ${l} la ${i + 1}` })),
  }));
}

function stare(celMultBife: number, n = 3) {
  return { test: { titlu: "T", n, celMultBife }, deschis: { moment: "inainte",
    seInchideLaLocal: "2027-01-12T09:00" }, trimis: [], urmatorul: null, scoruri: [],
    corecturaDeLaLocal: "2027-01-19T23:59", corecturaDeschisa: false };
}

async function randeaza({ bife = 2, n = 3, trei = [] as number[] } = {}) {
  api.getTestulMeu.mockResolvedValue(stare(bife, n));
  api.getIntrebarile.mockResolvedValue({ moment: "inainte", celMultBife: bife, intrebari: intrebari(n, trei) });
  const { TestulDeCunostinte } = await import("./TestulDeCunostinte");
  return render(<TestulDeCunostinte projectId="p1" testHref={HREF} />);
}

const bifa = (litera: string, nr = 1) => screen.getByLabelText(`Varianta ${litera} la ${nr}`) as HTMLInputElement;
const mai = () => screen.getByRole("button", { name: "Mai departe" }) as HTMLButtonElement;

beforeEach(() => {
  Object.values(api).forEach((f) => f.mockReset());
  sessionStorage.clear();
});
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("TestulDeCunostinte", () => {
  it("o întrebare pe ecran, TO18 și TO16 la setul nou", async () => {
    await randeaza();
    expect(await screen.findByText("Întrebarea 1 din 3")).toBeTruthy();
    expect(screen.getByText("Pot fi corecte una sau două variante. Bifează-le pe toate cele corecte.")).toBeTruthy();
    expect(screen.getByText("Întrebarea inventată 1?")).toBeTruthy();
    expect(screen.queryByText("Întrebarea inventată 2?")).toBeNull();
    expect(screen.getByText("Testul de la început")).toBeTruthy();
  });

  it("TO17 la testele vechi și 3 variante unde sunt 3", async () => {
    await randeaza({ bife: 1, trei: [1] });
    expect(await screen.findByText("O singură variantă e corectă.")).toBeTruthy();
    expect(screen.getAllByRole("checkbox")).toHaveLength(3);
  });

  it("„Mai departe” stins până la prima bifă; a treia bifă nu se pune și apare TO19", async () => {
    await randeaza();
    await screen.findByText("Întrebarea 1 din 3");
    expect(mai().disabled).toBe(true);
    fireEvent.click(bifa("a"));
    expect(mai().disabled).toBe(false);
    fireEvent.click(bifa("b"));
    fireEvent.click(bifa("c"));
    expect(bifa("c").checked).toBe(false);
    expect(screen.getByText("Poți bifa cel mult două variante.")).toBeTruthy();
    expect(bifa("a").checked && bifa("b").checked).toBe(true);
  });

  it("la testele vechi a doua bifă o înlocuiește pe prima", async () => {
    await randeaza({ bife: 1 });
    await screen.findByText("Întrebarea 1 din 3");
    fireEvent.click(bifa("a"));
    fireEvent.click(bifa("c"));
    expect(bifa("a").checked).toBe(false);
    expect(bifa("c").checked).toBe(true);
  });

  it("„Înapoi” păstrează bifele; ultimul ecran TO22 + TO23; trimiterea cere POST cu literele în ordine", async () => {
    api.trimiteTestul.mockResolvedValue({ ...stare(2), trimis: ["inainte"] });
    await randeaza();
    await screen.findByText("Întrebarea 1 din 3");
    fireEvent.click(bifa("d"));
    fireEvent.click(bifa("b"));
    fireEvent.click(mai());
    fireEvent.click(bifa("a", 2));
    fireEvent.click(screen.getByRole("button", { name: "Înapoi" }));
    expect(bifa("d").checked && bifa("b").checked).toBe(true);
    fireEvent.click(mai());
    fireEvent.click(mai());
    fireEvent.click(bifa("c", 3));
    fireEvent.click(mai());
    expect(screen.getByText("Ai răspuns la toate cele 3 întrebări. După ce trimiți, nu mai poți schimba răspunsurile.")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Trimite testul" }));
    expect(await screen.findByText("Mulțumim! Testul a fost trimis.")).toBeTruthy();
    expect(api.trimiteTestul).toHaveBeenCalledWith("p1", "inainte", [
      { nr: 1, litere: ["b", "d"] }, { nr: 2, litere: ["a"] }, { nr: 3, litere: ["c"] },
    ]);
    expect(sessionStorage.getItem(CHEIE)).toBeNull();
    expect(await screen.findByText("Ai trimis testul de la început.")).toBeTruthy();
  });

  it("testul închis între timp: TO25, bifele rămân", async () => {
    const { EroareTest } = await import("@/api/test-cunostinte");
    api.trimiteTestul.mockRejectedValue(new EroareTest("knowledge_test_closed", "x"));
    await randeaza({ n: 1 });
    await screen.findByText("Întrebarea 1 din 1");
    fireEvent.click(bifa("a"));
    fireEvent.click(mai());
    fireEvent.click(screen.getByRole("button", { name: "Trimite testul" }));
    expect(await screen.findByText("Testul s-a închis între timp. Răspunsurile nu s-au trimis.")).toBeTruthy();
    expect(JSON.parse(sessionStorage.getItem(CHEIE) ?? "{}")).toEqual({ "1": ["a"] });
  });

  it("altă eroare: TO26, bifele rămân și se poate trimite iar", async () => {
    api.trimiteTestul.mockRejectedValueOnce(new Error("rețea")).mockResolvedValueOnce({ ...stare(2, 1), trimis: ["inainte"] });
    await randeaza({ n: 1 });
    await screen.findByText("Întrebarea 1 din 1");
    fireEvent.click(bifa("a"));
    fireEvent.click(mai());
    fireEvent.click(screen.getByRole("button", { name: "Trimite testul" }));
    expect(await screen.findByText("Nu am putut trimite testul. Încearcă din nou.")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Trimite testul" }));
    expect(await screen.findByText("Mulțumim! Testul a fost trimis.")).toBeTruthy();
    expect(api.trimiteTestul).toHaveBeenCalledTimes(2);
  });

  it("bifele din sessionStorage se reîncarcă după remontare", async () => {
    sessionStorage.setItem(CHEIE, JSON.stringify({ "1": ["c"] }));
    await randeaza();
    await screen.findByText("Întrebarea 1 din 3");
    expect(bifa("c").checked).toBe(true);
    expect(mai().disabled).toBe(false);
  });

  it("un sessionStorage care aruncă eroare nu oprește ecranul", async () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => { throw new Error("blocat"); });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => { throw new Error("blocat"); });
    await randeaza();
    await screen.findByText("Întrebarea 1 din 3");
    fireEvent.click(bifa("a"));
    expect(bifa("a").checked).toBe(true);
  });

  it("niciun test deschis: TO27", async () => {
    const { EroareTest } = await import("@/api/test-cunostinte");
    api.getTestulMeu.mockResolvedValue({ ...stare(2), deschis: null });
    api.getIntrebarile.mockRejectedValue(new EroareTest("knowledge_test_closed", "x"));
    const { TestulDeCunostinte } = await import("./TestulDeCunostinte");
    render(<TestulDeCunostinte projectId="p1" testHref={HREF} />);
    expect(await screen.findByText("Acum nu ai niciun test deschis.")).toBeTruthy();
  });

  it("cât se încarcă: TO28", async () => {
    api.getTestulMeu.mockReturnValue(new Promise(() => {}));
    api.getIntrebarile.mockReturnValue(new Promise(() => {}));
    const { TestulDeCunostinte } = await import("./TestulDeCunostinte");
    render(<TestulDeCunostinte projectId="p1" testHref={HREF} />);
    expect(screen.getByText("Se încarcă testul…")).toBeTruthy();
  });
});
