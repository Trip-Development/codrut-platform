"""Banca textului care apare treptat — plicul 336: după cât timp vede omul primele cuvinte.

Conversațiile actorului din banca mare (`cazuri/actor.json`, 12 × 4 replici), aceleași cereri,
dar cerute pe bucăți, cu `generate_stream` și cu filtrul aplicației (`BucatiSigure`), ca în
`service._actorul`. Pe fiecare replică: milisecundele până la prima bucată pe care ecranul o
poate arăta, milisecundele până la sfârșit, numărul de bucăți și dacă previzualizarea se
potrivește cu începutul textului final (un rând de regie ieșit pe jumătate ar strica potrivirea).

Verdictul privește numai buna funcționare: fără apeluri căzute, fiecare replică mai lungă de
40 de semne cu cel puțin o bucată, previzualizarea potrivită. Timpii se scriu,
nu se judecă: pragul lor nu e hotărât. Se măsoară de la server la model; drumul până la
telefon NU e cuprins.

Implicit, furnizorul fals (zero rețea). Modelul adevărat numai cu `--pe-bune`, din containerul de
probă, cu frâna în dolari obligatorie (înaintea fiecărei încercări, ca la plicul 274):

    python -m codrut.tools.banca.text_treptat_banca --pe-bune --jurnal <MASURATORI>/….jsonl \
        --comitere SHA --model-evaluator MODEL --plafon-dolari X [--conversatii N]

Ieșiri: 0 TRECE · 1 PICĂ · 2 oprire la pornire · 3 nume trimise · 6 oprită de frâna în dolari.
"""

from __future__ import annotations

import argparse
import asyncio
import statistics
import sys
import time
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from codrut.contracts.generation import GenerationPurpose, GenerationRequest, GenerationResult
from codrut.core.config import get_settings
from codrut.modules.practice.generation_provider import build_generation_provider
from codrut.modules.practice.replica_omului import fara_regie
from codrut.modules.practice.text_treptat import PRAG_RAND, BucatiSigure
from codrut.tools.banca.rulare_banca import (
    DOSAR_FALS,
    Contor,
    FurnizorFals,
    _codul,
    _opriri_pe_bune,
    _OpritDeFrana,
    _sub_masuratori,
    amprenta,
    citeste_cazurile,
    conversatie_actor,
    preturile,
    rulari_de_azi,
    setari_bancii,
)
from codrut.tools.probe_automate import Iesire, PaznicDeNume, _numele_conturilor_de_proba


