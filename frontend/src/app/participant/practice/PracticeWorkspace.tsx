"use client";

import React, { useState, useEffect, useRef } from "react";
import {
  PracticeError,
  getPracticeConsent,
  givePracticeConsent,
  startPracticeSession,
  submitPracticeTurn,
  submitPracticeTurnTreptat,
  endPracticeSession,
  getConversatiaNeincheiata,
  getPracticeSessionHistory,
  type PracticeConsent,
  type PracticeSession,
  type PracticeSessionDetail,
  type PracticeTurn,
  type SessionKind,
} from "@/api/practice";
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Checkbox } from "@/components/ui/checkbox";
import { Textarea } from "@/components/ui/textarea";
import { MicIcon, MicOffIcon, Loader2Icon } from "lucide-react";
import { useVoiceToText } from "@/hooks/useVoiceToText";
import { ButonulConversatiei, RandulVocii } from "@/components/voce/ButonulConversatiei";
import { useConversatiaCuVoce } from "@/components/voce/useConversatiaCuVoce";
import { useVoceActiva } from "@/components/voce/useVoceActiva";
import {
  PAUZA_INAINTE_DE_MICROFON_MS,
  eroareCareOpresteModul,
  textulDeTrimis,
  trebuieSaAsculte,
} from "@/components/voce/bucla-microfonului";
import { textPuncteCastigate } from "../texte-177";
import { LoadingStatus } from "@/components/shell/route-loading";
import { formatRomanianDateTime } from "@/utils/date-format";
import { ObiectivulCurent } from "../obiectiv/ObiectivulCurent";
import { CartonasulTestului } from "../test-cunostinte/CartonasulTestului";

// Replica omului intra in fir IMEDIAT ce apasa trimite — plicul 83, cerinta lui Andrei.
//
// Pana acum caseta se golea la trimitere, dar replica aparea in fir abia dupa raspunsul
// serverului: cat se astepta replica lui Cody, textul omului nu era nicaieri pe ecran — nici
// la scris, nici la microfon. Acum sta in fir de la inceput; la raspuns e inlocuita cu replica
// salvata, iar la eroare e scoasa si textul se intoarce in caseta, ca inainte.
function replicaInAsteptare(sessionId: string, text: string): PracticeTurn {
  const acum = new Date().toISOString();
  return {
    id: `in-asteptare-${acum}`,
    sessionId,
    ordinal: 0,
    role: "participant",
    text,
    createdAt: acum,
    expiresAt: acum,
  };
}

