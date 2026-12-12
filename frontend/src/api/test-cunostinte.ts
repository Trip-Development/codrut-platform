import { apiFetch } from "./http";
import { getApiBaseUrl } from "./runtime";
import type { components } from "./generated/schema";

// Plicul 282-A: testul de cunoștințe — omul (starea, întrebările, trimiterea, corectura) și
// setările trainerului. Tipurile vin din contract; ecranul primește forma lui (camelCase), iar
// corpul trimis serverului e în forma serverului (CI-282-8 b).
type S = components["schemas"];

export type Moment = "inainte" | "dupa" | "sase_saptamani";

export type StareaTestului = {
  test: { titlu: string; n: number; celMultBife: number } | null;
  deschis: { moment: Moment; seInchideLaLocal: string } | null;
  trimis: Moment[];
  urmatorul: { moment: Moment; seDeschideLaLocal: string } | null;
  scoruri: { moment: Moment; x: number; n: number }[];
  corecturaDeLaLocal: string | null;
  corecturaDeschisa: boolean;
};

export type IntrebarileTestului = {
  moment: Moment;
  celMultBife: number;
  intrebari: { nr: number; text: string; variante: { litera: string; text: string }[] }[];
};

export type CorecturaTestului = {
  intrebari: {
    nr: number;
    text: string;
    explicatie: string | null;
    variante: { litera: string; text: string; corecta: boolean }[];
    bifate: string | null;
  }[];
};

export type SetarileTestului = {
  curs: string | null;
  cursNume: string | null;
  cursuri: { cheie: string; nume: string }[];
  teste: { id: string; titlu: string; versiune: number; activ: boolean }[];
  testId: string | null;
  testFolosit: string | null;
  data: string | null;
  ora: string | null;
  zile: number;
  saseSaptamani: boolean;
  areRaspunsuri: boolean;
  saseBlocat: boolean;
  ferestre: { moment: Moment; deLaLocal: string | null; panaLaLocal: string }[];
};

export type SetarileDeSalvat = {
  curs?: string | null;
  testId: string | null;
  data: string | null;
  ora: string | null;
  zile: number;
  saseSaptamani: boolean;
};

/** O eroare a serverului, cu codul ei (ex.: `knowledge_test_closed`). */
export class EroareTest extends Error {
  cod: string;

  constructor(cod: string, mesaj: string) {
    super(mesaj);
    this.cod = cod;
  }
}

async function eroare(res: Response): Promise<EroareTest> {
  const corp = (await res.json().catch(() => ({}))) as { error?: { code?: string; message?: string } };
  return new EroareTest(corp?.error?.code ?? "necunoscut", corp?.error?.message ?? "");
}

const baza = (projectId: string) => `${getApiBaseUrl()}/practice/projects/${projectId}/test-cunostinte`;

function stareDinContract(d: S["PracticeKnowledgeStateResponse"]): StareaTestului {
  return {
    test: d.test ? { titlu: d.test.titlu, n: d.test.n, celMultBife: d.test.cel_mult_bife } : null,
    deschis: d.deschis ? { moment: d.deschis.moment, seInchideLaLocal: d.deschis.se_inchide_la_local } : null,
    trimis: (d.trimis ?? []).map((t) => t.moment),
    urmatorul: d.urmatorul
      ? { moment: d.urmatorul.moment, seDeschideLaLocal: d.urmatorul.se_deschide_la_local }
      : null,
    scoruri: (d.scoruri ?? []).map((s) => ({ moment: s.moment, x: s.x, n: s.n })),
    corecturaDeLaLocal: d.corectura_de_la_local ?? null,
    corecturaDeschisa: Boolean(d.corectura_deschisa),
  };
}

function setariDinContract(d: S["PracticeKnowledgeSettingsResponse"]): SetarileTestului {
  return {
    curs: d.curs ?? null,
    cursNume: d.curs_nume ?? null,
    cursuri: d.cursuri ?? [],
    teste: d.teste ?? [],
    testId: d.test_id ?? null,
    testFolosit: d.test_folosit ?? null,
    data: d.data ?? null,
    ora: d.ora ?? null,
    zile: d.zile,
    saseSaptamani: d.sase_saptamani,
    areRaspunsuri: d.are_raspunsuri,
    saseBlocat: d.sase_blocat,
    ferestre: (d.ferestre ?? []).map((f) => ({
      moment: f.moment,
      deLaLocal: f.de_la_local ?? null,
      panaLaLocal: f.pana_la_local,
    })),
  };
}

export async function getTestulMeu(projectId: string): Promise<StareaTestului> {
  const res = await apiFetch(baza(projectId));
  if (!res.ok) throw await eroare(res);
  return stareDinContract(await res.json());
}

export async function getIntrebarile(projectId: string): Promise<IntrebarileTestului> {
  const res = await apiFetch(`${baza(projectId)}/intrebari`);
  if (!res.ok) throw await eroare(res);
  const d = (await res.json()) as S["PracticeKnowledgeQuestionsResponse"];
  return { moment: d.moment, celMultBife: d.cel_mult_bife, intrebari: d.intrebari };
}

export async function trimiteTestul(
  projectId: string,
  moment: Moment,
  raspunsuri: { nr: number; litere: string[] }[],
): Promise<StareaTestului> {
  const res = await apiFetch(baza(projectId), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ moment, raspunsuri }),
  });
  if (!res.ok) throw await eroare(res);
  return stareDinContract(await res.json());
}

export async function getCorectura(projectId: string): Promise<CorecturaTestului> {
  const res = await apiFetch(`${baza(projectId)}/corectura`);
  if (!res.ok) throw await eroare(res);
  const d = (await res.json()) as S["PracticeKnowledgeReviewResponse"];
  return {
    intrebari: d.intrebari.map((q) => ({
      nr: q.nr,
      text: q.text,
      explicatie: q.explicatie ?? null,
      variante: q.variante,
      bifate: q.bifate ?? null,
    })),
  };
}

export async function getSetarileTestului(projectId: string): Promise<SetarileTestului> {
  const res = await apiFetch(`${baza(projectId)}/setari`);
  if (!res.ok) throw await eroare(res);
  return setariDinContract(await res.json());
}

export async function salveazaSetarileTestului(
  projectId: string,
  s: SetarileDeSalvat,
): Promise<SetarileTestului> {
  const corp: S["PracticeKnowledgeSettingsRequest"] = {
    curs: s.curs ?? null,
    test_id: s.testId,
    data: s.data,
    ora: s.ora,
    zile: s.zile,
    sase_saptamani: s.saseSaptamani,
  };
  const res = await apiFetch(`${baza(projectId)}/setari`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(corp),
  });
  if (!res.ok) throw await eroare(res);
  return setariDinContract(await res.json());
}
