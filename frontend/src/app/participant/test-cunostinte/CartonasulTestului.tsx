"use client";

import { useEffect, useState, type ReactNode } from "react";
import { getTestulMeu, type Moment, type StareaTestului } from "@/api/test-cunostinte";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { TEXTE, umple } from "./texte";
import { ora, ziua } from "./zile";

export const TITLURI: Record<Moment, string> = {
  inainte: TEXTE.TO1,
  dupa: TEXTE.TO2,
  sase_saptamani: TEXTE.TO3,
};

export function cuCorectura(href: string): string {
  return `${href}${href.includes("?") ? "&" : "?"}vezi=corectura`;
}

/**
 * Cartonașul testului de cunoștințe de pe Exersează — plicul 282-A (C2-P2).
 *
 * Fără test, fără oră sau la orice eroare: nimic pe ecran (proiectele de azi arată ca înainte).
 * Scorul de la început apare numai lângă unul de la final (CI-282-6); răspunsurile corecte, după
 * ce s-a închis ultimul test.
 */
export function CartonasulTestului({
  projectId,
  testHref,
  stare: stareData,
}: {
  projectId: string;
  testHref: string;
  /** Starea primită deja (după trimitere); atunci nu se mai cere încă o dată. */
  stare?: StareaTestului;
}) {
  const [stare, setStare] = useState<StareaTestului | null>(stareData ?? null);

  useEffect(() => {
    if (stareData) {
      setStare(stareData);
      return;
    }
    let activ = true;
    setStare(null);
    (async () => {
      try {
        const s = await getTestulMeu(projectId);
        if (activ) setStare(s);
      } catch {
        // o eroare nu strică ecranul: cartonașul nu apare
      }
    })();
    return () => {
      activ = false;
    };
  }, [projectId, stareData]);

  if (!stare?.test) return null;
  const { test, deschis, trimis, urmatorul, scoruri } = stare;

  if (deschis && !trimis.includes(deschis.moment)) {
    return (
      <Cartonas titlu={TITLURI[deschis.moment]}>
        <p>{umple(TEXTE.TO4, { n: test.n })}</p>
        <p>{umple(TEXTE.TO5, { zi: ziua(deschis.seInchideLaLocal), ora: ora(deschis.seInchideLaLocal) })}</p>
        <Button asChild size="sm">
          <a href={testHref}>{TEXTE.TO6}</a>
        </Button>
      </Cartonas>
    );
  }

  const scor = (m: Moment) => scoruri.find((s) => s.moment === m);
  const final = scor("sase_saptamani") ?? scor("dupa");
  const linii: ReactNode[] = [];
  let titlu: string = TEXTE.TO1;

  if (final) {
    titlu = TITLURI[final.moment];
    linii.push(<p key="x" className="font-semibold">{umple(TEXTE.TO10, { x: final.x, n: final.n })}</p>);
    const dupa = scor("dupa");
    if (final.moment === "sase_saptamani" && dupa) {
      linii.push(<p key="d">{umple(TEXTE.TO12, { x: dupa.x, n: dupa.n })}</p>);
    }
    const inainte = scor("inainte");
    if (inainte) linii.push(<p key="i">{umple(TEXTE.TO11, { x: inainte.x, n: inainte.n })}</p>);
  } else if (trimis.includes("inainte")) {
    linii.push(<p key="t">{TEXTE.TO7}</p>);
  }

  if (urmatorul?.moment === "dupa") {
    linii.push(<p key="u">{umple(TEXTE.TO8, { zi: ziua(urmatorul.seDeschideLaLocal) })}</p>);
  } else if (urmatorul?.moment === "sase_saptamani") {
    linii.push(<p key="u">{umple(TEXTE.TO9, { zi: ziua(urmatorul.seDeschideLaLocal) })}</p>);
  }

  if (final) {
    if (stare.corecturaDeschisa) {
      linii.push(
        <Button key="c" asChild size="sm" variant="outline">
          <a href={cuCorectura(testHref)}>{TEXTE.TO14}</a>
        </Button>,
      );
    } else if (stare.corecturaDeLaLocal) {
      linii.push(<p key="c">{umple(TEXTE.TO13, { zi: ziua(stare.corecturaDeLaLocal) })}</p>);
    }
    linii.push(<p key="p" className="text-xs text-muted-foreground">{TEXTE.TO15}</p>);
  }

  if (linii.length === 0) return null;
  return <Cartonas titlu={titlu}>{linii}</Cartonas>;
}

function Cartonas({ titlu, children }: { titlu: string; children: ReactNode }) {
  return (
    <Card className="border-2 border-primary/30 bg-primary/5">
      <CardHeader className="pb-2">
        <CardTitle className="text-base font-semibold">{titlu}</CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col items-start gap-2 text-sm text-foreground">{children}</CardContent>
    </Card>
  );
}
