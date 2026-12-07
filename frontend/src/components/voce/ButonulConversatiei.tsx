"use client";

import { HeadphonesIcon } from "lucide-react";
import { Button } from "@/components/ui/button";
import { TEXTE_VOCE } from "./texte-voce";

/** 🎧 — pornește / oprește conversația cu voce (plicul 278-A). Același aspect ca 🎤 de lângă el. */
export function ButonulConversatiei({
  activ,
  onComuta,
  dezactivat = false,
  className = "h-8 w-8",
}: {
  activ: boolean;
  onComuta: () => void;
  dezactivat?: boolean;
  className?: string;
}) {
  const eticheta = activ ? TEXTE_VOCE.opreste : TEXTE_VOCE.porneste;
  return (
    <Button
      type="button"
      variant={activ ? "default" : "outline"}
      size="sm"
      className={`${className} p-0 rounded-full`}
      aria-pressed={activ}
      aria-label={eticheta}
      title={eticheta}
      disabled={dezactivat}
      onClick={onComuta}
    >
      <HeadphonesIcon className={`size-4 ${activ ? "" : "text-foreground"}`} />
    </Button>
  );
}

/** Rândul mic de sub căsuță: „Voce generată de AI” mereu, plus ce face vocea acum. */
export function RandulVocii({ vorbeste, eroare }: { vorbeste: boolean; eroare: string | null }) {
  return (
    <p className="text-[11px] text-muted-foreground">
      {TEXTE_VOCE.eticheta}
      <span role="status" aria-live="polite" className="ml-2">
        {eroare ?? (vorbeste ? TEXTE_VOCE.vorbeste : "")}
      </span>
    </p>
  );
}
