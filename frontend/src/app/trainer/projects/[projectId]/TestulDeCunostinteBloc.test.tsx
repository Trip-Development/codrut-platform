import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { PracticePerson, ProjectEvolution, TrainingRoom as TrainingRoomData } from "@/api/practice";
import type { RezultateleTestului } from "@/api/test-cunostinte";

// Plicul 282-B (§B4): scorurile testului de cunoștințe pe ecranele trainerului — blocul, Camera,
// pagina omului și Evoluție. Paginile sunt de server: se cheamă ca funcții și se randează.
const practica = vi.hoisted(() => ({ getPracticePerson: vi.fn(), getProjectEvolution: vi.fn() }));
vi.mock("@/api/practice", () => practica);
const testul = vi.hoisted(() => ({ getRezultateleTestului: vi.fn() }));
vi.mock("@/api/test-cunostinte", async (orig) => ({ ...(await orig<object>()), ...testul }));
vi.mock("@/api/server-request", () => ({ getServerApiRequestOptions: async () => ({}) }));
vi.mock("./participant/[profileId]/TrainerNotesPanel", () => ({ TrainerNotesPanel: () => null }));

const scor = (x: number) => ({ x, n: 20, trimisLa: "2027-01-12T06:30:00Z" });
const REZ: RezultateleTestului = {
  areOra: true,
  test: { titlu: "Comunicare asertivă", versiune: 2 },
  oameni: [
    { participantProfileId: "a", inainte: scor(12), dupa: scor(16), saseSaptamani: null },
    { participantProfileId: "b", inainte: null, dupa: scor(15), saseSaptamani: null },
  ],
  grup: [
    { moment: "inainte", trimis: 1, din: 3, media: 12, n: 20 },
    { moment: "dupa", trimis: 2, din: 3, media: 15.5, n: 20 },
  ],
};
const FARA_ORA: RezultateleTestului = { areOra: false, test: null, oameni: [], grup: [] };

const VECHI = ["Activează Test OUT", "Test IN completat", "Test OUT completat"];
const faraVechi = () => VECHI.forEach((t) => expect(screen.queryByText(t)).toBeNull());

beforeEach(() => {
  Object.values(practica).forEach((f) => f.mockReset());
  testul.getRezultateleTestului.mockReset();
});
afterEach(() => cleanup());

describe("blocul testului de cunoștințe", () => {
  it("arată fiecare moment pornit, media cu virgulă, explicația și setările", async () => {
    const { TestulDeCunostinteBloc } = await import("./TestulDeCunostinteBloc");
    render(<TestulDeCunostinteBloc rezultate={{ ...REZ, grup: [...REZ.grup,
      { moment: "sase_saptamani", trimis: 0, din: 3, media: null, n: 20 }] }} basePath="/t/p1" />);
    expect(screen.getByText("Testul de cunoștințe")).toBeTruthy();
    expect(screen.getByText("Înainte: 1 din 3 oameni, în medie 12 din 20.")).toBeTruthy();
    expect(screen.getByText("După: 2 din 3 oameni, în medie 15,5 din 20.")).toBeTruthy();
    expect(screen.getByText("La 6 săptămâni: niciun om încă.")).toBeTruthy();
    expect(screen.getByText(
      "Scorul înseamnă la câte întrebări omul a bifat exact variantele corecte.")).toBeTruthy();
    const setari = screen.getByRole("link", { name: "Setările testului" });
    expect(setari.getAttribute("href")).toBe("/t/p1/settings");
  });

  it("fără oră spune ce trebuie pus", async () => {
    const { TestulDeCunostinteBloc } = await import("./TestulDeCunostinteBloc");
    render(<TestulDeCunostinteBloc rezultate={FARA_ORA} basePath="/t/p1" />);
    expect(screen.getByText("Pune data și ora de început, ca testul să se deschidă.")).toBeTruthy();
    expect(screen.queryByText(/din 3 oameni/)).toBeNull();
  });
});

const om = (id: string, fullName: string) => ({
  participantProfileId: id, userId: null, fullName, email: null, codyAlias: null,
  hasAccount: true, averageScore: 0, sessionsCount: 0, lastActivity: null, inactive: true,
  hasTestIn: false, hasTestOut: false, activeMembership: true,
});
const SALA: TrainingRoomData = {
  projectId: "p1", projectName: "Proiect inventat", projectType: "training", themeName: null,
  practiceConfigured: true, startsAt: null, dueAt: null, timelinePercent: null,
  participantsTotal: 3, averageScore: 0, sessionsTotal: 0, inactiveCount: 3, testInCompleted: 0,
  testOutCompleted: 0, activeCount: 0, recurrentCount: 0, testOutActive: false, competencies: [],
  growthRanking: [], quizWeakSpots: [], weeklyAverage: [],
  participants: [om("a", "Ana Inventat"), om("b", "Bogdan Inventat"), om("c", "Cristi Inventat")],
};

