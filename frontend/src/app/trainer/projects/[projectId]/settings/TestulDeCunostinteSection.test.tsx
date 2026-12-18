import { createHash } from "node:crypto";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

// Plicul 282-A: setările testului de cunoștințe, pentru trainer (§A4.6, CI-282-7 c/d).
const api = vi.hoisted(() => ({ getSetarileTestului: vi.fn(), salveazaSetarileTestului: vi.fn() }));
vi.mock("@/api/test-cunostinte", async (orig) => ({ ...(await orig<object>()), ...api }));
const practica = vi.hoisted(() => ({ getPracticeSetup: vi.fn() }));
vi.mock("@/api/practice", () => practica);

const AMPRENTE: Record<string, string> = {
  TS1: "93819da853173887de69cb3185ba389f11c98e3bd1e16abfecc9e4a872d15e5b",
  TS2: "a5bdd6a258f20a64e7043a0c88c3e2bde886580fa82619cf8aafeb567a849398",
  TS3: "41a4b7b6b309c4059f992f1856f2caeb438db78b2cddab1d541df755794550e5",
  TS4: "c7a3314682f828b9ef935287d2ea4cc5824deaa1c5257975875c1d435c07d927",
  TS5: "61462cffde39260b7430d5ce27bc0752ec0ae5bca99a6bdabe298b6d852f5ba6",
  TS6: "e316e058df3f0d0b22df55cec2b9b5ac88365cb9351101176c047f3b5edbbff8",
  TS7: "b5d614de46a2963b74076fa3c1cd73c6ee2f0b2b5c2bea46927f1fff43a9d373",
  TS8: "4d8de6e0b514bc84dae4bbf1a87ee565112141ccf5a5b4c7f63a84b623900828",
  TS9: "c368272fe7233b83da2a97dab4debf0a55cd95cded5e2e1bdc9d8fce22d9c505",
  TS10: "e1c9b35fd927e5737642f69f8f6af1d4ff40d1dcc06469f3bfc27bc7751599ec",
  TS11: "485deed774b851df50e8be765810e1f2ec9a618285939fa3e47ab0645c584933",
  TS12: "6724f5a6a7b7f5f5e2600138b0e83ea35040cc875e81d51ba173654afc4c2903",
  TS13: "8c459756c4ea96268e73beb52722b7c9ee9e5a1ae3e6410ee7faba8978d587cd",
  TS14: "5bdb5f19f8beb69c6068961f3f109570364c19b195b4213f687c0860eb05284d",
  TS15: "2e99d1242864def39f4d5e1f65f221bf94630f94f108a1be541020a33e306ece",
  TS16: "f94781aa99afcc8bf56d9474b909710e168f9da5479d6f96e24f0ad21fbcae42",
  TS17: "c564867552a17016425528650529002055861e0091c75315e2fda2e6618eb5a5",
  TS18: "31737f2b8770856868cea515a80028c899254133fc6ef83c905646c72d527d79",
  TS19: "970002a3965da657a7c32113c7e8f8eda446814a73167321f448414b2ada3279",
  TS20: "44efdb18cb457814e2ca36520eee277a5a49c2500bf63728bf353a845956f397",
  TS21: "a0dc4fd60627f120ace6d013d7b1efb7f86cda467c7e2628846ad600657b523d",
  TS22: "9a0950d91aa977d0f26eff1e99c2f93be2295679f8584a1a0d94ebd37af246f1",
  TB1: "23f1408b98e3d50c77083801bae63b585c514ecacbaf81ab2260e11724c3c90e",
  TB2: "cd05bd2e5f6f08dfdc458b6d1c4f3fbfe3ce7fcda750d961a2e7192fb2a011f0",
  TB3: "396cbd616e17f8aef813dd132c6b699cc007133afcafdb87da16a999fdb3f8da",
  TB4: "953bdb1a9a325ce93d061a73b26966c66981cdc5c9a56bcc6a6b4778d9fceecb",
  TB5: "9dc84cf0cb492feaeb5f3972795ff947f9d06d01a781b10dfb8b0da9e7ac18dd",
  TB6: "4bfb7670b2b89de0a2fc42957271039401a4061a89a4f0f4934fecdb76936516",
  TB7: "5782d38797113bf8d33b64c954d2d3495cc437172fbe4ccae32b3c7a33309d48",
  TB8: "0cacbc82294bc538866e59b1353cd6f43c21d4bf02ff620efd7462d6c254c2ac",
};
const sha = (t: string) => createHash("sha256").update(t, "utf8").digest("hex");

const TESTE = [
  { id: "t1", titlu: "Testul vechi", versiune: 1, activ: false },
  { id: "t2", titlu: "Setul nou", versiune: 2, activ: true },
];
const FERESTRE = [
  { moment: "inainte", deLaLocal: null, panaLaLocal: "2027-01-12T09:00" },
  { moment: "dupa", deLaLocal: "2027-01-12T16:00", panaLaLocal: "2027-01-19T23:59" },
];
const CU_CURS = { curs: "comunicare-asertiva", cursNume: "Comunicare asertivă", cursuri: [],
  teste: TESTE, testId: null, testFolosit: "t2", data: null, ora: null, zile: 1,
  saseSaptamani: false, areRaspunsuri: false, saseBlocat: false, ferestre: [] };

async function randeaza(setari: object | Error, configurat = true) {
  practica.getPracticeSetup.mockResolvedValue(configurat ? { configured: true } : { configured: false });
  if (setari instanceof Error) api.getSetarileTestului.mockRejectedValue(setari);
  else api.getSetarileTestului.mockResolvedValue(setari);
  const { TestulDeCunostinteSection } = await import("./TestulDeCunostinteSection");
  return render(<TestulDeCunostinteSection projectId="p1" />);
}

