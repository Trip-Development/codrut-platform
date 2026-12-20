"""Textul care apare treptat (role-play) — plicul 312. Funcții pure: fără bază, fără apeluri.

`BucatiSigure` primește bucățile venite de la model și întoarce numai ce se poate arăta acum,
fără să arate ce textul final ascunde: rândurile de regie nu ies, iar la un rând `***` fluxul se
oprește definitiv (după el vine nota, la un singur apel). Bucățile trimise sunt numai
previzualizare: textul de pe ecran îl dă tot evenimentul final (`gata`), construit ca azi.
"""

from __future__ import annotations

import json
from typing import Any

from codrut.modules.practice.replica_omului import _e_rand_de_regie

# Un rând început, încă neterminat, se ține până trece de atâtea caractere (fără spațiile de la
# capete): un rând de regie sau `***` e mai scurt, deci nu poate ieși pe jumătate.
PRAG_RAND = 40


class BucatiSigure:
    def __init__(self) -> None:
        self.oprit = False
        self._rand = ""
        self._rand_inceput = False

    def adauga(self, delta: str) -> str:
        """Textul care se poate arăta acum, din bucata nouă (poate fi gol)."""
        if self.oprit or not delta:
            return ""
        iesire: list[str] = []
        rest = delta
        while rest:
            if "\n" in rest:
                bucata, rest = rest.split("\n", 1)
                terminat = True
            else:
                bucata, rest = rest, ""
                terminat = False
            if self._rand_inceput:
                # rândul a ieșit deja pe jumătate: restul lui curge direct
                iesire.append(bucata + ("\n" if terminat else ""))
                if terminat:
                    self._rand_inceput = False
                continue
            self._rand += bucata
            if terminat:
                rand, self._rand = self._rand, ""
                if rand.strip() == "***":
                    self.oprit = True
                    break
                if _e_rand_de_regie(rand):
                    continue
                iesire.append(rand + "\n")
            elif len(self._rand.strip()) > PRAG_RAND:
                iesire.append(self._rand)
                self._rand = ""
                self._rand_inceput = True
        return "".join(iesire)


def eveniment(nume: str, date: Any) -> bytes:
    """Un eveniment SSE: `event: <nume>`, `data: <JSON>` (un șir JSON gata făcut trece ca atare)."""
    text = date if isinstance(date, str) else json.dumps(date, ensure_ascii=False)
    return f"event: {nume}\ndata: {text}\n\n".encode()
