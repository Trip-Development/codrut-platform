import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import PrivacyPage from "./page";

describe("PrivacyPage", () => {
  it("truthfully explains the active archive and privacy lifecycle", () => {
    render(<PrivacyPage />);

    expect(screen.getByText("Actualizat la 18 decembrie 2026")).toBeTruthy();
    expect(screen.getByText(/contactul poate fi restaurat din Arhivă timp de 30 de zile/i)).toBeTruthy();
    expect(screen.getByText(/datele directe de contact și legăturile cu campaniile sunt șterse automat/)).toBeTruthy();
    expect(screen.getByText(/După ștergerea datelor directe pot rămâne numai marcaje codificate/)).toBeTruthy();
    expect(screen.getByText(/Fiecare marcaj păstrat are o dată de revizuire în cel mult 12 luni/)).toBeTruthy();
    expect(screen.queryByText(/nu este încă activă|va fi pornită|După activarea procesului/i)).toBeNull();
    expect(screen.getByRole("link", { name: "andrei@andreivacaru.ro" })).toBeTruthy();
    expect(screen.queryByText(/provider_message_fingerprint|tombstone|hash/i)).toBeNull();
  });

  it("arată secțiunea despre asistentul de exersare, după «Scop și acces»", () => {
    const { container } = render(<PrivacyPage />);
    const pagina = within(container);

    expect(pagina.getAllByRole("heading", { level: 2 }).map((h) => h.textContent)).toEqual([
      "Date prelucrate",
      "Scop și acces",
      "Asistentul de exersare Cody",
      "Păstrare și furnizori",
      "Drepturile tale",
    ]);
    expect(pagina.getByText("Ce scrii în conversațiile cu Cody e trimis, sub un cod și fără numele tău, serviciului de inteligență artificială Google, cu prelucrare în Uniunea Europeană. Când acesta răspunde greu, același text poate fi trimis și serviciului Claude al firmei Anthropic, care îl poate prelucra în afara Uniunii Europene, inclusiv în Statele Unite.")).toBeTruthy();
    expect(pagina.getByText("Anthropic nu folosește aceste texte la antrenarea modelelor sale și nu le păstrează după răspuns. Excepție fac cazurile cerute de lege și cele semnalate de sistemele sale automate de siguranță, când textele pot fi păstrate până la 2 ani.")).toBeTruthy();
    expect(pagina.getByText("Conversațiile sunt păstrate în aplicație pe durata programului și sunt șterse la finalul acestuia. Compania ta vede numai rezultate de grup, fără nume.")).toBeTruthy();
  });
});
