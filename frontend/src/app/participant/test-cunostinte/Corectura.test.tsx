import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

// Plicul 282-A: pagina cu răspunsurile corecte (§A4.6).
const api = vi.hoisted(() => ({ getCorectura: vi.fn(), getTestulMeu: vi.fn() }));
vi.mock("@/api/test-cunostinte", async (orig) => ({ ...(await orig<object>()), ...api }));

const CORECTURA = {
  intrebari: [
    { nr: 1, text: "Întrebarea inventată 1?", explicatie: "Explicația inventată 1.", bifate: "a",
      variante: [{ litera: "a", text: "Va", corecta: false }, { litera: "b", text: "Vb", corecta: true },
        { litera: "c", text: "Vc", corecta: false }] },
    { nr: 2, text: "Întrebarea inventată 2?", explicatie: null, bifate: "bd",
      variante: [{ litera: "a", text: "Wa", corecta: false }, { litera: "b", text: "Wb", corecta: true },
        { litera: "c", text: "Wc", corecta: false }, { litera: "d", text: "Wd", corecta: true }] },
  ],
};

beforeEach(() => {
  api.getCorectura.mockReset();
  api.getTestulMeu.mockReset();
});
afterEach(() => cleanup());

async function randeaza() {
  const { Corectura } = await import("./Corectura");
  return render(<Corectura projectId="p1" />);
}

describe("Corectura", () => {
  it("TO29, TO30 lângă variantele corecte, TO31 lângă cele bifate, explicația când există", async () => {
    api.getCorectura.mockResolvedValue(CORECTURA);
    await randeaza();
    expect(await screen.findByText("Răspunsurile corecte")).toBeTruthy();
    const q1 = screen.getByTestId("corectura-1");
    expect(within(within(q1).getByTestId("varianta-b")).getByText("Corect")).toBeTruthy();
    expect(within(within(q1).getByTestId("varianta-a")).getByText("Ai bifat")).toBeTruthy();
    expect(within(within(q1).getByTestId("varianta-a")).queryByText("Corect")).toBeNull();
    expect(within(q1).getByText("Explicația inventată 1.")).toBeTruthy();
    const q2 = screen.getByTestId("corectura-2");
    expect(within(q2).getAllByText("Corect")).toHaveLength(2);
    expect(within(q2).getAllByText("Ai bifat")).toHaveLength(2);
  });

  it("înainte de vreme: TO13", async () => {
    const { EroareTest } = await import("@/api/test-cunostinte");
    api.getCorectura.mockRejectedValue(new EroareTest("knowledge_test_answers_not_yet", "x"));
    api.getTestulMeu.mockResolvedValue({ test: { titlu: "T", n: 20, celMultBife: 2 }, deschis: null,
      trimis: [], urmatorul: null, scoruri: [], corecturaDeLaLocal: "2027-01-19T23:59",
      corecturaDeschisa: false });
    await randeaza();
    expect(await screen.findByText("Răspunsurile corecte le poți vedea după 19 ianuarie.")).toBeTruthy();
  });

  it("altă eroare: TO32", async () => {
    api.getCorectura.mockRejectedValue(new Error("rețea"));
    await randeaza();
    expect(await screen.findByText("Nu am putut încărca testul. Încearcă din nou mai târziu.")).toBeTruthy();
  });
});
