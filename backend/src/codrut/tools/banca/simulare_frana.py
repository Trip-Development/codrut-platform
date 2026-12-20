"""Simularea frânei băncii „O replică pe zi” la cursă — plicul 305 (0 rețea, 0 bani).

Reia zilele 268 (zi bună) și 275 (zi aglomerată) din `zile/zile-268-275.json` (numai cifre:
durata și costul real ale fiecărui apel Google). Google fals răspunde după durata reală, cu
costul real; Claude fals răspunde după latența L, cu costul egal cu MAXIMUL lui (prudent). Totul
trece prin `CursaMotoare` adevărată și prin `replica_zilei_banca` adevărată (frâna, contorul,
fundalul), cu timpul înmulțit cu `--scara` (pragul cursei și limitele de timp, la fel).

    python -m codrut.tools.banca.simulare_frana --zile 268,275 --latente 2,4,8 --scara 0.01 \
        [--plafon X] [--fara-decontare] [--biblioteca DOSAR] [--iesire FISIER.json]

`--biblioteca`: dosarul BIBLIOTECA (instrucțiunea profesorului întreagă, deci costul maxim al
cererii ca pe probă); fără el, cererile sunt mai scurte și maximul ies mai mic.

`P_min` = cel mai mare `cheltuit_înainte + 2 × maxim` de la un apel: pragul sub care frâna ar
opri ziua. `P305` = cel mai mare `P_min` × 1,15, rotunjit în sus la 0,05 $. Faza 2 (UE, +10 %):
`plafon_rulare` = `necesar_minim` = `P305` × 1,10, rotunjit în sus la 0,05 $.
`--fara-decontare` = socoteala de dinainte de 305, numai pentru comparație.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import sys
import time
from decimal import ROUND_CEILING, Decimal
from pathlib import Path

from codrut.contracts.generation import (
    GenerationProviderKey,
    GenerationRequest,
    GenerationResult,
    TokenUsage,
)
from codrut.core.config import Settings
from codrut.modules.practice import cursa_motoare, motor_anthropic
from codrut.tools.banca import replica_zilei_banca as rz
from codrut.tools.banca import rulare_banca as rb

ZILE = Path(__file__).parent / "zile" / "zile-268-275.json"
MODEL_CLAUDE = "claude-haiku-5-5"
REGIUNE = "simulare"  # ≠ „fals”/„masurare”: trece pe drumul de cost al cursei
REZERVA_ZI_MAI_REA = Decimal("1.15")
ADAOS_UE = Decimal("1.10")
PRAG_ZIUA_1 = Decimal("0.75")  # 1,00 − 0,10 (R0) − 0,15 (R2), HOTĂRÂRI 4


def sus_la(x: Decimal, pas: Decimal) -> Decimal:
    return (x / pas).to_integral_value(rounding=ROUND_CEILING) * pas


def citeste_zilele(cale: Path = ZILE) -> dict[str, list[dict]]:
    return json.loads(cale.read_text(encoding="utf-8"))["zile"]


def setarile(scara: float, biblioteca: str | None = None) -> Settings:
    """Setări fără `.env` și fără cheie; cursa aprinsă; timpii înmulțiți cu `scara`."""
    extra = {"biblioteca_path": biblioteca} if biblioteca else {}
    s = rb.setari_bancii(
        Settings(
            _env_file=None,
            anthropic_model=MODEL_CLAUDE,
            anthropic_api_key_path="/nu/exista/cheie",
            **extra,
        ),
        cursa=True,
    )
    return s.model_copy(
        update={
            "motor2_cursa_prag_actor_s": s.motor2_cursa_prag_actor_s * scara,
            "motor2_cursa_prag_profesor_s": s.motor2_cursa_prag_profesor_s * scara,
            "vertex_timeout_seconds": s.vertex_timeout_seconds * scara,
            "vertex_timeout_evaluator_replica_seconds": s.vertex_timeout_evaluator_replica_seconds
            * scara,
        }
    )


def _rezultat(cost: Decimal, furnizor: GenerationProviderKey, model: str) -> GenerationResult:
    return GenerationResult(
        text="Simulare.",
        usage=TokenUsage(),
        provider=furnizor,
        model=model,
        region=REGIUNE,
        finish_reason="STOP",
        estimated_usd=cost,
    )


class GoogleDinZi:
    """Răspunde, în ordine, cu durata și costul reale ale apelurilor zilei."""

    def __init__(self, apeluri: list[dict], scara: float) -> None:
        self._apeluri = list(apeluri)
        self._scara = scara
        self.n = 0

    async def generate(self, cerere: GenerationRequest) -> GenerationResult:
        a = self._apeluri[self.n]
        self.n += 1
        await asyncio.sleep(float(a["durata_s"]) * self._scara)
        return _rezultat(Decimal(str(a["cost_usd"])), GenerationProviderKey.vertex, "simulare")


class ClaudeLaMaxim:
    """Răspunde după latența L, cu costul = maximul lui (prudent)."""

    def __init__(self, setari, latenta_s: float, scara: float) -> None:
        self._setari = setari
        self._t = latenta_s * scara

    async def generate(self, cerere: GenerationRequest) -> GenerationResult:
        await asyncio.sleep(self._t)
        return _rezultat(
            motor_anthropic.cost_maxim_anthropic(cerere, self._setari),
            GenerationProviderKey.anthropic,
            MODEL_CLAUDE,
        )


async def o_zi(
    sesiuni: list[dict],
    latenta_s: float,
    scara: float,
    plafon: Decimal | None = None,
    decontare: bool = True,
    biblioteca: str | None = None,
) -> dict:
    """O zi, o latență: `replica_zilei_banca.ruleaza` adevărată peste `CursaMotoare` adevărată."""
    setari = setarile(scara, biblioteca)
    apeluri = [s for s in sesiuni if s["apeluri"]]
    jeton = rb._SOCOTEALA_VECHE.set(not decontare)  # noqa: SLF001
    try:
        cursa = cursa_motoare.CursaMotoare(
            GoogleDinZi(apeluri, scara), ClaudeLaMaxim(setari, latenta_s, scara), setari
        )
        randuri: list[dict] = []
        t0 = time.monotonic()
        verdict = await rz.ruleaza(
            cursa,
            setari,
            randuri.append,
            plafon_dolari=plafon,
            plafon_apeluri=10_000,
            amprenta_rularii={},
        )
    finally:
        rb._SOCOTEALA_VECHE.reset(jeton)  # noqa: SLF001
    cu_apel = [r for r in randuri if r.get("tip") == "sesiune" and "cost_maxim_usd" in r]
    p_min = max(
        (
            Decimal(str(r["cheltuit_inainte_usd"])) + 2 * Decimal(str(r["cost_maxim_usd"]))
            for r in cu_apel
        ),
        default=Decimal("0"),
    )
    cursa_v = verdict.get("cursa", {})
    return {
        "apeluri": verdict["apeluri"],
        "oprit_de_plafon": verdict["oprit_de_plafon"],
        "p_min": float(p_min.quantize(Decimal("0.000001"))),
        "cheltuit": verdict["cheltuit_usd"],
        "cost": verdict["cost_usd"],
        "castiga_anthropic": cursa_v.get("castiga_anthropic"),
        "rezervari_deschise_la_final": cursa_v.get("rezervari_deschise_la_final"),
        "decontate": cursa_v.get("decontate"),
        "maxim_pe_apel_minim": min((r["cost_maxim_usd"] for r in cu_apel), default=0.0),
        "maxim_pe_apel": max((r["cost_maxim_usd"] for r in cu_apel), default=0.0),
        "secunde": round(time.monotonic() - t0, 2),
    }


def propunerea(p_min_maxim: Decimal) -> dict:
    p305 = sus_la(p_min_maxim * REZERVA_ZI_MAI_REA, Decimal("0.05"))
    faza2 = sus_la(p305 * ADAOS_UE, Decimal("0.05"))
    return {
        "P305": float(p305),
        "plafon_rulare_R3_R4": float(faza2),
        "necesar_minim_R3_R4": float(faza2),
        "peste_zi_1": faza2 > PRAG_ZIUA_1,
    }


async def simuleaza(
    zile: list[str],
    latente: list[float],
    scara: float,
    plafon: Decimal | None,
    fara_decontare: bool,
    biblioteca: str | None = None,
) -> dict:
    toate = citeste_zilele()
    tabel = []
    for zi in zile:
        for lat in latente:
            nou = await o_zi(
                toate[zi], lat, scara, plafon, decontare=not fara_decontare, biblioteca=biblioteca
            )
            rand = {"zi": zi, "L": lat, **nou}
            if not fara_decontare and plafon is None:
                vechi = await o_zi(
                    toate[zi], lat, scara, None, decontare=False, biblioteca=biblioteca
                )
                rand["p_min_fara_decontare"] = vechi["p_min"]
            tabel.append(rand)
    rez: dict = {
        "scara": scara,
        "biblioteca": bool(biblioteca),
        "plafon": float(plafon) if plafon is not None else None,
        "fara_decontare": fara_decontare,
        "tabel": tabel,
    }
    if plafon is None:
        rez["propunere"] = propunerea(max(Decimal(str(r["p_min"])) for r in tabel))
    return rez


def tabel_text(rez: dict) -> str:
    linii = [
        "zi · L · apeluri făcute · oprit de plafon · P_min cu decontare · P_min fără "
        "decontare · câștigate de Claude · rezervări deschise la final · secunde"
    ]
    for r in rez["tabel"]:
        cu = "—" if rez["fara_decontare"] else f"{r['p_min']:.6f}"
        fara = (
            f"{r['p_min']:.6f}"
            if rez["fara_decontare"]
            else f"{r.get('p_min_fara_decontare', float('nan')):.6f}"
        )
        linii.append(
            f"{r['zi']} · {r['L']:g} · {r['apeluri']} · {r['oprit_de_plafon']} · {cu} · "
            f"{fara} · {r['castiga_anthropic']} · {r['rezervari_deschise_la_final']} · "
            f"{r['secunde']}"
        )
    if "propunere" in rez:
        p = rez["propunere"]
        linii.append(
            f"P305 = {p['P305']:.2f} $ · faza 2, R3/R4: plafon_rulare = necesar_minim = "
            f"{p['plafon_rulare_R3_R4']:.2f} $ · peste 0,75 $ (ziua 1): "
            f"{'DA' if p['peste_zi_1'] else 'nu'}"
        )
    return "\n".join(linii)


def argumente(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--zile", default="268,275")
    ap.add_argument("--latente", default="2,4,8", help="latența lui Claude, în secunde")
    ap.add_argument("--scara", type=float, default=0.01)
    ap.add_argument("--plafon", type=Decimal, default=None, help="frâna rulării, în dolari")
    ap.add_argument(
        "--fara-decontare",
        action="store_true",
        help="socoteala de dinainte de 305 (numai pentru comparație)",
    )
    ap.add_argument("--biblioteca", default=None, help="dosarul BIBLIOTECA (prompturile)")
    ap.add_argument("--iesire", type=Path, default=None)
    return ap.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    a = argumente(argv)
    if not (0 < a.scara <= 1) or not math.isfinite(a.scara):
        print("OPRESC: --scara trebuie să fie în (0, 1]", file=sys.stderr)
        return 2
    rez = asyncio.run(
        simuleaza(
            [z.strip() for z in a.zile.split(",") if z.strip()],
            [float(x) for x in a.latente.split(",") if x.strip()],
            a.scara,
            a.plafon,
            a.fara_decontare,
            a.biblioteca,
        )
    )
    print(tabel_text(rez))
    if a.iesire is not None:
        a.iesire.write_text(json.dumps(rez, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
