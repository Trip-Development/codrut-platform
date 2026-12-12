import { getParticipantSession } from "@/api/auth-server";
import { getParticipantWorkspaceSummary } from "@/api/participants";
import { getServerApiRequestOptions } from "@/api/server-request";
import { AppShell } from "@/components/shell/app-shell";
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
import { PracticeWorkspace } from "./PracticeWorkspace";
import { CartonasulReplicaZilei } from "../replica-zilei/CartonasulReplicaZilei";
import { participantAccountContexts } from "../proiectele-contului";

export default async function ParticipantPracticePage({
  searchParams,
}: {
  searchParams: Promise<ParticipantRouteSearchParams>;
}) {
  const routeParams = await searchParams;
  const requestOptions = await getServerApiRequestOptions();
  const [participant, summary] = await Promise.all([
    getParticipantSession(),
    getParticipantWorkspaceSummary(
      participantWorkspaceRequestOptions(requestOptions.headers, routeParams),
    ),
  ]);

  // plicul 166 A4: numele din profil, niciodată cel făcut din adresă
  const name = participantDisplayName(summary);
  const scopeParams = participantScopeParams(summary);
  const projectType = participantActiveProjectType(summary);
  // „Verificăm cât ai reținut" se aprinde pe proiect — plicul 128, partea E. Îl căutăm pe
  // proiectul ales; dacă nu se găsește, rămâne stins, ca la orice proiect neconfigurat.
  const quizEnabled = summary.contexts
    .flatMap((context) => context.projects ?? [])
    .some((project) => project.id === summary.projectId && project.quizEnabled === true);

  const contexteCont = await participantAccountContexts(requestOptions.headers, routeParams, summary.contexts);
  return (
    <AppShell
      audience="participant"
      eyebrow="Antrenament cu Cody"
      title="Conversație de practică"
      description="Exersează comunicarea asertivă și feedbackul în scenarii simulate cu inteligență artificială"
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
      <>
        {summary.projectId ? (
          <CartonasulReplicaZilei
            projectId={summary.projectId}
            href={participantScopedHref("/participant/replica-zilei", scopeParams)}
          />
        ) : null}
        <PracticeWorkspace
          projectId={summary.projectId}
          quizEnabled={quizEnabled}
          obiectivHref={participantScopedHref("/participant/obiectiv", scopeParams)}
          testHref={participantScopedHref("/participant/test-cunostinte", scopeParams)}
        />
      </>
    </AppShell>
  );
}