describe("Camera de training", () => {
  it("are blocul nou, fără butonul și cifrele vechi; scorurile stau pe rândul omului", async () => {
    const { TrainingRoom } = await import("./TrainingRoom");
    render(<TrainingRoom room={SALA} basePath="/t/p1" rezultate={REZ} />);
    faraVechi();
    expect(screen.getByTestId("testul-de-cunostinte")).toBeTruthy();
    expect(screen.getByRole("columnheader", { name: "Înainte" })).toBeTruthy();
    expect(screen.getByRole("columnheader", { name: "După" })).toBeTruthy();
    const a = screen.getByText("Ana Inventat").closest("tr") as HTMLElement;
    expect(within(a).getByText("12 din 20")).toBeTruthy();
    expect(within(a).getByText("16 din 20")).toBeTruthy();
    const b = screen.getByText("Bogdan Inventat").closest("tr") as HTMLElement;
    expect(within(b).getByText("15 din 20")).toBeTruthy();
    expect(within(b).queryByText("12 din 20")).toBeNull();
    const c = screen.getByText("Cristi Inventat").closest("tr") as HTMLElement;
    expect(within(c).queryByText(/din 20/)).toBeNull();
  });

  it("fără rezultate: nici blocul, celulele au o linie", async () => {
    const { TrainingRoom } = await import("./TrainingRoom");
    render(<TrainingRoom room={SALA} basePath="/t/p1" />);
    faraVechi();
    expect(screen.queryByTestId("testul-de-cunostinte")).toBeNull();
    expect(screen.queryByText(/din 20/)).toBeNull();
  });
});

const OMUL: PracticePerson = {
  projectId: "p1", projectName: "Proiect inventat", participantProfileId: "a", userId: null,
  fullName: "Ana Inventat", email: null, hasAccount: true, durationDays: null,
  testInAverage: 40, progressAverage: 0, testOutAverage: 70, sessionsCount: 0,
  theory: [{ name: "Competență inventată", testIn: 40, testOut: 70, delta: 30 }],
  evidence: [], topProgress: [], weeklyAverage: [], quizWeakSpots: [], insightMoments: [],
  trainerRecommendations: [], sessionSamples: [], trainerNotes: [],
} as unknown as PracticePerson;

describe("pagina omului", () => {
  it("arată scorurile testului în locul cifrelor și al secțiunii pe competențe", async () => {
    practica.getPracticePerson.mockResolvedValue(OMUL);
    testul.getRezultateleTestului.mockResolvedValue(REZ);
    const { default: Pagina } = await import("./participant/[profileId]/page");
    render(await Pagina({ params: Promise.resolve({ projectId: "p1", profileId: "a" }) }));
    expect(screen.queryByText("Test IN")).toBeNull();
    expect(screen.queryByText("Test OUT")).toBeNull();
    expect(screen.queryByText(/Cunoștințe teoretice/)).toBeNull();
    expect(screen.queryByText("40%")).toBeNull();
    const bloc = screen.getByTestId("scorurile-omului");
    expect(within(bloc).getByText("12 din 20")).toBeTruthy();
    expect(within(bloc).getByText("16 din 20")).toBeTruthy();
    expect(screen.getAllByText("12 din 20").length).toBeGreaterThanOrEqual(2);
  });
});

const EVOLUTIA: ProjectEvolution = {
  projectId: "p1", projectName: "Proiect inventat", projectType: "training",
  participantsTotal: 3, participantsActive: 0, testInCompleted: null, testOutEnabled: false,
  testPendingNote: "NOTA-VECHE", competencies: [], weeklyAverage: [],
  participants: [
    { participantProfileId: "a", userId: null, fullName: "Ana Inventat", email: null,
      active: true, testInScore: null, testOutScore: null, currentAverage: null,
      sessionsCount: 0, closedSessionsCount: 0, scoresCount: 0 },
  ],
};

describe("Evoluție", () => {
  it("are blocul nou, fără buton, contoare vechi sau rândurile cu nota veche", async () => {
    practica.getProjectEvolution.mockResolvedValue(EVOLUTIA);
    testul.getRezultateleTestului.mockResolvedValue(REZ);
    const { default: Pagina } = await import("./evolutie/page");
    render(await Pagina({ params: Promise.resolve({ projectId: "p1" }) }));
    faraVechi();
    // rândurile cu nota veche despre coloanele Test IN / Test OUT (CI-282-9); „Ritm de creștere”
    // și graficul pe competențe rămân neatinse, cu nota lor
    expect(screen.queryByText(/Coloanele Test IN/)).toBeNull();
    expect(screen.queryByText(/Fără date suficiente \(Test IN necesar\) — NOTA-VECHE/)).toBeTruthy();
    expect(screen.getByTestId("testul-de-cunostinte")).toBeTruthy();
    const a = screen.getByText("Ana Inventat").closest("tr") as HTMLElement;
    expect(within(a).getByText("12 din 20")).toBeTruthy();
    expect(within(a).getByText("16 din 20")).toBeTruthy();
  });
});
