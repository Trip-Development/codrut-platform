"use client";

import { useEffect, useState } from "react";
import { EroareTest, getCorectura, getTestulMeu, type CorecturaTestului } from "@/api/test-cunostinte";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { TEXTE, umple } from "./texte";
import { ziua } from "./zile";

type Stare =
  | { tip: "incarca" }
  | { tip: "eroare" }
  | { tip: "devreme"; de_la: string | null }
  | { tip: "gata"; date: CorecturaTestului };

/** Răspunsurile corecte, după ce s-a închis ultimul test — plicul 282-A (C2-P2). */
export function Corectura({ projectId }: { projectId: string }) {
  const [stare, setStare] = useState<Stare>({ tip: "incarca" });

  useEffect(() => {
    let activ = true;
    (async () => {
      try {
        const date = await getCorectura(projectId);
        if (activ) setStare({ tip: "gata", date });
      } catch (e) {
        if (!activ) return;
        if (e instanceof EroareTest && e.cod === "knowledge_test_answers_not_yet") {
          const s = await getTestulMeu(projectId).catch(() => null);
          if (activ) setStare({ tip: "devreme", de_la: s?.corecturaDeLaLocal ?? null });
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
  if (stare.tip === "devreme") {
    return stare.de_la ? (
      <p className="text-sm text-foreground">{umple(TEXTE.TO13, { zi: ziua(stare.de_la) })}</p>
    ) : (
      <p className="text-sm text-foreground">{TEXTE.TO32}</p>
    );
  }

  return (
    <div className="flex flex-col gap-4">
      <h2 className="text-xl font-heading font-semibold text-foreground">{TEXTE.TO29}</h2>
      {stare.date.intrebari.map((q) => (
        <Card key={q.nr} data-testid={`corectura-${q.nr}`} className="border-2 border-border">
          <CardHeader className="pb-2">
            <CardTitle className="text-base font-semibold">{q.text}</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-2 text-sm text-foreground">
            <ul className="flex flex-col gap-2">
              {q.variante.map((v) => (
                <li
                  key={v.litera}
                  data-testid={`varianta-${v.litera}`}
                  className={v.corecta ? "rounded-md border border-primary/40 bg-primary/5 p-2" : "rounded-md border border-border p-2"}
                >
                  <span>{v.text}</span>
                  <span className="ml-2 inline-flex gap-1">
                    {v.corecta ? <Badge className="text-xs">{TEXTE.TO30}</Badge> : null}
                    {q.bifate?.includes(v.litera) ? (
                      <Badge variant="outline" className="text-xs">
                        {TEXTE.TO31}
                      </Badge>
                    ) : null}
                  </span>
                </li>
              ))}
            </ul>
            {q.explicatie ? <p className="text-muted-foreground">{q.explicatie}</p> : null}
          </CardContent>
        </Card>
      ))}
    </div>
  );
}