beforeEach(() => {
  Object.values(api).forEach((f) => f.mockReset());
  practica.getPracticeSetup.mockReset();
});
afterEach(() => cleanup());

describe("textele setărilor testului", () => {
  it("au exact cheile aprobate și amprentele lor", async () => {
    const { TEXTE_TEST } = await import("./texte-test");
    expect(Object.keys(TEXTE_TEST).sort()).toEqual(Object.keys(AMPRENTE).sort());
    for (const [cheie, amprenta] of Object.entries(AMPRENTE)) {
      expect(sha(TEXTE_TEST[cheie as keyof typeof TEXTE_TEST]), cheie).toBe(amprenta);
    }
  });
});

describe("TestulDeCunostinteSection", () => {
  it("fără exersare pornită: TS21", async () => {
    await randeaza(CU_CURS, false);
    expect(await screen.findByText("Pornește întâi exersarea pe proiect, mai sus.")).toBeTruthy();
    expect(screen.queryByText("Salvează testul")).toBeNull();
  });

  it("eroare la încărcare: TS22", async () => {
    await randeaza(new Error("rețea"));
    expect(await screen.findByText("Nu am putut încărca setările testului. Încearcă din nou mai târziu.")).toBeTruthy();
  });

  it("fără curs: TS4 și lista cu TS5", async () => {
    await randeaza({ ...CU_CURS, curs: null, cursNume: null, teste: [], testFolosit: null,
      cursuri: [{ cheie: "comunicare-asertiva", nume: "Comunicare asertivă" }] });
    expect(await screen.findByText("Trainingul nu are încă un curs. Cursul se alege o singură dată.")).toBeTruthy();
    expect(screen.getByRole("option", { name: "Alege cursul" })).toBeTruthy();
    expect(screen.getByRole("option", { name: "Comunicare asertivă" })).toBeTruthy();
  });

  it("cu curs: numele lui, lista testelor cu TS7, cel activ preselectat, TS15 fără oră", async () => {
    await randeaza(CU_CURS);
    expect(await screen.findByText("Comunicare asertivă")).toBeTruthy();
    expect(screen.queryByText("Alege cursul")).toBeNull();
    expect(screen.getByRole("option", { name: "Testul vechi (versiunea 1)" })).toBeTruthy();
    const select = screen.getByLabelText("Testul") as HTMLSelectElement;
    expect(select.value).toBe("t2");
    expect(screen.getByText("Pune data și ora de început, ca testul să se deschidă.")).toBeTruthy();
  });

  it("după salvare: TS12, TS13 (și TS14), PUT cu forma ecranului, TS19", async () => {
    await randeaza({ ...CU_CURS, data: "2027-01-12", ora: "09:00", ferestre: FERESTRE });
    expect(await screen.findByText("Înainte: până pe 12 ianuarie, la 09:00.")).toBeTruthy();
    expect(screen.getByText("După: de pe 12 ianuarie, ora 16:00, până pe 19 ianuarie, la 23:59.")).toBeTruthy();
    api.salveazaSetarileTestului.mockResolvedValue({ ...CU_CURS, data: "2027-01-12", ora: "09:00",
      saseSaptamani: true, ferestre: [...FERESTRE, { moment: "sase_saptamani",
        deLaLocal: "2027-02-23T00:00", panaLaLocal: "2027-03-01T23:59" }] });
    fireEvent.click(screen.getByLabelText("Încă un test, la 6 săptămâni după training"));
    fireEvent.click(screen.getByRole("button", { name: "Salvează testul" }));
    expect(await screen.findByText("Salvat.")).toBeTruthy();
    expect(api.salveazaSetarileTestului).toHaveBeenCalledWith("p1", {
      curs: "comunicare-asertiva", testId: "t2", data: "2027-01-12", ora: "09:00", zile: 1,
      saseSaptamani: true,
    });
    expect(screen.getByText("La 6 săptămâni: de pe 23 februarie până pe 1 martie, la 23:59.")).toBeTruthy();
  });

  it("are_raspunsuri: TS16 și câmpurile blocate; sase_blocat: TS17 și căsuța blocată", async () => {
    await randeaza({ ...CU_CURS, data: "2027-01-12", ora: "09:00", ferestre: FERESTRE,
      areRaspunsuri: true, saseBlocat: true });
    expect(await screen.findByText("Cineva a trimis deja testul. Testul, data și ora nu se mai pot schimba.")).toBeTruthy();
    for (const eticheta of ["Testul", "Data trainingului", "Ora de început", "Câte zile ține trainingul"]) {
      expect((screen.getByLabelText(eticheta) as HTMLInputElement).disabled, eticheta).toBe(true);
    }
    expect(screen.getByText("Testul de la 6 săptămâni se poate porni sau opri numai până se deschide testul de la final.")).toBeTruthy();
    expect((screen.getByLabelText("Încă un test, la 6 săptămâni după training") as HTMLInputElement).disabled).toBe(true);
  });

  it("eroare la salvare: TS20", async () => {
    await randeaza(CU_CURS);
    await screen.findByText("Comunicare asertivă");
    api.salveazaSetarileTestului.mockRejectedValue(new Error("x"));
    fireEvent.click(screen.getByRole("button", { name: "Salvează testul" }));
    expect(await screen.findByText("Nu am putut salva. Încearcă din nou.")).toBeTruthy();
  });
});
