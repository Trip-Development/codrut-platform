import Link from "next/link";

import type { Moment, RezultateleTestului } from "@/api/test-cunostinte";
import { Card } from "@/components/ui/card";
import { umple } from "@/app/participant/test-cunostinte/texte";

import { TEXTE_TEST as T } from "./settings/texte-test";

/**
 * Testul de cunoștințe, pe ecranele trainerului — plicul 282-B (C2-P3).
 *
 * `TestulDeCunostinteBloc`: grupul (Camera, Evoluție) — câți au trimis din câți și media lor, pe
 * fiecare moment pornit. `ScorurileOmului`: un singur om (pagina omului). `scorulOmului`: celula
 * din tabelele cu oameni. Un singur scor pe om, fără competențe. Toate textele vin din
 * `texte-test.ts` (TB1–TB8, TS1, TS15), aprobate de Andrei.
 */

const NUME_MOMENT: Record<Moment, string> = {
  inainte: T.TB3,
  dupa: T.TB4,
  sase_saptamani: T.TB5,
};

/** Media cu virgulă, cum se scrie în română: 15.5 → „15,5”; 12 → „12”. */
function media(x: number): string {
  return String(Math.round(x * 10) / 10).replace(".", ",");
}

function momentelePornite(r: RezultateleTestului): Moment[] {
  return r.grup.map((g) => g.moment);
}

/** „x din n” pentru omul și momentul cerut, sau „—” când nu l-a trimis (ori lipsesc datele). */
export function scorulOmului(
  rezultate: RezultateleTestului | null | undefined,
  participantProfileId: string,
  moment: Moment,
): string {
  const om = rezultate?.oameni.find((o) => o.participantProfileId === participantProfileId);
  const cheie = moment === "sase_saptamani" ? "saseSaptamani" : moment;
  const s = om ? om[cheie] : null;
  return s ? umple(T.TB6, { x: s.x, n: s.n }) : "—";
}

export function TestulDeCunostinteBloc({
  rezultate,
  basePath,
}: {
  rezultate: RezultateleTestului;
  basePath: string;
}) {
  return (
    <Card className="p-5" data-testid="testul-de-cunostinte">
      <h3 className="text-base font-semibold text-foreground">{T.TS1}</h3>
      {!rezultate.areOra ? (
        <p className="mt-2 text-sm text-muted-foreground">{T.TS15}</p>
      ) : (
        <ul className="mt-3 flex flex-col gap-1.5 text-sm text-foreground">
          {rezultate.grup.map((g) => (
            <li key={g.moment}>
              {g.trimis > 0 && g.media !== null
                ? umple(T.TB1, {
                    moment: NUME_MOMENT[g.moment],
                    a: g.trimis,
                    b: g.din,
                    x: media(g.media),
                    n: g.n,
                  })
                : umple(T.TB2, { moment: NUME_MOMENT[g.moment] })}
            </li>
          ))}
        </ul>
      )}
      <p className="mt-3 text-xs text-muted-foreground">{T.TB7}</p>
      <Link
        href={`${basePath}/settings`}
        className="mt-3 inline-block text-sm font-medium underline underline-offset-2"
      >
        {T.TB8}
      </Link>
    </Card>
  );
}

export function ScorurileOmului({
  rezultate,
  participantProfileId,
}: {
  rezultate: RezultateleTestului;
  participantProfileId: string;
}) {
  return (
    <Card className="p-5" data-testid="scorurile-omului">
      <h3 className="text-base font-semibold text-foreground">{T.TS1}</h3>
      {!rezultate.areOra ? (
        <p className="mt-2 text-sm text-muted-foreground">{T.TS15}</p>
      ) : null}
      <ul className="mt-3 flex flex-col gap-1.5 text-sm">
        {momentelePornite(rezultate).map((m) => (
          <li key={m} className="flex items-center gap-3">
            <span className="flex-1 text-foreground">{NUME_MOMENT[m]}</span>
            <strong className="text-foreground">
              {scorulOmului(rezultate, participantProfileId, m)}
            </strong>
          </li>
        ))}
      </ul>
      <p className="mt-3 text-xs text-muted-foreground">{T.TB7}</p>
    </Card>
  );
}
