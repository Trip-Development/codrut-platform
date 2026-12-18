import { getParticipantSession } from "@/api/auth-server";
import { getParticipantWorkspaceSummary } from "@/api/participants";
import { getServerApiRequestOptions } from "@/api/server-request";
import { AppShell } from "@/components/shell/app-shell";
import { TEXTE_TEST } from "@/app/trainer/projects/[projectId]/settings/texte-test";
import { ParticipantContextSelector } from "../ParticipantContextSelector";
import {
  participantActiveHref,
  participantScopeParams,
  participantScopedHref,
  participantActiveProjectType,
  participantDisplayName,
  participantScopedNavItems,
  participantWorkspaceRequestOptions,
  type ParticipantRouteSearchParams,
} from "../participant-context";
import { participantAccountContexts } from "../proiectele-contului";
import { TEXTE as TEXTE_OBIECTIV } from "../obiectiv/texte";
import { Corectura } from "./Corectura";
import { TestulDeCunostinte } from "./TestulDeCunostinte";

// Plicul 282-A: testul de cunoștințe al omului. Ruta stă sub /participant, deci e păzită de
// middleware și de participant/layout.tsx, ca toate paginile omului (ca la 232).
export default async function ParticipantTestCunostintePage({
  searchParams,
}: {
  searchParams: Promise<ParticipantRouteSearchParams & { vezi?: string | string[] }>;
}) {
  const routeParams = await searchParams;
  const requestOptions = await getServerApiRequestOptions();
  const [participant, summary] = await Promise.all([
    getParticipantSession(),
    getParticipantWorkspaceSummary(
      participantWorkspaceRequestOptions(requestOptions.headers, routeParams),
    ),
  ]);

  const name = participantDisplayName(summary);
  const scopeParams = participantScopeParams(summary);
  const projectType = participantActiveProjectType(summary);
  const contexteCont = await participantAccountContexts(requestOptions.headers, routeParams, summary.contexts);
  const inapoiHref = participantScopedHref("/participant/practice", scopeParams);
  const testHref = participantScopedHref("/participant/test-cunostinte", scopeParams);
  const projectId = summary.projectId ?? "";
  const corectura = routeParams.vezi === "corectura";

  return (
    <AppShell
      audience="participant"
      eyebrow={TEXTE_OBIECTIV.T12.eyebrow}
      title={TEXTE_TEST.TS1}
      navItems={participantScopedNavItems(scopeParams, { projectType, contexts: contexteCont })}
      activeHref={participantActiveHref("/participant/practice", scopeParams)}
      userLabel={name.split(" ")[0]}
      session={participant}
      sidebarTop={
        <ParticipantContextSelector
          contexts={contexteCont}
          selectedProfileId={summary.participantProfileId}
          selectedProjectId={summary.projectId}
        />
      }
    >
      <div className="flex flex-col gap-4">
        {projectId ? (
          corectura ? (
            <Corectura projectId={projectId} />
          ) : (
            <TestulDeCunostinte projectId={projectId} testHref={testHref} />
          )
        ) : null}
        <a href={inapoiHref} className="text-sm text-primary underline-offset-4 hover:underline">
          {TEXTE_OBIECTIV.T19}
        </a>
      </div>
    </AppShell>
  );
}
