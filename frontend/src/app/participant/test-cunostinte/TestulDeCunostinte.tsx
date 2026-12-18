"use client";

import { useEffect, useState } from "react";
import {
  EroareTest,
  getIntrebarile,
  getTestulMeu,
  trimiteTestul,
  type IntrebarileTestului,
  type StareaTestului,
} from "@/api/test-cunostinte";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { CartonasulTestului, TITLURI } from "./CartonasulTestului";
import { TEXTE, umple } from "./texte";

type Bife = Record<string, string[]>;
type Stare =
  | { tip: "incarca" }
  | { tip: "inchis"; stare: StareaTestului | null }
  | { tip: "eroare" }
  | { tip: "test"; date: IntrebarileTestului }
  | { tip: "trimis"; stare: StareaTestului };

// Bifele stau numai pe telefonul omului până la trimitere (hotărârea 6 a proiectantului, pct. 7).
const cheie = (projectId: string, moment: string) => `test-cunostinte:${projectId}:${moment}`;

function citeste(k: string): Bife {
  try {
    const v = JSON.parse(sessionStorage.getItem(k) ?? "{}");
    return v && typeof v === "object" ? (v as Bife) : {};
  } catch {
    return {};
  }
}

function scrie(k: string, bife: Bife | null) {
  try {
    if (bife === null) sessionStorage.removeItem(k);
    else sessionStorage.setItem(k, JSON.stringify(bife));
  } catch {
    // fără sessionStorage ecranul merge mai departe; bifele rămân numai în pagină
  }
}

