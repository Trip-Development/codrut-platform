"use client";

import { useEffect, useState } from "react";

import { getPracticeSetup } from "@/api/practice";
import {
  EroareTest,
  getSetarileTestului,
  salveazaSetarileTestului,
  type SetarileTestului,
} from "@/api/test-cunostinte";
import { umple } from "@/app/participant/test-cunostinte/texte";
import { ora as oraDin, ziua } from "@/app/participant/test-cunostinte/zile";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { TEXTE_TEST as T } from "./texte-test";

type Stare =
  | { tip: "incarca" }
  | { tip: "neconfigurat" }
  | { tip: "eroare" }
  | { tip: "gata"; setari: SetarileTestului };

/**
 * Setările testului de cunoștințe, sub „Exersare cu Cody” — plicul 282-A (C2-P2).
 *
 * Cursul se alege o singură dată; testul, data, ora și zilele se blochează după primul test
 * trimis; „6 săptămâni” numai până se deschide testul de la final. Regulile le ține serverul;
 * ecranul doar le arată.
 */
export function TestulDeCunostinteSection({ projectId }: { projectId: string }) {
  const [stare, setStare] = useState<Stare>({ tip: "incarca" });
  const [curs, setCurs] = useState("");
  const [testId, setTestId] = useState("");
  const [data, setData] = useState("");
  const [ora, setOra] = useState("");
  const [zile, setZile] = useState(1);
  const [sase, setSase] = useState(false);
  const [salveaza, setSalveaza] = useState(false);
  const [mesaj, setMesaj] = useState<"salvat" | "eroare" | null>(null);

  function pune(s: SetarileTestului) {
    setCurs(s.curs ?? "");
    setTestId(s.testId ?? s.testFolosit ?? s.teste.find((t) => t.activ)?.id ?? "");
    setData(s.data ?? "");
    setOra(s.ora ?? "");
    setZile(s.zile);
    setSase(s.saseSaptamani);
    setStare({ tip: "gata", setari: s });
  }

  useEffect(() => {
    let activ = true;
    (async () => {
      try {
        const setup = await getPracticeSetup(projectId);
        // TS21 numai când `/setup` spune `configured = false` (CI-282-7 d)
        if (setup && !setup.configured) {
          if (activ) setStare({ tip: "neconfigurat" });
          return;
        }
        const s = await getSetarileTestului(projectId);
        if (activ) pune(s);
      } catch (e) {
        if (!activ) return;
        setStare(e instanceof EroareTest && e.cod === "practice_not_configured" ? { tip: "neconfigurat" } : { tip: "eroare" });
      }
    })();
    return () => {
      activ = false;
    };
  }, [projectId]);

  if (stare.tip === "incarca") return null;

  const cap = (
    <div>
      <h2 className="text-lg font-semibold text-foreground">{T.TS1}</h2>
      <p className="mt-1 text-sm text-muted-foreground">{T.TS2}</p>
    </div>
  );
  if (stare.tip !== "gata") {
    return (
      <Card className="flex flex-col gap-3 p-5">
        {cap}
        <p className="text-sm text-foreground">{stare.tip === "neconfigurat" ? T.TS21 : T.TS22}</p>
      </Card>
    );
  }

  const s = stare.setari;
  const blocat = s.areRaspunsuri;
  const f = (m: string) => s.ferestre.find((x) => x.moment === m);
  const inainte = f("inainte");
  const dupa = f("dupa");
  const saseF = f("sase_saptamani");

  async function salveazaAcum() {
    setSalveaza(true);
    setMesaj(null);
    try {
      const noi = await salveazaSetarileTestului(projectId, {
        curs: curs || null,
        testId: testId || null,
        data: data || null,
        ora: ora || null,
        zile,
        saseSaptamani: sase,
      });
      pune(noi);
      setMesaj("salvat");
    } catch {
      setMesaj("eroare");
    } finally {
      setSalveaza(false);
    }
  }

  const id = `test-cunostinte-${projectId}`;
  const camp = "flex flex-col gap-1 text-sm text-foreground";
  const intrare = "rounded-md border border-border bg-background px-3 py-2 text-sm disabled:opacity-60";
  return (
    <Card className="flex flex-col gap-4 p-5">
      {cap}

      <div className={camp}>
        <span className="font-medium">{T.TS3}</span>
        {s.curs ? (
          <span>{s.cursNume ?? s.curs}</span>
        ) : (
          <>
            <span className="text-muted-foreground">{T.TS4}</span>
            <select aria-label={T.TS3} className={intrare} value={curs} onChange={(e) => setCurs(e.target.value)}>
              <option value="">{T.TS5}</option>
              {s.cursuri.map((c) => (
                <option key={c.cheie} value={c.cheie}>
                  {c.nume}
                </option>
              ))}
            </select>
          </>
        )}
      </div>

      {s.teste.length > 0 ? (
        <div className={camp}>
          <label htmlFor={`${id}-test`} className="font-medium">{T.TS6}</label>
          <select id={`${id}-test`} className={intrare} value={testId} disabled={blocat} onChange={(e) => setTestId(e.target.value)}>
            {s.teste.map((t) => (
              <option key={t.id} value={t.id}>
                {umple(T.TS7, { titlu: t.titlu, v: t.versiune })}
              </option>
            ))}
          </select>
        </div>
      ) : null}

      <div className="flex flex-wrap gap-4">
        <div className={camp}>
          <label htmlFor={`${id}-data`} className="font-medium">{T.TS8}</label>
          <input id={`${id}-data`} type="date" className={intrare} value={data} disabled={blocat} onChange={(e) => setData(e.target.value)} />
        </div>
        <div className={camp}>
          <label htmlFor={`${id}-ora`} className="font-medium">{T.TS9}</label>
          <input id={`${id}-ora`} type="time" className={intrare} value={ora} disabled={blocat} onChange={(e) => setOra(e.target.value)} />
        </div>
        <div className={camp}>
          <label htmlFor={`${id}-zile`} className="font-medium">{T.TS10}</label>
          <select id={`${id}-zile`} className={intrare} value={zile} disabled={blocat} onChange={(e) => setZile(Number(e.target.value))}>
            {[1, 2, 3, 4, 5].map((z) => (
              <option key={z} value={z}>
                {z}
              </option>
            ))}
          </select>
        </div>
      </div>

      <label className="flex items-center gap-2 text-sm text-foreground">
        <input type="checkbox" className="size-4" checked={sase} disabled={s.saseBlocat} onChange={(e) => setSase(e.target.checked)} />
        <span>{T.TS11}</span>
      </label>
      {s.saseBlocat ? <p className="text-xs text-muted-foreground">{T.TS17}</p> : null}
      {blocat ? <p className="text-sm text-foreground">{T.TS16}</p> : null}

      <div className="flex flex-col gap-1 text-sm text-foreground">
        {inainte && dupa?.deLaLocal ? (
          <>
            <p>{umple(T.TS12, { zi: ziua(inainte.panaLaLocal), ora: oraDin(inainte.panaLaLocal) })}</p>
            <p>{umple(T.TS13, { zi: ziua(dupa.deLaLocal), zi2: ziua(dupa.panaLaLocal) })}</p>
            {saseF?.deLaLocal ? <p>{umple(T.TS14, { zi: ziua(saseF.deLaLocal), zi2: ziua(saseF.panaLaLocal) })}</p> : null}
          </>
        ) : (
          <p className="text-muted-foreground">{T.TS15}</p>
        )}
      </div>

      <div className="flex items-center gap-3">
        <Button onClick={salveazaAcum} disabled={salveaza}>
          {T.TS18}
        </Button>
        {mesaj === "salvat" ? <span className="text-sm text-foreground">{T.TS19}</span> : null}
        {mesaj === "eroare" ? <span className="text-sm text-destructive">{T.TS20}</span> : null}
      </div>
    </Card>
  );
}
