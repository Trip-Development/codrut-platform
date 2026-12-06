"""Un test de cunoștințe INVENTAT, pentru testele plicului 279 (nu e test pytest).

Curs inventat, texte inventate, niciun nume de om. Are diacritice în ambele forme: „ș”/„ț” cu
virgulă peste tot și o variantă cu „ş” sedilă la întrebarea 2, ca testele să vadă că textul intră
în bază exact cum e în fișier.
"""

from __future__ import annotations

import copy
import json
import uuid
from typing import Any


def cheie_noua() -> str:
    """O cheie de curs proprie fiecărui test (CI-279-5): o rulare căzută nu încurcă următoarea."""
    return f"curs-de-proba-{uuid.uuid4().hex[:8]}"


def test_inventat(
    n: int = 10, *, curs: str = "curs-de-proba", versiune: int = 1, **schimbari: Any
) -> dict:
    intrebari = []
    for nr in range(1, n + 1):
        q: dict[str, Any] = {
            "nr": nr,
            "text": f"Întrebarea {nr}: ce înseamnă „ascultare” în exercițiul ăsta?",
            "variante": {
                "a": f"Varianta a la întrebarea {nr}, cu ș și ț.",
                "b": f"Varianta b la întrebarea {nr}.",
                "c": f"Varianta c la întrebarea {nr}.",
                "d": f"Varianta d la întrebarea {nr}.",
            },
            "corecte": ["b"],
            "explicatie": f"Explicația la întrebarea {nr}.",
        }
        if nr == 2:
            q["variante"]["c"] = "Varianta c cu ş sedilă, lăsată dinadins."
        if nr == 3:
            q["corecte"] = ["a", "c"]
        if nr == 4:
            del q["explicatie"]
        if nr == 5:
            q["explicatie"] = None
        intrebari.append(q)
    d: dict[str, Any] = {
        "curs": curs,
        "versiune": versiune,
        "titlu": "Curs de probă — testul de cunoștințe",
        "aprobare": "[cheie-inventata] — test inventat pentru plicul 279",
        "intrebari": intrebari,
    }
    d.update(copy.deepcopy(schimbari))
    return d


def octeti(d: dict) -> bytes:
    return json.dumps(d, ensure_ascii=False, indent=2).encode("utf-8")