/** Testul de cunoștințe, o întrebare pe ecran — plicul 282-A (C2-P2). */
export function TestulDeCunostinte({ projectId, testHref }: { projectId: string; testHref: string }) {
  const [stare, setStare] = useState<Stare>({ tip: "incarca" });
  const [bife, setBife] = useState<Bife>({});
  const [pas, setPas] = useState(0);
  const [preaMulte, setPreaMulte] = useState(false);
  const [trimite, setTrimite] = useState(false);
  const [eroareTrimitere, setEroareTrimitere] = useState<string | null>(null);

  useEffect(() => {
    let activ = true;
    (async () => {
      let starea: StareaTestului | null = null;
      try {
        starea = await getTestulMeu(projectId);
        const date = await getIntrebarile(projectId);
        if (!activ) return;
        setBife(citeste(cheie(projectId, date.moment)));
        setStare({ tip: "test", date });
      } catch (e) {
        if (!activ) return;
        if (e instanceof EroareTest && e.cod.startsWith("knowledge_test_")) {
          setStare({ tip: "inchis", stare: starea });
        } else {
          setStare({ tip: "eroare" });
        }
      }
    })();
    return () => {
      activ = false;
    };
  }, [projectId]);

  if (stare.tip === "incarca") return <p className="text-sm text-muted-foreground">{TEXTE.TO28}</p>;
  if (stare.tip === "eroare") return <p className="text-sm text-foreground">{TEXTE.TO32}</p>;
  if (stare.tip === "inchis") {
    return (
      <div className="flex flex-col gap-4">
        <p className="text-sm text-foreground">{TEXTE.TO27}</p>
        {stare.stare ? <CartonasulTestului projectId={projectId} testHref={testHref} stare={stare.stare} /> : null}
      </div>
    );
  }
  if (stare.tip === "trimis") {
    return (
      <div className="flex flex-col gap-4">
        <p className="rounded-md border border-primary/30 bg-primary/5 p-3 text-sm text-foreground">{TEXTE.TO24}</p>
        <CartonasulTestului projectId={projectId} testHref={testHref} stare={stare.stare} />
      </div>
    );
  }

  const { date } = stare;
  const n = date.intrebari.length;
  const k = cheie(projectId, date.moment);

  function schimba(nr: number, litera: string) {
    const alese = bife[String(nr)] ?? [];
    let noi: string[];
    if (alese.includes(litera)) {
      noi = alese.filter((l) => l !== litera);
      setPreaMulte(false);
    } else if (alese.length < date.celMultBife) {
      noi = [...alese, litera];
      setPreaMulte(false);
    } else if (date.celMultBife === 1) {
      noi = [litera];
    } else {
      setPreaMulte(true);
      return;
    }
    const toate = { ...bife, [String(nr)]: noi };
    setBife(toate);
    scrie(k, toate);
  }

  async function trimiteAcum() {
    setTrimite(true);
    setEroareTrimitere(null);
    try {
      const raspunsuri = date.intrebari.map((q) => ({
        nr: q.nr,
        litere: [...(bife[String(q.nr)] ?? [])].sort(),
      }));
      const noua = await trimiteTestul(projectId, date.moment, raspunsuri);
      scrie(k, null);
      setStare({ tip: "trimis", stare: noua });
    } catch (e) {
      setEroareTrimitere(e instanceof EroareTest && e.cod === "knowledge_test_closed" ? TEXTE.TO25 : TEXTE.TO26);
    } finally {
      setTrimite(false);
    }
  }

  const titlu = TITLURI[date.moment];
  if (pas >= n) {
    return (
      <Card className="border-2 border-border">
        <CardHeader className="pb-2">
          <CardTitle className="text-base font-semibold">{titlu}</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-col gap-3 text-sm text-foreground">
          <p>{umple(TEXTE.TO22, { n })}</p>
          {eroareTrimitere ? (
            <p className="rounded-md border border-destructive/20 bg-destructive/10 p-3 text-destructive">
              {eroareTrimitere}
            </p>
          ) : null}
          <div className="flex flex-wrap gap-2">
            <Button variant="outline" onClick={() => setPas(n - 1)} disabled={trimite}>
              {TEXTE.TO20}
            </Button>
            <Button onClick={trimiteAcum} disabled={trimite}>
              {TEXTE.TO23}
            </Button>
          </div>
        </CardContent>
      </Card>
    );
  }

  const q = date.intrebari[pas];
  const alese = bife[String(q.nr)] ?? [];
  return (
    <Card className="border-2 border-border">
      <CardHeader className="pb-2">
        <CardTitle className="text-base font-semibold">{titlu}</CardTitle>
        <p className="text-xs text-muted-foreground">{umple(TEXTE.TO18, { i: pas + 1, n })}</p>
      </CardHeader>
      <CardContent className="flex flex-col gap-3 text-sm text-foreground">
        <p className="text-muted-foreground">{date.celMultBife === 2 ? TEXTE.TO16 : TEXTE.TO17}</p>
        <p className="font-medium">{q.text}</p>
        <ul className="flex flex-col gap-2">
          {q.variante.map((v) => {
            const id = `q${q.nr}-${v.litera}`;
            return (
              <li key={v.litera}>
                <label
                  htmlFor={id}
                  className="flex min-h-11 cursor-pointer items-center gap-3 rounded-md border border-border p-3"
                >
                  <input
                    id={id}
                    type="checkbox"
                    className="size-5 shrink-0"
                    checked={alese.includes(v.litera)}
                    onChange={() => schimba(q.nr, v.litera)}
                  />
                  <span>{v.text}</span>
                </label>
              </li>
            );
          })}
        </ul>
        {preaMulte ? <p className="text-destructive">{TEXTE.TO19}</p> : null}
        <div className="flex flex-wrap gap-2">
          <Button
            variant="outline"
            disabled={pas === 0}
            onClick={() => {
              setPreaMulte(false);
              setPas(pas - 1);
            }}
          >
            {TEXTE.TO20}
          </Button>
          <Button
            disabled={alese.length === 0}
            onClick={() => {
              setPreaMulte(false);
              setPas(pas + 1);
            }}
          >
            {TEXTE.TO21}
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}
