"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { urlVoce } from "./adresa-vocii";
import { deLaCe, urmatoareaBucata, type ReplicaPentruVoce } from "./coada-vocii";
import { creeazaDifuzorul, type Difuzorul } from "./difuzorul";
import { TEXTE_VOCE } from "./texte-voce";

type Sursa = "replica" | "replica-zilei";

/**
 * Conversația cu voce, partea A (plicul 278-A): 🎧 pornit citește replicile lui Cody pe măsură ce
 * vin; a doua atingere oprește. Starea stă numai în memoria paginii (nimic ținut minte în browser).
 * `poateVorbi` (CI-278A-6): cât ascultă sau transcrie microfonul, Cody tace; bucata întreruptă
 * rămâne socotită citită și modul rămâne pornit.
 */
export function useConversatiaCuVoce({
  replici,
  sursa,
  poateVorbi = true,
}: {
  replici: ReplicaPentruVoce[];
  sursa: Sursa;
  poateVorbi?: boolean;
}) {
  const difuzorRef = useRef<Difuzorul | null>(null);
  const difuzor = useCallback((): Difuzorul => {
    if (!difuzorRef.current) difuzorRef.current = creeazaDifuzorul();
    return difuzorRef.current;
  }, []);
  const [activ, setActiv] = useState(false);
  const [vorbeste, setVorbeste] = useState(false);
  const [eroare, setEroare] = useState<string | null>(null);
  const [curent, setCurent] = useState<string | null>(null);
  const activRef = useRef(false);
  const citite = useRef<Set<string>>(new Set());
  const incalzite = useRef<Set<string>>(new Set());
  const dela = useRef(0);
  const generatie = useRef(0);
  const repliciRef = useRef(replici);
  useEffect(() => {
    repliciRef.current = replici;
  }, [replici]);

  const opreste = useCallback(() => {
    generatie.current += 1;
    difuzorRef.current?.opreste();
    activRef.current = false;
    citite.current = new Set();
    incalzite.current = new Set();
    setActiv(false);
    setVorbeste(false);
    setCurent(null);
  }, []);

  // Hotărârea 18: cât sună o bucată, următoarea deja cunoscută se pregătește pe server.
  const incalzeste = useCallback(() => {
    const urm = urmatoareaBucata(repliciRef.current, citite.current, dela.current);
    if (urm.fel !== "citeste") return;
    const cheie = `${urm.id}:${urm.nr}`;
    if (incalzite.current.has(cheie)) return;
    incalzite.current.add(cheie);
    fetch(urlVoce(sursa, urm.id, urm.nr), { credentials: "same-origin" })
      .then((r) => r.blob())
      .catch(() => {});
  }, [sursa]);

  const asculta = useCallback(
    (cheie: string, sunet: Promise<void>, gen: number) => {
      setCurent(cheie);
      setVorbeste(true);
      incalzeste();
      sunet.then(
        () => {
          if (gen !== generatie.current) return;
          setVorbeste(false);
          setCurent(null);
        },
        (err: unknown) => {
          if (gen !== generatie.current) return;
          if (err instanceof Error && err.message === "oprit") {
            setVorbeste(false);
            setCurent(null);
            return;
          }
          opreste();
          setEroare(TEXTE_VOCE.nuMerge);
        },
      );
    },
    [incalzeste, opreste],
  );

  // Se pune DIRECT pe `onClick`: fără niciun `await` înainte de `play()`.
  const comuta = useCallback(() => {
    if (activRef.current) {
      opreste();
      return;
    }
    setEroare(null);
    const gen = (generatie.current += 1);
    citite.current = new Set();
    incalzite.current = new Set();
    dela.current = deLaCe(replici);
    const prima = urmatoareaBucata(replici, citite.current, dela.current);
    activRef.current = true;
    setActiv(true);
    if (prima.fel === "citeste") {
      const cheie = `${prima.id}:${prima.nr}`;
      citite.current.add(cheie);
      asculta(cheie, difuzor().deblocheaza(urlVoce(sursa, prima.id, prima.nr)), gen);
    } else {
      difuzor()
        .deblocheaza()
        .catch(() => {});
    }
  }, [asculta, difuzor, opreste, replici, sursa]);

  useEffect(() => {
    if (!activ || curent !== null || !poateVorbi) return;
    const urm = urmatoareaBucata(replici, citite.current, dela.current);
    if (urm.fel !== "citeste") return;
    const cheie = `${urm.id}:${urm.nr}`;
    citite.current.add(cheie);
    asculta(cheie, difuzor().canta(urlVoce(sursa, urm.id, urm.nr)), generatie.current);
  }, [activ, curent, poateVorbi, replici, sursa, asculta, difuzor]);

  // Cât ascultă microfonul, Cody tace (bucata întreruptă rămâne citită).
  useEffect(() => {
    if (!poateVorbi && curent !== null) difuzorRef.current?.opreste();
  }, [poateVorbi, curent]);

  useEffect(
    () => () => {
      generatie.current += 1;
      difuzorRef.current?.opreste();
    },
    [],
  );

  const gataDeAscultat =
    activ && !vorbeste && urmatoareaBucata(replici, citite.current, dela.current).fel === "gata";

  return { activ, vorbeste, eroare, gataDeAscultat, comuta, opreste };
}
