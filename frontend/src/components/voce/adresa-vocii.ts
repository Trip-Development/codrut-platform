// Plicul 278-A: ecranul cere bucata `nr` a unei replici; serverul hotărăște ce se citește.
// Browserul nu trimite niciun text, numai id-ul replicii și numărul bucății.
export type RolVoce = "scena" | "personaj" | "profesor";

export function urlVoce(sursa: "replica" | "replica-zilei", id: string, nr: number): string {
  return `/api/practice/voce/${sursa}/${encodeURIComponent(id)}/${nr}`;
}
