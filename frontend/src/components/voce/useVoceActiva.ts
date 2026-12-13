"use client";

import { useEffect, useState } from "react";
import { getVoceStare } from "@/api/practice";

/** 🎧 apare numai dacă serverul spune că vocea e aprinsă (plicul 278-A); orice eroare = nu. */
export function useVoceActiva(): boolean {
  const [activa, setActiva] = useState(false);
  useEffect(() => {
    let viu = true;
    Promise.resolve()
      .then(() => getVoceStare())
      .then((v) => viu && setActiva(v === true))
      .catch(() => viu && setActiva(false));
    return () => {
      viu = false;
    };
  }, []);
  return activa;
}