// Plicul 320: cheia unei ture (16–64 de litere, cifre și cratime).
function cheieNoua(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") return crypto.randomUUID();
  return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`.padEnd(16, "0");
}

const PRACTICE_OPTIONS: {
  kind: SessionKind;
  title: string;
  subtitle: string;
  description: string;
  disabled?: boolean;
}[] = [
  {
    kind: "roleplay",
    title: "Role-Play",
    subtitle: "Simulare de conversație",
    description: "Exersează o discuție dificilă într-un rol concret cu un interlocutor provocator.",
  },
  {
    kind: "knowledge",
    title: "Verificăm cât ai reținut",
    subtitle: "Verificare cunoștințe",
    description: "Răspunde la întrebări practice despre concepte, tehnici și tipare de comunicare.",
  },
  {
    kind: "coaching",
    title: "Facem strategia",
    subtitle: "Coaching pe situație reală",
    description: "Analizăm o situație reală din echipa ta și pregătim abordarea optimă.",
  },
  {
    kind: "research",
    title: "Cercetare",
    subtitle: "Explorare ghidată",
    description: "Explorare aprofundată a materialelor de curs (în dezvoltare).",
    disabled: true,
  },
];

/**
 * Ce scrie pe ecran cand serverul refuza pornirea unei sesiuni.
 *
 * Plafonul zilnic nu e cod stricat, e o setare — dar pana la plicul 35 omul apasa si
 * primea acelasi text generic, deci parea ca aplicatia s-a blocat. Acum spune cate
 * sesiuni are pe zi, cate a facut, si ca numaratoarea se reia maine.
 *
 * Cand Cody e oprit pe proiect, textul de pe ecran e al lui Andrei (30 sept,
 * [text-stingere]): "Cody e în pauză. Revine în curând." — nu engleza serverului.
 */
function mesajDeRefuz(err: unknown): string {
  if (err instanceof PracticeError && err.code === "practice_daily_limit") {
    const peZi = Number(err.details.max_sessions_per_day);
    const facute = Number(err.details.sessions_today);
    const cate = Number.isFinite(peZi)
      ? `Ai ${peZi} ${peZi === 1 ? "sesiune" : "sesiuni"} pe zi pe acest program`
      : "Ai atins numărul de sesiuni pe zi al acestui program";
    const consumate = Number.isFinite(facute) ? `, iar azi ai făcut ${facute}` : "";
    return (
      `Ai ajuns la limita de sesiuni pe ziua de azi. ${cate}${consumate}. ` +
      "Numărătoarea se reia mâine. Dacă ai nevoie de mai multe, cere-i trainerului " +
      "să ridice limita din fila Setări a proiectului."
    );
  }
  if (err instanceof PracticeError && err.code === "practice_not_enabled") {
    return "Cody e în pauză. Revine în curând.";
  }
  if (err instanceof Error) return err.message;
  return "Nu am putut porni sesiunea de practică";
}

/**
 * Sinteza, taiata in secțiunile ei.
 *
 * Modelul scrie titluri de markdown — `##Concluzie`, `##Recomandări`, uneori chiar
 * fara spatiu dupa diez — iar caseta le arata literal, cu diez cu tot. Aplicatia nu are
 * bibliotecă de markdown, si nu merita adusa una pentru doua titluri: se taie in
 * sectiuni adevarate, cu titlurile scrise ca titluri.
 *
 * Ce nu e sub niciun titlu ramane in prima sectiune, fara titlu — asa nu se pierde text
 * daca modelul scrie altfel decat ne asteptam.
 */
function taieSinteza(text: string): { titlu: string | null; corp: string }[] {
  const bucati = text.split(/^\s*#{1,6}\s*(.+?)\s*$/gm);
  const sectiuni: { titlu: string | null; corp: string }[] = [];

  const inceput = bucati[0]?.trim();
  if (inceput) sectiuni.push({ titlu: null, corp: inceput });

  for (let i = 1; i < bucati.length; i += 2) {
    const titlu = bucati[i]?.trim();
    const corp = bucati[i + 1]?.trim() ?? "";
    if (titlu || corp) sectiuni.push({ titlu: titlu || null, corp });
  }

  return sectiuni.length > 0 ? sectiuni : [{ titlu: null, corp: text.trim() }];
}

/** Ce se pune in caseta cand omul apasa „Vreau sa spun eu tema". Nu se trimite singur. */
const INCEPUT_ALTA_TEMA = "Vreau să exersăm altceva: ";

/** Ce se trimite cand omul apasa „Da, hai". */
const CONFIRMARE = "Da, hai.";

// Plicul 247: cât de des întreabă ecranul dacă a venit nota și cât o așteaptă.
const PAS_NOTA_MS = 2000;
const CAT_ASTEPTAM_NOTA_MS = 45000;

/**
 * Sub care replica a lui Cody apar cele doua butoane de pornire.
 *
 * Pana la plicul 45, prima replica era un salut plus „Cum iti merge ziua?", iar modelul
 * trebuia sa JUDECE singur cand s-au terminat politeturile si sa intre in scena. Masurat:
 * reusea in 2 din 6 porniri. Acum prima replica intreaba direct daca e gata, iar
 * confirmarea omului e semnalul.
 *
 * Deci butoanele stau sub PRIMA replica a lui Cody — cea care pune intrebarea — nu sub
 * cea care porneste scena, cum erau la plicul 40.
 *
 * Regula ramane deterministă, fara ghicit dupa continut:
 *   role-play  ·  replica e a lui Cody  ·  e ultima din transcript
 *   ·  omul n-a scris inca nimic
 *
 * Ultima conditie le si face sa dispara, cum omul scrie sau apasa orice.
 */
function aratButoaneleDePornire(
  kind: SessionKind,
  turns: PracticeTurn[],
  turn: PracticeTurn,
): boolean {
  if (kind !== "roleplay") return false;
  if (turn.role !== "actor") return false;
  if (turns[turns.length - 1] !== turn) return false;
  return turns.every((t) => t.role !== "participant");
}


export function PracticeWorkspace({
  projectId,
  quizEnabled = false,
  obiectivHref,
  testHref,
}: {
  projectId?: string | null;
  /** Unde își alege omul obiectivul — plicul 232. Fără el, ecranul e cel de dinainte. */
  obiectivHref?: string;
  /** Pagina testului de cunoștințe — plicul 282-A. Fără ea, ecranul e cel de dinainte. */
  testHref?: string;
  /**
   * „Verificăm cât ai reținut" e aprins pe proiectul ăsta? — plicul 128, partea E.
   *
   * Stins la orice proiect până îl aprinde trainerul: quizul e al cursurilor, nu al team
   * coachingului, unde nu predă nimeni nimic. Stins, arată exact ca „Cercetare" — se vede,
   * nu se poate apăsa. Refuzul adevărat stă în backend (`quiz_not_enabled`); ăsta e doar ca
   * omul să nu apese degeaba.
   */
  quizEnabled?: boolean;
}) {
  const [selectedKind, setSelectedKind] = useState<SessionKind>("roleplay");
  // Daca quizul se stinge cat omul e pe ecran, alegerea lui nu are voie sa ramana acolo —
  // altfel apasa „Incepe conversatia" si primeste un refuz de la server.
  useEffect(() => {
    if (!quizEnabled && selectedKind === "knowledge") setSelectedKind("roleplay");
  }, [quizEnabled, selectedKind]);
  const [session, setSession] = useState<PracticeSession | null>(null);
  const [turns, setTurns] = useState<PracticeTurn[]>([]);
  const [inputText, setInputText] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [isEnding, setIsEnding] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  // „Inapoi" duce la alegerea modului FARA sa inchida sesiunea. Sesiunea ramane in
  // stare si pe server; omul se poate intoarce la ea din bannerul de sus.
  const [arataAlegerea, setArataAlegerea] = useState(false);
  // Acordul la prima intrare — plicul 139. `null` cât se încarcă sau dacă n-a putut fi citit:
  // atunci ecranul nu arată nimic în plus, iar serverul tot refuză ședința fără acord.
  const [acord, setAcord] = useState<PracticeConsent | null>(null);
  const [bifat, setBifat] = useState(false);
  useEffect(() => {
    if (!projectId) return;
    let anulat = false;
    getPracticeConsent(projectId)
      .then((a) => {
        if (!anulat) setAcord(a);
      })
      .catch(() => {
        if (!anulat) setAcord(null);
      });
    return () => {
      anulat = true;
    };
  }, [projectId]);
  const acordLipsa = acord !== null && !acord.acordat;
  // Conversația neîncheiată cu care revine omul — plicul 209. O eroare la citire nu blochează
  // nimic: ecranul rămâne ca înainte.
  const [neincheiata, setNeincheiata] = useState<PracticeSessionDetail | null>(null);
  useEffect(() => {
    if (!projectId) return;
    let anulat = false;
    getConversatiaNeincheiata(projectId)
      .then((c) => {
        if (!anulat) setNeincheiata(c);
      })
      .catch(() => {
        if (!anulat) setNeincheiata(null);
      });
    return () => {
      anulat = true;
    };
  }, [projectId]);

  const messagesEndRef = useRef<HTMLDivElement>(null);
  // Plicul 320: tura plecată pe drumul treptat și neterminată; aceeași replică, retrimisă, pleacă
  // cu aceeași cheie, iar serverul o dă pe cea salvată în loc s-o salveze a doua oară.
  const trimitereNeterminata = useRef<{ sesiune: string; text: string; cheie: string } | null>(null);

  // Plicul 247: nota vine în fundal. Cât o replică a lui Cody are `evaluareVine`, ecranul
  // întreabă serverul la 2 s, pe ruta istoricului, cel mult 45 s de la prima întrebare pentru
  // replica aceea; momentul primei întrebări se ține pe `id` și nu se repornește la fiecare
  // schimbare a replicilor. Caseta nu se blochează cât vine nota.
  const primaIntrebareNota = useRef<Map<string, number>>(new Map());
  const areNotaInLucru = turns.some((t) => t.evaluareVine === true);
  useEffect(() => {
    const sesiune = session?.id;
    if (!sesiune || !areNotaInLucru) return;
    let oprit = false;
    let ceas: ReturnType<typeof setTimeout> | undefined;
    const pas = async () => {
      let venite: PracticeTurn[] | null = null;
      try {
        venite = (await getPracticeSessionHistory(sesiune)).turns;
      } catch {
        venite = null; // se încearcă iar la pasul următor
      }
      if (oprit) return;
      const acum = Date.now();
      setTurns((curente) => {
        let schimbat = false;
        const noi = curente.map((t) => {
          if (t.evaluareVine !== true) return t;
          if (!primaIntrebareNota.current.has(t.id)) primaIntrebareNota.current.set(t.id, acum);
          const deLaServer = venite?.find((v) => v.id === t.id);
          if (
            deLaServer &&
            (deLaServer.text !== t.text ||
              (deLaServer.evaluareVine === true) !== t.evaluareVine ||
              (deLaServer.voce ?? []).join() !== (t.voce ?? []).join())
          ) {
            schimbat = true;
            // Plicul 278-A: și `voce`, altfel nota sosită n-ar intra în coada vocii.
            return {
              ...t,
              text: deLaServer.text,
              evaluareVine: deLaServer.evaluareVine === true,
              voce: deLaServer.voce,
            };
          }
          if (acum - (primaIntrebareNota.current.get(t.id) ?? acum) >= CAT_ASTEPTAM_NOTA_MS) {
            schimbat = true;
            return { ...t, evaluareVine: false };
          }
          return t;
        });
        return schimbat ? noi : curente;
      });
      if (!oprit) ceas = setTimeout(pas, PAS_NOTA_MS);
    };
    ceas = setTimeout(pas, PAS_NOTA_MS);
    return () => {
      oprit = true;
      if (ceas) clearTimeout(ceas);
    };
  }, [session?.id, areNotaInLucru]);
  // Ca „Vreau alta tema" sa poata pune cursorul la capatul textului pregatit.
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const cursorDupaMicrofon = useRef(false);

  // Plicul 278-B: `MediaRecorder.onstop` ține închiderea din clipa pornirii microfonului, deci
  // transcrierea citește modul, căsuța și trimiterea din ref-uri ținute la zi la fiecare randare.
  const modulPornitRef = useRef(false);
  const casetaRef = useRef("");
  const trimiteRef = useRef<
    (e?: React.FormEvent, textDirect?: string, optiuni?: { inapoiInCaseta?: boolean }) => Promise<void>
  >(async () => {});
  const opresteTotRef = useRef<() => void>(() => {});
  const startListeningRef = useRef<() => void>(() => {});
  // „Runda” = ultima replică a lui Cody. În runda asta microfonul a pornit deja singur (ref, pus
  // sincron cu ceasul de 300 ms) sau s-a oprit pe „Nu s-a auzit nimic”/o eroare (stare).
  const rundaRef = useRef<string | null>(null);
  const rundaPornitaRef = useRef<string | null>(null);
  const [rundaOprita, setRundaOprita] = useState<string | null>(null);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  };

  useEffect(() => {
    scrollToBottom();
  }, [turns, isLoading]);

  const handleStartSession = async (kind?: SessionKind, peObiectiv?: boolean) => {
    if (!projectId) {
      setErrorMsg("Nu a fost selectat niciun proiect activ.");
      return;
    }
    setIsLoading(true);
    setErrorMsg(null);
    try {
      if (acord && !acord.acordat) {
        setAcord(await givePracticeConsent(projectId, acord.amprenta));
      }
      const newSession = await startPracticeSession({
        projectId,
        kind: kind ?? selectedKind,
        ...(peObiectiv ? { peObiectiv: true } : {}),
      });
      setSession(newSession);
      // Cody vorbeste primul. Cand modelul n-a raspuns, `firstTurn` e null si ecranul
      // ramane cel gol de pana acum — sesiunea nu se pierde pentru o replica ratata.
      setTurns(newSession.firstTurn ? [newSession.firstTurn] : []);

    } catch (err: unknown) {
      setErrorMsg(mesajDeRefuz(err));
    } finally {
      setIsLoading(false);
    }
  };

  // `textDirect` exista pentru butonul „Da, hai": trimite fara sa atinga caseta, nici la reusita,
  // nici la eroare — ce scrisese omul ramane acolo (plicul 179).
  // Plicul 278-B: `inapoiInCaseta` = replica dictată în modul 🎧; nu se pierde niciodată: dacă nu
  // poate pleca acum sau trimiterea pică, textul se pune înapoi în căsuță.
  const handleSendMessage = async (
    e?: React.FormEvent,
    textDirect?: string,
    optiuni?: { inapoiInCaseta?: boolean },
  ) => {
    if (e) e.preventDefault();
    const brut = textDirect ?? inputText;
    const dinCaseta = textDirect === undefined;
    if (!session || !brut.trim() || isLoading || session.state !== "open") {
      if (optiuni?.inapoiInCaseta && brut.trim()) setInputText(brut.trim());
      return;
    }
    // Plicul 278-B, hotărârea 12: o trimitere de mână cât microfonul ascultă, pornește sau
    // transcrie, cu 🎧 pornit, aruncă întâi înregistrarea.
    if (modulPornitRef.current && !optiuni?.inapoiInCaseta) renunta();

    const textToSend = brut.trim();
    if (dinCaseta) setInputText("");
    setIsLoading(true);
    setErrorMsg(null);
    const provizorie = replicaInAsteptare(session.id, textToSend.trim());
    setTurns((prev) => [...prev, provizorie]);
    // Plicul 313: bula provizorie a personajului, care crește cu fiecare bucată (numai role-play,
    // cu textul treptat aprins pe server). Fără voce: coada vocii pornește de la rândul final.
    const idPersonaj = `treptat-${provizorie.id}`;
    const adaugaBucata = (bucata: string) =>
      setTurns((prev) => {
        const i = prev.findIndex((turn) => turn.id === idPersonaj);
        if (i === -1) {
          return [
            ...prev,
            {
              id: idPersonaj,
              sessionId: provizorie.sessionId,
              ordinal: 0,
              role: "actor" as const,
              text: bucata,
              createdAt: provizorie.createdAt,
              expiresAt: provizorie.expiresAt,
              voce: [],
              evaluareVine: false,
            },
          ];
        }
        const next = [...prev];
        next[i] = { ...next[i], text: next[i].text + bucata };
        return next;
      });
    const faraProvizorii = (prev: PracticeTurn[]) =>
      prev.filter((turn) => turn.id !== provizorie.id && turn.id !== idPersonaj);

    const treptat = session.textTreptat === true && session.kind === "roleplay";
    if (treptat) {
      const veche = trimitereNeterminata.current;
      if (veche?.sesiune !== session.id || veche.text !== textToSend) {
        trimitereNeterminata.current = { sesiune: session.id, text: textToSend, cheie: cheieNoua() };
      }
    }

    try {
      const turnRes = treptat
        ? await submitPracticeTurnTreptat(
            session.id,
            textToSend,
            adaugaBucata,
            trimitereNeterminata.current?.cheie,
          )
        : await submitPracticeTurn(session.id, textToSend);
      if (treptat) trimitereNeterminata.current = null;
      setTurns((prev) => {
        const next = [...faraProvizorii(prev), turnRes.participantTurn];
        if (turnRes.actorTurn) {
          next.push(turnRes.actorTurn);
        }
        return next;
      });
      setSession((prev) =>
        prev
          ? {
              ...prev,
              state: turnRes.sessionState,
              turnCount: prev.turnCount + 1,
            }
          : null
      );
      // Plicul 332 (CI-322-2): răspunsul a închis sesiunea; vocea tace odată cu eticheta.
      if (turnRes.sessionState !== "open") opresteTot();
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Eroare la trimiterea mesajului");
      setTurns(faraProvizorii);
      if (dinCaseta || optiuni?.inapoiInCaseta) setInputText(textToSend); // restabilim textul pentru retrimitere
    } finally {
      setIsLoading(false);
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSendMessage();
    }
  };

  const [sessionSummary, setSessionSummary] = useState<string | null>(null);
  // Plicul 177: „+N puncte la …” după închidere (text propus — Andrei îl vede pe probă).
  const [puncteCastigate, setPuncteCastigate] = useState<{ competency: string; points: number }[]>([]);

  const handleEndSession = async () => {
    if (!session || isEnding) return;
    opresteTot();
    setIsEnding(true);
    setErrorMsg(null);
    try {
      const res = await endPracticeSession(session.id, {
        note: "Încheiat manual de participant",
      });
      setSession(res.session);
      // Plicul 332 (CI-332-1): 🎧 apăsat cât se pregătea evaluarea; vocea tace odată cu eticheta.
      if (res.session.state !== "open") opresteTot();
      setSessionSummary(res.summary);
      setPuncteCastigate(res.pointsEarned ?? []);
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Eroare la încheierea sesiunii");
    } finally {
      setIsEnding(false);
    }
  };

  const handleReset = () => {
    opresteTot();
    setSession(null);
    setTurns([]);
    setInputText("");
    setErrorMsg(null);
    setSessionSummary(null);
    setPuncteCastigate([]);
    setArataAlegerea(false);
  };

  /** Inapoi la alegerea modului, cu sesiunea deschisa pastrata intreaga. */
  const handleInapoiLaAlegere = () => {
    opresteTot();
    setErrorMsg(null);
    setArataAlegerea(true);
  };

  /** Inapoi in sesiunea care a ramas deschisa. */
  const handleInapoiInSesiune = () => {
    setErrorMsg(null);
    setArataAlegerea(false);
  };

  const {
    isListening,
    isTranscribing,
    error: voiceError,
    startListening,
    stopListening,
    renunta,
  } = useVoiceToText({
    onTranscript: (transcribedText) => {
      // Plicul 278-B: cu 🎧 pornit, replica dictată pleacă singură (căsuța + transcrierea).
      if (modulPornitRef.current) {
        const tot = textulDeTrimis(casetaRef.current, transcribedText);
        setInputText("");
        void trimiteRef.current(undefined, tot, { inapoiInCaseta: true });
        return;
      }
      // Plicul 176: microfonul doar scrie în casetă, la ce era deja scris; omul apasă Trimite.
      setInputText((prev) => (prev ? `${prev} ${transcribedText}` : transcribedText));
      cursorDupaMicrofon.current = true;
    },
    onError: (err, pentruOm) => {
      // Plicul 170: mesajele de microfon sunt deja scrise pentru om; „Eroare voce:" rămâne
      // numai pentru erorile tehnice neprevăzute.
      setErrorMsg(pentruOm ? err : `Eroare voce: ${err}`);
      // Plicul 278-B: fără microfon sau fără permisiune 🎧 se oprește; altfel microfonul nu mai
      // pornește singur în runda asta (fără bucle de bipuri).
      if (modulPornitRef.current) {
        if (eroareCareOpresteModul(err)) opresteTotRef.current();
        else setRundaOprita(rundaRef.current);
      }
    },
  });

  // Plicul 278-A: 🎧 conversația cu voce — apare numai dacă serverul spune că vocea e aprinsă.
  // Cât ascultă sau transcrie microfonul, Cody tace (CI-278A-6); microfonul rămâne cel de azi.
  const voceActiva = useVoceActiva();
  const conversatie = useConversatiaCuVoce({
    replici: turns,
    sursa: "replica",
    poateVorbi: !isListening && !isTranscribing,
  });

  // Plicul 278-B: oprirea modului — sunetul tace și, dacă microfonul ascultă, pornește sau
  // transcrie, înregistrarea se aruncă (CI-278B-2 d).
  const opresteTot = () => {
    if (modulPornitRef.current) renunta();
    conversatie.opreste();
  };

  useEffect(() => {
    modulPornitRef.current = conversatie.activ;
    casetaRef.current = inputText;
    trimiteRef.current = handleSendMessage;
    opresteTotRef.current = opresteTot;
    startListeningRef.current = () => {
      void startListening();
    };
  });

  // Plicul 278-B: bucla. Microfonul pornește singur o dată pe rundă, după o pauză de 300 ms.
  const ultima = turns[turns.length - 1];
  const runda = ultima && ultima.role === "actor" ? ultima.id : null;
  useEffect(() => {
    rundaRef.current = runda;
  }, [runda]);
  const porneste = trebuieSaAsculte({
    modulPornit: conversatie.activ,
    gataDeAscultat: conversatie.gataDeAscultat,
    sesiuneDeschisa: session?.state === "open" && !arataAlegerea,
    seTrimite: isLoading,
    asculta: isListening,
    transcrie: isTranscribing,
    casetaGoala: inputText.trim() === "",
    ultimaEsteACody: runda !== null,
    notaVine: ultima?.evaluareVine === true,
    opritInRunda: runda !== null && rundaOprita === runda,
    paginaVizibila: typeof document === "undefined" || document.visibilityState !== "hidden",
  });
  useEffect(() => {
    if (!porneste || runda === null || rundaPornitaRef.current === runda) return;
    rundaPornitaRef.current = runda;
    const ceas = setTimeout(() => startListeningRef.current(), PAUZA_INAINTE_DE_MICROFON_MS);
    return () => clearTimeout(ceas);
  }, [porneste, runda]);

  // Hotărârea 10: dacă vocea cade, microfonul nu rămâne deschis (pentru siguranță).
  useEffect(() => {
    if (conversatie.eroare) renunta();
  }, [conversatie.eroare, renunta]);

  // Hotărârea 11: pagina ascunsă oprește modul de tot; la fel ieșirea din pagină.
  useEffect(() => {
    const laSchimbare = () => {
      if (document.visibilityState === "hidden") opresteTotRef.current();
    };
    document.addEventListener("visibilitychange", laSchimbare);
    return () => {
      document.removeEventListener("visibilitychange", laSchimbare);
      opresteTotRef.current();
    };
  }, []);

  // Plicul 176: după microfon, cursorul în casetă, la capătul textului — abia când caseta s-a
  // deblocat (cât ascultă și transcrie e blocată, iar `focus()` n-ar face nimic). Numai după microfon.
  useEffect(() => {
    if (isListening || isTranscribing || isLoading || !cursorDupaMicrofon.current) return;
    cursorDupaMicrofon.current = false;
    const c = inputRef.current;
    if (c) {
      c.focus();
      const n = c.value.length;
      c.setSelectionRange(n, n);
    }
  }, [isListening, isTranscribing, isLoading]);

  // Ecran 1: Selecția modului și pornirea sesiunii
  if (!session || arataAlegerea) {
    const sesiuneDeschisaPusaDeoparte = session && session.state === "open";
    return (
      <div className="flex flex-col gap-6 py-4 max-w-4xl mx-auto w-full">
        {sesiuneDeschisaPusaDeoparte ? (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-primary/30 bg-primary/5 p-4">
            <div>
              <p className="text-sm font-semibold text-foreground">
                Ai o sesiune deschisă.
              </p>
              <p className="mt-0.5 text-xs text-muted-foreground">
                Nu s-a pierdut nimic. Te poți întoarce la ea oricând.
              </p>
            </div>
            <Button size="sm" onClick={handleInapoiInSesiune}>
              Întoarce-te la sesiune
            </Button>
          </div>
        ) : null}

        {session === null && neincheiata ? (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-primary/30 bg-primary/5 p-4">
            <div>
              <p className="text-sm font-semibold text-foreground">
                Ai o conversație neîncheiată.
              </p>
              <p className="mt-0.5 text-xs text-muted-foreground">
                {`Ai început-o pe ${formatRomanianDateTime(neincheiata.session.startedAt)}.`}
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Button
                size="sm"
                onClick={() => {
                  setSession(neincheiata.session);
                  setTurns(neincheiata.turns);
                  setNeincheiata(null);
                }}
              >
                Continuă
              </Button>
              <Button size="sm" variant="outline" onClick={() => setNeincheiata(null)}>
                Începe alta
              </Button>
            </div>
          </div>
        ) : null}

        {testHref && projectId ? <CartonasulTestului projectId={projectId} testHref={testHref} /> : null}

        {obiectivHref && projectId ? (
          <ObiectivulCurent
            projectId={projectId}
            obiectivHref={obiectivHref}
            blocat={isLoading || (acordLipsa && !bifat)}
            porneste={isLoading}
            onExerseaza={() => handleStartSession("roleplay", true)}
          />
        ) : null}

        <div>
          <h2 className="text-xl font-heading font-semibold text-foreground">
            Alege modul de antrenament
          </h2>
          <p className="text-sm text-muted-foreground mt-1">
            Selectează tipul de exercițiu pe care vrei să îl lucrezi astăzi cu Cody.
          </p>
        </div>

        {errorMsg && (
          <div className="p-3 text-sm rounded-md bg-destructive/10 text-destructive border border-destructive/20">
            {errorMsg}
          </div>
        )}

        {/* Acordul la prima intrare — plicul 139. Textul e al lui Andrei și vine de la server,
            cuvânt cu cuvânt; aici doar se arată. */}
        {acordLipsa && acord ? (
          <Card className="border-2 border-primary/30 bg-primary/5">
            <CardHeader className="pb-2">
              <CardTitle className="text-base font-semibold">{acord.titlu}</CardTitle>
            </CardHeader>
            <CardContent className="flex flex-col gap-3 text-sm text-foreground">
              {acord.paragrafe.map((paragraf) => (
                <p key={paragraf}>{paragraf}</p>
              ))}
              <label className="mt-1 flex items-start gap-3 font-medium" htmlFor="acord-cody">
                <Checkbox
                  id="acord-cody"
                  checked={bifat}
                  onCheckedChange={(valoare) => setBifat(valoare === true)}
                  className="mt-0.5"
                />
                <span>{acord.bifa}</span>
              </label>
            </CardContent>
          </Card>
        ) : null}

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {PRACTICE_OPTIONS.map((optiune) => {
            const opt =
              optiune.kind === "knowledge" && !quizEnabled
                ? { ...optiune, disabled: true }
                : optiune;
            const isSelected = selectedKind === opt.kind;
            return (
              <Card
                key={opt.kind}
                className={`cursor-pointer transition-all border-2 ${
                  opt.disabled
                    ? "opacity-50 cursor-not-allowed bg-muted/40 border-border"
                    : isSelected
                    ? "border-primary bg-primary/5 shadow-sm"
                    : "border-border hover:border-primary/50 bg-surface"
                }`}
                onClick={() => {
                  if (!opt.disabled) setSelectedKind(opt.kind);
                }}
              >
                <CardHeader className="pb-2">
                  <div className="flex items-center justify-between">
                    <CardTitle className="text-base font-semibold">
                      {opt.title}
                    </CardTitle>
                    {opt.disabled ? (
                      <Badge variant="outline" className="text-xs">
                        {/* „În curând" e adevărat pentru Cercetare, care chiar vine.
                            Pentru quiz e fals: nu vine nimic, trainerul pur și simplu nu
                            l-a aprins pe proiectul ăsta. Textul e al lui Andrei, 22
                            septembrie — plicul 129, partea C. */}
                        {opt.kind === "knowledge" ? "Disponibil doar la cursuri" : "În curând"}
                      </Badge>
                    ) : isSelected ? (
                      <Badge className="text-xs bg-primary text-primary-foreground">
                        Selectat
                      </Badge>
                    ) : null}
                  </div>
                  <CardDescription className="text-xs font-medium text-muted-foreground">
                    {opt.subtitle}
                  </CardDescription>
                </CardHeader>
                <CardContent className="text-xs text-muted-foreground">
                  {opt.description}
                </CardContent>
              </Card>
            );
          })}
        </div>

        <div className="mt-4 flex items-center justify-end gap-3">
          {/* Butonul gri fără niciun cuvânt l-a oprit pe Andrei pe 22 septembrie: nu avea de
              unde să știe că îi lipsește proiectul. Textul e al lui — plicul 129, partea A. */}
          {!projectId ? (
            <span className="text-sm text-muted-foreground">Alege întâi proiectul, sus.</span>
          ) : null}
          <Button
            size="default"
            className="px-6"
            disabled={isLoading || !projectId || (acordLipsa && !bifat)}
            onClick={() => handleStartSession()}
          >
            {isLoading ? "Se inițializează..." : "Începe conversația"}
          </Button>
        </div>
      </div>
    );
  }

  // Ecran 2: Conversația activă
  const activeOption = PRACTICE_OPTIONS.find((o) => o.kind === session.kind);
  // Plicul 278-A: 🎧 numai în role-play, cât sesiunea e deschisă, și numai cu vocea aprinsă.
  const aratVocea = voceActiva && session.kind === "roleplay" && session.state === "open";

  return (
    <div className="flex flex-col gap-4 max-w-4xl mx-auto w-full h-[calc(100vh-14rem)] min-h-[500px]">
      {/* Header sesiune */}
      <div className="flex items-center justify-between border-b pb-3 pt-1">
        <div className="flex items-center gap-2">
          <Badge variant="outline" className="text-xs font-semibold px-2 py-0.5">
            {activeOption?.title || session.kind}
          </Badge>
          <span className="text-xs text-muted-foreground">
            • Replica {session.turnCount} / 10
          </span>
          {/* Codul cu care Cody îl știe pe om — plicul 138. Text provizoriu, al lui Andrei de hotărât. */}
          {session.codyAlias && (
            <span className="text-xs text-muted-foreground">• Codul tău: {session.codyAlias}</span>
          )}
          {session.state === "closed" && (
            <Badge variant="destructive" className="text-xs">
              Sesiune încheiată
            </Badge>
          )}
        </div>
        <div className="flex items-center gap-2">
          {session.state === "open" ? (
            <>
              {/* Iesirea care NU inchide nimic. Pana la plicul 34 singura cale
                  afara dintr-o sesiune pornita era „Incheie sesiunea". */}
              <Button
                variant="ghost"
                size="sm"
                className="text-xs h-8"
                onClick={handleInapoiLaAlegere}
              >
                ← Înapoi
              </Button>
              <Button
                variant="outline"
                size="sm"
                className="text-xs h-8 text-destructive hover:bg-destructive/10"
                disabled={isEnding || isLoading}
                onClick={handleEndSession}
              >
                {isEnding ? "Se încheie..." : "Încheie sesiunea"}
              </Button>
            </>
          ) : (
            <>
              {/* Drumul inapoi, sus, unde se vede fara sa derulezi. Pana la plicul 36
                  statea doar in caseta de jos, dupa toata zona de conversatie. */}
              <Button
                variant="default"
                size="sm"
                className="text-xs h-8"
                onClick={handleReset}
              >
                ← Înapoi la alegerea modului
              </Button>
            </>
          )}
        </div>
      </div>

      {errorMsg && (
        <div className="p-2 text-xs rounded bg-destructive/10 text-destructive border border-destructive/20">
          {errorMsg}
        </div>
      )}

      {/* Inchiderea cere doua raspunsuri de la model — evaluatorul si rezumatul — deci
          trec cateva secunde bune. Pana la plicul 39 ecranul nu spunea nimic in timpul
          asta. Forma de asteptare e cea folosita deja in aplicatie.

          Textul e al lui Andrei, 22 septembrie (plicul 129, partea B). Cel de dinainte
          spunea „cateva secunde"; masurat la plicul 128, inchiderea a durat intre 17 si 72
          de secunde. Un text care promite mai putin decat se intampla e mai rau decat
          niciunul: omul crede ca s-a blocat ceva. */}
      {isEnding ? (
        <div>
          <LoadingStatus label="Pregătesc evaluarea ta." />
          <p className="-mt-3 mb-1 text-xs text-muted-foreground">
            Durează până la un minut.
          </p>
        </div>
      ) : null}

      {/* Container mesaje */}
      <div className="flex-1 overflow-y-auto px-1 py-2 flex flex-col gap-4">
        {turns.length === 0 && !isLoading && (
          <div className="text-center text-muted-foreground my-auto p-6 text-sm">
            {/* Textul asta se arata si cand sesiunea era inchisa, deci ecranul se
                contrazicea singur: sus scria „Sesiune încheiată", iar aici „Sesiunea
                este deschisă". */}
            {session.state === "open" ? (
              <>
                <p className="font-medium text-foreground">Sesiunea este deschisă.</p>
                <p className="text-xs mt-1">
                  Scrie un prim mesaj sau alege o situație concretă pentru a începe dialogul cu Cody.
                </p>
              </>
            ) : (
              <>
                <p className="font-medium text-foreground">
                  Sesiunea s-a încheiat fără nicio replică.
                </p>
                <p className="text-xs mt-1">
                  Nu s-a schimbat nimic. Începe alta când vrei, din butonul de sus.
                </p>
              </>
            )}
          </div>
        )}

        {turns.map((turn) => {
          const isParticipant = turn.role === "participant";
          return (
            <div
              key={turn.id || turn.ordinal}
              className={`flex flex-col ${
                isParticipant ? "items-end" : "items-start"
              }`}
            >
              <span className="text-[11px] font-medium text-muted-foreground mb-1 px-1">
                {isParticipant ? "Tu" : "Cody"}
              </span>
              <div
                className={`max-w-[85%] rounded-lg px-4 py-3 text-sm leading-relaxed whitespace-pre-wrap ${
                  isParticipant
                    ? "bg-primary text-primary-foreground rounded-br-none shadow-sm"
                    : "bg-muted/70 text-foreground border rounded-bl-none shadow-none"
                }`}
              >
                {turn.text}
              </div>
              {!isParticipant && turn.evaluareVine ? (
                <div
                  role="status"
                  className="mt-1 px-1 text-xs text-muted-foreground flex items-center gap-2"
                >
                  <span className="inline-block w-2 h-2 rounded-full bg-primary animate-pulse" />
                  <span>Nota ta este…</span>
                </div>
              ) : null}
              {aratButoaneleDePornire(session.kind, turns, turn) ? (
                <div className="mt-2 flex flex-wrap gap-2">
                  <button
                    type="button"
                    disabled={isLoading}
                    onClick={() => handleSendMessage(undefined, CONFIRMARE)}
                    className="rounded-md bg-burgundy px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50"
                  >
                    Da, hai
                  </button>
                  <button
                    type="button"
                    disabled={isLoading}
                    onClick={() => {
                      setInputText(INCEPUT_ALTA_TEMA);
                      const c = inputRef.current;
                      if (c) {
                        c.focus();
                        const n = INCEPUT_ALTA_TEMA.length;
                        c.setSelectionRange(n, n);
                      }
                    }}
                    className="rounded-md border px-3 py-1.5 text-xs font-medium hover:bg-muted disabled:opacity-50"
                  >
                    Vreau să spun eu tema
                  </button>
                </div>
              ) : null}
            </div>
          );
        })}

        {isLoading && !turns.some((turn) => turn.id.startsWith("treptat-")) && (
          <div className="flex flex-col items-start">
            <span className="text-[11px] font-medium text-muted-foreground mb-1 px-1">
              Cody
            </span>
            <div
              role="status"
              aria-live="polite"
              className="bg-muted/70 text-muted-foreground border rounded-lg rounded-bl-none px-4 py-2.5 text-xs flex items-center gap-2"
            >
              <span className="inline-block w-2 h-2 rounded-full bg-primary animate-pulse" />
              <span>Cody scrie...</span>
            </div>
          </div>
        )}

        <div ref={messagesEndRef} />
      </div>

      {/* Zona de input / sumar */}
      {session.state === "open" ? (
        <form
          onSubmit={handleSendMessage}
          className="flex flex-col gap-2 pt-2 border-t bg-background"
        >
          <div className="relative flex items-end gap-2">
            <Textarea
              ref={inputRef}
              value={inputText}
              onChange={(e) => setInputText(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder={isListening ? "Ascult... vorbește liber..." : isTranscribing ? "Se transcrie mesajul audio..." : "Scrie un mesaj... (Enter pentru a trimite, Shift+Enter pentru rând nou)"}
              rows={2}
              className={`resize-none ${aratVocea ? "pr-36" : "pr-28"} text-sm focus-visible:ring-1`}
              disabled={isLoading || isListening || isTranscribing}
            />
            <div className="absolute right-2 bottom-2 flex items-center gap-1.5">
              {aratVocea ? (
                <ButonulConversatiei
                  activ={conversatie.activ}
                  onComuta={conversatie.activ ? opresteTot : conversatie.comuta}
                />
              ) : null}
              <Button
                type="button"
                variant={isListening ? "destructive" : "outline"}
                size="sm"
                className={`h-8 w-8 p-0 rounded-full ${
                  isListening ? "animate-pulse" : ""
                }`}
                disabled={isLoading || isTranscribing}
                onClick={isListening ? stopListening : startListening}
                title={isListening ? "Oprește înregistrarea" : "Vorbește (microfon)"}
              >
                {isTranscribing ? (
                  <Loader2Icon className="size-4 animate-spin text-muted-foreground" />
                ) : isListening ? (
                  <MicOffIcon className="size-4 text-destructive-foreground" />
                ) : (
                  <MicIcon className="size-4 text-foreground" />
                )}
              </Button>

              <Button
                type="submit"
                size="sm"
                className="h-8 px-3 text-xs"
                disabled={!inputText.trim() || isLoading || isListening || isTranscribing}
              >
                Trimite
              </Button>
            </div>
          </div>
          {aratVocea ? <RandulVocii vorbeste={conversatie.vorbeste} eroare={conversatie.eroare} /> : null}
          {/* Rândul lui Andrei, cuvânt cu cuvânt — plicul 139. Numai la role-play: acolo sunt
              note, iar evaluatorul știe ce e /feedback (`evaluare.md`). */}
          {session.kind === "roleplay" ? (
            <p className="text-xs text-muted-foreground">
              Vrei să discuți nota sau evaluarea? Scrie /feedback și mesajul tău.
            </p>
          ) : null}
        </form>
      ) : (
        <div className="space-y-4 pt-3 border-t">
          {/* Drumul inapoi, primul lucru de pe ecran. Pana la plicul 34 era un link
              in subsolul unei casete, sub sinteza, si omul ramanea in transcript. */}
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border bg-surface p-4">
            <div>
              <p className="text-sm font-semibold text-foreground">
                Sesiunea s-a încheiat.
              </p>
              <p className="mt-0.5 text-xs text-muted-foreground">
                Sinteza rămâne mai jos. Poți începe alta oricând.
              </p>
              {puncteCastigate.length > 0 ? (
                <div role="status" className="mt-2 flex flex-wrap gap-2">
                  {puncteCastigate.map((p) => (
                    <span
                      key={p.competency}
                      className="rounded-full bg-success-soft px-3 py-1 text-[0.75rem] font-bold text-success-ink"
                    >
                      {textPuncteCastigate(p.competency, p.points)}
                    </span>
                  ))}
                </div>
              ) : null}
            </div>
            <Button size="sm" onClick={handleReset}>
              ← Înapoi la alegerea modului
            </Button>
          </div>

          {sessionSummary ? (
            <div className="p-4 rounded-lg border border-primary/20 bg-primary/5 text-sm space-y-3">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-foreground flex items-center gap-1.5">
                  <span>📊</span> Sinteza și Evaluarea Sesiunii
                </span>
                <Badge variant="outline" className="text-xs bg-surface">
                  Finalizat
                </Badge>
              </div>
              <div className="space-y-3 rounded border bg-surface p-3 font-sans text-xs leading-relaxed text-foreground">
                {taieSinteza(sessionSummary).map((sectiune, i) => (
                  <section key={i}>
                    {sectiune.titlu ? (
                      <h4 className="mb-1 text-sm font-semibold text-foreground">
                        {sectiune.titlu}
                      </h4>
                    ) : null}
                    <p className="whitespace-pre-wrap">{sectiune.corp}</p>
                  </section>
                ))}
              </div>
            </div>
          ) : (
            /* Sesiunea s-a închis fără evaluare — plicul 129, partea E.3. Se întâmplă când
               plafonul de buget al programului se atinge chiar la închidere.

               Textul e al lui Andrei, cuvânt cu cuvânt (plicul 131). La 129 pusesem un text
               neutru, al meu, și îl predasem ca să-l aleagă el. */
            <div className="p-3 text-center text-xs text-muted-foreground bg-muted/20 rounded">
              Sesiunea s-a încheiat, dar evaluarea nu s-a putut face acum. Spune-i trainerului tău.
            </div>
          )}

          <div className="p-3 text-center text-xs text-muted-foreground bg-muted/20 rounded">
            Această sesiune de practică a fost încheiată.{" "}
            <button
              onClick={handleReset}
              className="text-primary underline font-medium hover:opacity-80 ml-1"
            >
              Începe o sesiune nouă
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
