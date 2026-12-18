import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

// Plicul 282-A: cartonașul testului de pe Exersează, în fiecare stare (§A4.6).
const api = vi.hoisted(() => ({ getTestulMeu: vi.fn() }));
vi.mock("@/api/test-cunostinte", async (orig) => ({ ...(await orig<object>()), ...api }));

const HREF = "/participant/test-cunostinte?project=p1";
const TEST = { titlu: "Test inventat", n: 20, celMultBife: 2 };
const GOL = { test: TEST, deschis: null, trimis: [], urmatorul: null, scoruri: [],
  corecturaDeLaLocal: "2027-01-19T23:59", corecturaDeschisa: false };

async function randeaza(stare: object) {
  api.getTestulMeu.mockResolvedValue(stare);
  const { CartonasulTestului } = await import("./CartonasulTestului");
  return render(<CartonasulTestului projectId="p1" testHref={HREF} />);
}

beforeEach(() => {
  api.getTestulMeu.mockReset();
});
afterEach(() => cleanup());

describe("CartonasulTestului", () => {
  it("fără test nu randează nimic", async () => {
    const { container } = await randeaza({ ...GOL, test: null, corecturaDeLaLocal: null });
    await new Promise((r) => setTimeout(r, 0));
    expect(container.textContent).toBe("");
  });

  it("fără oră (nimic deschis, nimic de spus) nu randează nimic", async () => {
    const { container } = await randeaza({ ...GOL, corecturaDeLaLocal: null });
    await new Promise((r) => setTimeout(r, 0));
    expect(container.textContent).toBe("");
  });

  it("o eroare nu strică pagina", async () => {
    api.getTestulMeu.mockRejectedValue(new Error("x"));
    const { CartonasulTestului } = await import("./CartonasulTestului");
    const { container } = render(<CartonasulTestului projectId="p1" testHref={HREF} />);
    await new Promise((r) => setTimeout(r, 0));
    expect(api.getTestulMeu).toHaveBeenCalledTimes(1);
    expect(container.textContent).toBe("");
  });

  it("„înainte” deschis: TO1, TO4, TO5 și TO6 cu legătura", async () => {
    await randeaza({ ...GOL, deschis: { moment: "inainte", seInchideLaLocal: "2027-01-12T09:00" },
      urmatorul: null });
    expect(await screen.findByText("Testul de la început")).toBeTruthy();
    expect(screen.getByText("20 întrebări din curs, cam 10 minute. Merge și pe telefon.")).toBeTruthy();
    expect(screen.getByText("Se închide pe 12 ianuarie, la 09:00.")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Începe testul" }).getAttribute("href")).toBe(HREF);
  });

  it("trimis „înainte”: TO7 și TO8, fără niciun scor", async () => {
    await randeaza({ ...GOL, trimis: ["inainte"], deschis: { moment: "inainte",
      seInchideLaLocal: "2027-01-12T09:00" }, urmatorul: { moment: "dupa",
      seDeschideLaLocal: "2027-01-12T16:00" } });
    expect(await screen.findByText("Ai trimis testul de la început.")).toBeTruthy();
    expect(screen.getByText("Testul de la final se deschide pe 12 ianuarie, la 16:00.")).toBeTruthy();
    expect(screen.queryByText(/Ai răspuns corect/)).toBeNull();
    expect(screen.queryByRole("link", { name: "Începe testul" })).toBeNull();
  });

  it("„după” deschis: TO2", async () => {
    await randeaza({ ...GOL, trimis: ["inainte"], deschis: { moment: "dupa",
      seInchideLaLocal: "2027-01-19T23:59" } });
    expect(await screen.findByText("Testul de la final")).toBeTruthy();
    expect(screen.getByText("Se închide pe 19 ianuarie, la 23:59.")).toBeTruthy();
  });

  it("după „după”: TO10, TO11, TO13, TO15, fără TO14", async () => {
    await randeaza({ ...GOL, trimis: ["inainte", "dupa"], deschis: { moment: "dupa",
      seInchideLaLocal: "2027-01-19T23:59" },
      scoruri: [{ moment: "inainte", x: 9, n: 20 }, { moment: "dupa", x: 14, n: 20 }] });
    expect(await screen.findByText("Ai răspuns corect la 14 din 20.")).toBeTruthy();
    expect(screen.getByText("La început: 9 din 20.")).toBeTruthy();
    expect(screen.getByText("Răspunsurile corecte le poți vedea după 19 ianuarie.")).toBeTruthy();
    expect(screen.getByText("Scorul îl vedeți doar tu și trainerul. Nu intră în notele de la Cody.")).toBeTruthy();
    expect(screen.queryByText("Vezi răspunsurile corecte")).toBeNull();
  });

  it("după închidere: TO14 cu legătura spre corectură", async () => {
    await randeaza({ ...GOL, trimis: ["inainte", "dupa"], corecturaDeschisa: true,
      scoruri: [{ moment: "inainte", x: 9, n: 20 }, { moment: "dupa", x: 14, n: 20 }] });
    const link = await screen.findByRole("link", { name: "Vezi răspunsurile corecte" });
    expect(link.getAttribute("href")).toBe(`${HREF}&vezi=corectura`);
    expect(screen.queryByText(/le poți vedea după/)).toBeNull();
  });

  it("cu 6 săptămâni: TO9, apoi TO3, apoi TO10 + TO12 + TO11", async () => {
    await randeaza({ ...GOL, trimis: ["inainte", "dupa"], corecturaDeLaLocal: "2027-03-01T23:59",
      urmatorul: { moment: "sase_saptamani", seDeschideLaLocal: "2027-02-23T00:00" },
      scoruri: [{ moment: "inainte", x: 9, n: 20 }, { moment: "dupa", x: 14, n: 20 }] });
    expect(await screen.findByText("Testul de după 6 săptămâni se deschide pe 23 februarie.")).toBeTruthy();
    cleanup();
    await randeaza({ ...GOL, trimis: ["inainte", "dupa"], deschis: { moment: "sase_saptamani",
      seInchideLaLocal: "2027-03-01T23:59" } });
    expect(await screen.findByText("Testul de după 6 săptămâni")).toBeTruthy();
    cleanup();
    await randeaza({ ...GOL, trimis: ["inainte", "dupa", "sase_saptamani"],
      corecturaDeLaLocal: "2027-03-01T23:59",
      scoruri: [{ moment: "inainte", x: 9, n: 20 }, { moment: "dupa", x: 14, n: 20 },
        { moment: "sase_saptamani", x: 16, n: 20 }] });
    expect(await screen.findByText("Ai răspuns corect la 16 din 20.")).toBeTruthy();
    expect(screen.getByText("După training: 14 din 20.")).toBeTruthy();
    expect(screen.getByText("La început: 9 din 20.")).toBeTruthy();
  });
});