class FurnizorFalsTreptat(FurnizorFals):
    """Furnizorul fals al băncii, cu răspunsul tăiat în patru bucăți. Zero rețea."""

    def __init__(self, fel: str = "bun", pauza_s: float = 0.0) -> None:
        super().__init__(fel)
        self.pauza_s = pauza_s

    async def generate_stream(self, cerere: GenerationRequest, la_delta) -> GenerationResult:
        rezultat = await self.generate(cerere)
        pas = max(1, len(rezultat.text) // 4 + 1)
        for i in range(0, len(rezultat.text), pas):
            await asyncio.sleep(self.pauza_s)
            await la_delta(rezultat.text[i : i + pas])
        return rezultat


def _cuvintele(text: str) -> str:
    return " ".join((text or "").split())


def se_potriveste(previzualizare: str, final: str) -> bool:
    """Ce s-a arătat pe parcurs e începutul textului final fără regie (spațiile nu contează)."""
    randuri = (final or "").splitlines()
    capat = next((i for i, r in enumerate(randuri) if r.strip() == "***"), len(randuri))
    vazut = _cuvintele(fara_regie("\n".join(randuri[:capat])))
    return vazut.startswith(_cuvintele(previzualizare))


class MasoaraFluxul:
    """Stă în locul furnizorului: cererile actorului pleacă pe bucăți și se cronometrează."""

    def __init__(self, furnizor) -> None:
        self._furnizor = furnizor
        self.randuri: list[dict] = []

    async def generate(self, cerere: GenerationRequest) -> GenerationResult:
        if cerere.purpose != GenerationPurpose.actor:
            return await self._furnizor.generate(cerere)
        filtru, bucati = BucatiSigure(), []
        rand: dict = {"ms_prima": None, "ms_total": None, "bucati": 0, "eroare": None}
        self.randuri.append(rand)
        t0 = time.monotonic()

        async def la_delta(delta: str) -> None:
            if (bucata := filtru.adauga(delta)).strip():
                if not bucati:
                    rand["ms_prima"] = int((time.monotonic() - t0) * 1000)
                bucati.append(bucata)

        try:
            rezultat = await self._furnizor.generate_stream(cerere, la_delta)
        except BaseException as err:
            rand["eroare"] = _codul(err) if isinstance(err, Exception) else type(err).__name__
            raise
        finally:
            rand["ms_total"] = int((time.monotonic() - t0) * 1000)
            rand["bucati"] = len(bucati)
        # o replică de cel mult PRAG_RAND semne nu iese pe bucăți: vine întreagă, la sfârșit
        rand["scurta"] = len(fara_regie(rezultat.text).strip()) <= PRAG_RAND
        rand["potrivita"] = se_potriveste("".join(bucati), rezultat.text)
        return rezultat


def _cifre(valori: list[int]) -> dict:
    if not valori:
        return {"mediana": None, "p90": None, "maxim": None}
    v = sorted(valori)
    return {
        "mediana": int(statistics.median(v)),
        "p90": v[-(-9 * len(v) // 10) - 1],
        "maxim": v[-1],
    }


def verdictul(randuri: list[dict], planificate: int, oprit: bool, cost: Decimal) -> dict:
    bune = [r for r in randuri if r["eroare"] is None]
    cu_bucati = [r for r in bune if r["bucati"]]
    criterii = {
        "rulare_completa": not oprit and len(bune) == planificate,
        "fara_caderi": len(bune) == len(randuri),
        "cel_putin_o_bucata": bool(cu_bucati) and all(r["bucati"] or r["scurta"] for r in bune),
        "previzualizarea_potrivita": all(r["potrivita"] for r in bune),
    }
    return {
        "tip": "verdict",
        "verdict": "TRECE" if all(criterii.values()) else "PICĂ",
        "criterii": criterii,
        "oprit_de_frana": oprit,
        "planificate": planificate,
        "replici": len(bune),
        "cazute": len(randuri) - len(bune),
        "ms_prima": _cifre([r["ms_prima"] for r in cu_bucati]),
        "ms_total": _cifre([r["ms_total"] for r in cu_bucati]),
        "ms_castigate": _cifre([r["ms_total"] - r["ms_prima"] for r in cu_bucati]),
        "fara_bucati": len(bune) - len(cu_bucati),
        "nepotrivite": sum(1 for r in bune if not r["potrivita"]),
        "cost_usd": float(cost),
    }


def tabel_markdown(v: dict) -> str:
    def rand(nume: str, cheie: str) -> str:
        c = v[cheie]
        return f"| {nume} | {c['mediana']} | {c['p90']} | {c['maxim']} |"

    return "\n".join(
        [
            f"# Textul care apare treptat — {v['verdict']}",
            "",
            f"Replici măsurate: {v['replici']} din {v['planificate']} · căzute: {v['cazute']} · "
            f"scurte, fără bucăți: {v['fara_bucati']} · "
            f"previzualizări nepotrivite: {v['nepotrivite']} · cost: {v['cost_usd']:.4f} $"
            + (" · OPRIT LA FRÂNĂ" if v["oprit_de_frana"] else ""),
            "",
            "| milisecunde | mediana | percentila 90 | maxim |",
            "|---|---|---|---|",
            rand("până la primele cuvinte", "ms_prima"),
            rand("până la sfârșit", "ms_total"),
            rand("câștigate de om", "ms_castigate"),
            "",
            "Criterii: "
            + ", ".join(f"{k}: {'da' if x else 'NU'}" for k, x in v["criterii"].items()),
            "Timpii sunt măsurați pe server, fără drumul până la telefon.",
            "",
        ]
    )


async def ruleaza(
    furnizor,
    setari,
    scrie,
    *,
    conversatii: int = 12,
    frana: Decimal | None = None,
    nume: list[str] | None = None,
) -> dict:
    cazuri = citeste_cazurile()["actor"]["conversatii"][:conversatii]
    masura = MasoaraFluxul(furnizor)
    paznic = PaznicDeNume(masura, nume or [])
    contor = Contor(paznic, setari, frana)
    oprit = False
    for caz in cazuri:
        de_la = len(masura.randuri)
        try:
            await conversatie_actor(contor, setari, caz)
        except _OpritDeFrana:
            oprit = True
        # numai cifre în jurnal, niciun text; forma pe care o numără `rulari_de_azi`
        scrie(
            {
                "tip": "sesiune",
                "id": f"banca:tt:{caz['id']}",
                "replici": masura.randuri[de_la:],
                "terminata": datetime.now(UTC).isoformat(timespec="seconds"),
            }
        )
        if oprit:
            break
    v = verdictul(masura.randuri, sum(len(c["replici"]) for c in cazuri), oprit, contor.cheltuit)
    return {**v, "nume_trimise": paznic.gasite}


def iesirea(v: dict) -> int:
    if v["nume_trimise"]:
        return 3
    if v["oprit_de_frana"]:
        return 6
    return 0 if v["verdict"] == "TRECE" else 1


def argumente(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument(
        "--pe-bune",
        action="store_true",
        help="cheamă modelul adevărat; fără el, furnizorul fals (0 apeluri)",
    )
    ap.add_argument("--jurnal", type=Path, help="fișierul JSONL (fals: implicit /tmp/banca-fals)")
    ap.add_argument("--comitere", default=None, help="obligatoriu la --pe-bune")
    ap.add_argument("--model-evaluator", default=None, help="obligatoriu la --pe-bune")
    ap.add_argument(
        "--plafon-dolari",
        type=Decimal,
        default=None,
        help="frâna, înaintea fiecărei încercări; obligatorie la --pe-bune",
    )
    ap.add_argument("--conversatii", type=int, choices=range(1, 13), default=12, metavar="1–12")
    ap.add_argument("--peste-plafon", action="store_true", help="a doua rulare în aceeași zi")
    ap.set_defaults(model=None, alt_model=False)  # citite de `_opriri_pe_bune`
    return ap.parse_args(argv)


async def main(argv: list[str] | None = None) -> int:
    reale, a = get_settings(), argumente(argv)
    opriri = []
    if a.pe_bune:
        opriri = _opriri_pe_bune(a, reale)
        if a.plafon_dolari is None:
            opriri.append("--plafon-dolari e obligatoriu la --pe-bune")
    elif a.jurnal is not None and _sub_masuratori(a.jurnal):
        opriri.append("o rulare falsă nu scrie în MASURATORI (implicit /tmp/banca-fals/)")
    if a.jurnal is None:
        momentul = datetime.now(UTC).strftime("%Y-%m-%dT%H%M%S%f")
        a.jurnal = DOSAR_FALS / f"treptat-fals-{momentul}.jsonl"
    ziua = datetime.now(UTC).date().isoformat()
    if (
        a.pe_bune
        and not a.peste_plafon
        and a.jurnal.parent.exists()
        and rulari_de_azi(a.jurnal.parent, ziua)
    ):
        opriri.append(f"banca a mai rulat azi ({ziua}); a doua rulare cere --peste-plafon")
    if opriri:
        for o in opriri:
            print(f"OPRESC: {o}", file=sys.stderr)
        return 2
    setari = setari_bancii(reale)  # cursa oprită: cu ea nu există text treptat
    client = None
    if a.pe_bune:
        import httpx

        client = httpx.AsyncClient(timeout=float(setari.vertex_timeout_seconds))
        furnizor = build_generation_provider(setari, client=client)
        if not hasattr(furnizor, "generate_stream"):
            await client.aclose()
            print("OPRESC: motorul din setări nu dă textul pe bucăți", file=sys.stderr)
            return 2
        nume = await _numele_conturilor_de_proba()
    else:
        furnizor, nume = FurnizorFalsTreptat(), []
    scrie = Iesire(a.jurnal)
    scrie(
        {
            "tip": "cap",
            "unealta": "text_treptat_banca",
            "amprenta": amprenta(
                setari,
                a.comitere or "necunoscută",
                setari.generation_provider if a.pe_bune else "fals",
            ),
            "conversatii": a.conversatii,
            "preturi": preturile(setari),
            "plafon_dolari": float(a.plafon_dolari) if a.plafon_dolari is not None else None,
            "inceput": datetime.now(UTC).isoformat(timespec="seconds"),
        }
    )
    try:
        v = await ruleaza(
            furnizor, setari, scrie, conversatii=a.conversatii, frana=a.plafon_dolari, nume=nume
        )
    finally:
        if client is not None:
            await client.aclose()
    v["iesire"] = iesirea(v)
    scrie(v)
    a.jurnal.with_suffix(".md").write_text(tabel_markdown(v), encoding="utf-8")
    return v["iesire"]


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
