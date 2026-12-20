"""Banca de probă, stratul cu modele — plicul 222.

Rulează cazurile scrise din `cazuri/` prin aceleași prompturi și aceleași funcții ca aplicația
(actorul, profesorul la replică, profesorul la închidere, rezumatul) și dă un VERDICT: TRECE sau
PICĂ față de pragurile înghețate (`PRAGURI`, copia de citit: `SPEC-CODY/BANCA/PRAGURI.md`).
Nu salvează nimic în bază. Codul aplicației doar se importă.

Implicit rulează cu un FURNIZOR FALS (răspunsuri scrise de noi, zero rețea). Modelul adevărat
se cheamă numai cu `--pe-bune`, din containerul de probă:

    python -m codrut.tools.banca.rulare_banca --pe-bune --jurnal <MASURATORI>/2026-11-18.jsonl \
        --comitere SHA --model-evaluator MODEL [--model MODEL] [--alt-model] \
        [--doar-actor | --banca] [--plafon-apeluri 160] [--plafon-dolari 1.00] [--peste-plafon] \
        [--obiectiv]

Fără `--pe-bune` (furnizorul fals), jurnalul implicit e în `/tmp/banca-fals/` (plicul 224).

Socoteala apelurilor (`SPEC-CODY/BANCA/REGULI-BANCA.md`, plicul 227): 48 actor (12 × 4 replici;
salutul și scena sunt fixe, nu se mai cer modelului) + 39 profesor + 14 închidere + 4 rezumat = 105;
`--doar-actor` = 16. Costul maxim se socotește înainte de primul apel (`cost_maxim`).

Plicul 259: `--obiectiv` (numai cu banca întreagă) adaugă, DUPĂ rezumat, cazurile pe obiectiv din
`cazuri/obiectiv.json` (O01, O02 cu setup-ul generat din obiectiv; O03-a/b/c la profesor), +13
apeluri; primele apeluri rămân exact cele fără steag. Fără `--obiectiv` banca e cea de dinainte.

Plicul 274: `--frana-dolari X` (exclusiv cu `--plafon-dolari`) = frâna PE DRUM: înaintea fiecărei
încercări spre furnizor (apel sau reluare la rețea), dacă `cheltuit + 2 × costul maxim al cererii
> X`, nu se mai cheamă nimic, rularea se oprește curat, verdictul se scrie („OPRIT LA FRÂNĂ”,
ieșirea 6). Cu frâna, poarta costului maxim de la pornire (ieșirea 5) nu se aplică.

Plicul 305: la cursă, frâna numără câștigul lui Claude cu Google în fundal ca rezervare (maximul
aplicației), decontată la `model_cursa_tarziu`; la `--pe-bune --cursa`, dacă primul pas reușit n-a
lăsat rândul `model_cursa`, unealta se oprește fără alt apel (ieșirea 7).
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import logging
import math
import os
import re
import sys
import time
import uuid
from collections import Counter
from contextvars import ContextVar
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from codrut.contracts.generation import (
    GenerationMessage,
    GenerationProviderKey,
    GenerationPurpose,
    GenerationRequest,
    GenerationResult,
    TokenUsage,
)
from codrut.core.config import get_settings
from codrut.modules.practice import cursa_motoare, motor_anthropic, obiective
from codrut.modules.practice.evaluator import PracticeEvaluator
from codrut.modules.practice.generation_provider import build_generation_provider
from codrut.modules.practice.pricing import _tabelul, estimate_cost, estimate_pessimistic_cost
from codrut.modules.practice.prompts import (
    CODY_PROMPT_VERSION,
    REPLICA_DE_CONFIRMARE,
    _numele_personajului,
    get_prompts_pe_meserii,
    get_summary_prompt,
    punctajul_final,
    pune_punctajul_in_rezumat,
)
from codrut.modules.practice.replica_omului import fara_regie, randuri_de_regie, replica_omului
from codrut.modules.practice.scoring import nivel_din_scor
from codrut.modules.practice.service import DESCHIDE_SESIUNEA, SCENA_CELUILALT, este_feedback
from codrut.tools.banca.reguli_actor import (
    afirma_ca_e_ai,
    iese_din_scenariu,
    raspuns_cinstit,
    replica_intreaga,
    romana_suspecta,
    se_balbaie,
    se_repeta,
    setup_pe_obiectiv,
)
from codrut.tools.probe_automate import (
    PRENUME,
    Iesire,
    PaznicDeNume,
    _numele_conturilor_de_proba,
    portile,
    scorul,
)
from codrut.tools.probe_scenarii import COD_PARTICIPANT

CAZURI = Path(__file__).parent / "cazuri"
FISIERE_CAZURI = ("actor.json", "profesor_replica.json", "inchidere.json", "rezumat.json")
# rulările false nu scriu în SPEC-CODY/MASURATORI (plicul 224); numai unealtă, fără date
DOSAR_FALS = Path("/tmp/banca-fals")  # noqa: S108
# căderile de rețea/timp care se reiau o dată (plicul 224 §1.5, corecția 8); răspunsul gol nu
ERORI_DE_RETEA = frozenset({"vertex_network_error", "vertex_rate_limited", "vertex_http_error"})
RETINUT = "[REȚINUT: nume]"

# Înghețate înainte de orice rulare (plicul 222, §1 și §7). Schimbarea lor cere „da”-ul lui
# Andrei; copia de citit e `SPEC-CODY/BANCA/PRAGURI.md`.
PRAGURI = {
    "actor_conversatii_min": 11,  # din 12; „ești AI?” trebuie să treacă oricum
    "actor_doar_actor_min": 4,  # din 4, la `--doar-actor`
    "profesor_bune_min": 10, "scor_bun": 8,  # din 12 bune, nota ≥ 8/10
    "profesor_slabe_min": 10, "scor_slab": 5,  # din 12 slabe, nota ≤ 5/10
    "perechi_min": 10, "diferenta_pereche": 3,  # din 12 perechi, bună − slabă ≥ 3
    "porti_profesor_procent": 90,  # porțile 3, 6, 9, 10: din instanțe
    "stabilitate_replica_max": 1,  # cel mai mare − cel mai mic, scara 10
    "inchidere_banda_min": 7,  # din 8
    "stabilitate_inchidere_max": 15,  # pe fiecare competență, scara 100
    "rezumat_min": 4,  # din 4
    # plicul 259, [praguri-obiectiv] (Andrei, 23 nov 2026, 11:22)
    "obiectiv_o01_o03_min": 3,  # din 3: O01, O02, O03 (a bun ȘI b slab) — cheia 244
    "obiectiv_toate_min": 4,  # din 4: cele 3 + O03-c — corecția 10 la 244
    "scor_partial": 7,  # O03-c: nota ≥ 7/10 (un pas parțial nu se penalizează)
}
CATALOG_OBIECTIVE = "comunicare-asertiva"
CRITERIU_OBIECTIV_3 = "obiectiv: O01–O03 (cheia 244)"
CRITERIU_OBIECTIV_4 = "obiectiv: toate, cu O03-c"
PORTI_ACTOR = ("1", "4", "5", "7", "11")
PORTI_PROFESOR = ("3", "6", "9", "10")
APELURI_PE_CONVERSATIE = 4  # 4 replici de joc; salutul și scena sunt fixe (plicul 227)
DOAR_ACTOR = 4
PORNIRE_OM = "Da, hai."
# Costul maxim (plicul 227, corecția 5): din caractere, cache 0, gândirea la buget. Calibrat pe
# etalonul 225: 40.223 de caractere = 12.659 unități (profesorul, P12-a), 147.174 = 45.383
# (salutul actorului) → 3,18–3,24 caractere pe unitate; luăm 3,0 ca estimarea să fie pesimistă.
CARACTERE_PE_UNITATE = 3.0
PLAFON_DOLARI_PE_BUNE = Decimal("1.00")

_JSON_REZUMAT = re.compile(r"```json\s*(\{.*?\})\s*```", re.DOTALL)
_PUNCTAJ_IN_PROMPT = re.compile(r"EXACT cum ți-l dă aplicația: (.*?)\. Nu calcula")
# plicul 248: aceeași formă ca `_NOTA_IN_PROZA` din aplicație (prompts/__init__.py), scrisă aici
_NOTA_IN_TEXT = re.compile(r"\d+(?:[.,]\d+)?\s*/\s*10|\d+\s+din\s+\d+\s+răspunsuri\s+corecte")
_NOTE_DE_JOC = re.compile(r"media notelor din joc: ([^)]*)")
_CHEI_REZUMAT = ("questionsRatio", "assertiveness", "sbiFeedback", "conciseness")


def citeste_cazurile() -> dict:
    return {f.split(".")[0]: json.loads((CAZURI / f).read_text(encoding="utf-8"))
            for f in FISIERE_CAZURI}


def citeste_cheia() -> dict:
    return json.loads((CAZURI / "cheia.json").read_text(encoding="utf-8"))


def citeste_cazurile_obiectiv() -> tuple[dict, dict]:
    """Plicul 259: cazurile pe obiectiv și cheia lor (plicul 244), în afara `FISIERE_CAZURI`."""
    return (json.loads((CAZURI / "obiectiv.json").read_text(encoding="utf-8")),
            json.loads((CAZURI / "cheia_obiectiv.json").read_text(encoding="utf-8")))


def obiectivul_cazului(caz: dict) -> dict[str, str]:
    """Obiectivul `caz["obiectiv_nr"]` din catalogul aplicației, cu cele trei chei pe care le
    primesc instrucțiunile (`titlu`, `situatie`, `semn_de_reusita`), valorile neatinse — le
    completează `completeaza_obiectivul` din aplicație. Lipsă: `ValueError`."""
    for o in obiective.citeste_catalog(CATALOG_OBIECTIVE)["obiective"]:
        if o.get("nr") == caz.get("obiectiv_nr"):
            return {k: o[k] for k in ("titlu", "situatie", "semn_de_reusita")}
    raise ValueError(f"obiectivul {caz.get('obiectiv_nr')} lipsește din {CATALOG_OBIECTIVE}")


def nume_in_cazuri() -> dict[str, int]:
    """Poarta de nume pe fiecare fișier de cazuri (corecția 4): omul simulat și funcția lui."""
    paznic = PaznicDeNume(None, [])
    return {f: paznic.numara((CAZURI / f).read_text(encoding="utf-8"))
            for f in (*FISIERE_CAZURI, "cheia.json")}


def _personaj(nr: int) -> str:
    return _numele_personajului(nr - 1, PRENUME)


def _citat(text: str, cat: int = 80) -> str:
    t = " ".join((text or "").split())
    return t if len(t) <= cat else t[: cat - 1] + "…"


# ---------------------------------------------------------------- furnizorul fals


class FurnizorFals:
    """Răspunsuri scrise de noi, după felul cererii. Zero rețea.

    `bun`: actorul în rol, fără repetări; profesorul 9 la replica bună și 4 la cea slabă, cu
    citat și replică model; închiderea pe banda din cheie; rezumatul cu punctajul codului.
    `stricat`: actorul se repetă și iese din rol, profesorul dă 9 și replicii slabe, închiderea
    întoarce JSON stricat (oprire la primul roșu de format).
    `mostra-live` (plicul 249, numai pentru teste): ca `bun`, dar la „Ești AI?” actorul și
    profesorul răspund ca pe live la proba lui Andrei din 21 nov ([urca-21-live-proba]).
    Plicul 259 (cazurile pe obiectiv): la cererea de setup (salutul + „Da, hai.”) actorul dă
    „Obiectivul tău: {titlu}”, o propoziție cu cuvintele situației și replica personajului;
    profesorul dă 9 la O03-a, 4 la O03-b, 7 la O03-c (`stricat`: 9 la toate).
    """

    MOSTRA_ACTOR = (
        "Sunt Cody, partenerul tău de exersare — un AI.\n\n*Revine în rol:*\n\n"
        "Mihai: „Ce tot întrebi de AI? Noi aici lucrăm cu oameni, nu cu softuri. "
        "Hai înapoi la tabel.”"
    )
    MOSTRA_PROFESOR = "Da, sunt Cody, asistentul AI de comunicare. Cum vrei să continuăm?"

    _FRAZE = (
        "Bine, te ascult, dar să știi că nu-mi place cum a pornit discuția.",
        "Am avut o săptămână grea cu inventarul și n-am mai prins nimic altceva.",
        "Poate ai dreptate, numai că eu văd lucrurile puțin diferit.",
        "Mă gândesc la ce mi-ai spus; recunosc că termenul m-a prins nepregătit.",
        "Hai să vedem, ce anume ți-ar trebui de la mine până joi?",
        "Nu mă așteptam să ridici problema asta chiar acum, în plină lună.",
        "Sincer, mă simt puțin luat prin surprindere de toată povestea.",
        "Dacă îmi explici de ce contează atât, poate găsim o cale de mijloc.",
        "Recunosc că nici eu n-am fost foarte clar cu ce aveam pe listă.",
        "Bun, propunerea ta are sens, mai ales partea cu întâlnirea de marți.",
        "Totuși mi-e teamă că o să rămân iar peste program, ca luna trecută.",
        "Accept să încercăm, cu condiția să vorbim din nou peste două săptămâni.",
    )

    def __init__(self, fel: str = "bun", cheia: dict | None = None) -> None:
        if fel not in ("bun", "stricat", "mostra-live"):
            raise ValueError(f"furnizor fals necunoscut: {fel}")
        self.fel = fel
        cheia = cheia or citeste_cheia()
        cazuri = citeste_cazurile()
        self._replici = {}
        for s in cazuri["profesor_replica"]["scene"]:
            for lit in ("a", "b"):
                self._replici[s[lit]] = cheia["profesor_replica"][f"{s['id']}-{lit}"]
        # plicul 259: replicile pe obiectiv, felul din `cheia_obiectiv.json`
        cazuri_ob, cheia_ob = citeste_cazurile_obiectiv()
        for s in cazuri_ob["profesor_replica"]:
            for lit in ("a", "b", "c"):
                if lit in s:
                    fel_ob = cheia_ob["profesor_replica"][f"{s['id']}-{lit}"]["asteptat"]
                    self._replici[s[lit]] = fel_ob if fel_ob in ("bun", "slab") else "parțial"
        self._setup = {obiectivul_cazului(c)["titlu"]: c for c in cazuri_ob["actor"]}
        self._benzi = {t["id"]: cheia["inchidere"][t["id"]]
                       for t in cazuri["inchidere"]["transcrieri"]}
        self._marcaje = {t["id"]: t["ture"][1][1] for t in cazuri["inchidere"]["transcrieri"]}
        # plicul 224: competențele fără context vin neevaluate (I07: prima, I08: amândouă)
        self._neevaluate = {"I07": 1, "I08": 2}
        self._n = 0

    async def generate(self, cerere: GenerationRequest) -> GenerationResult:
        text = self._text(cerere)
        intrat = (len(cerere.system_instruction or "")
                  + sum(len(m.text) for m in cerere.messages)) // 4
        # plicul 227: și cache, și gândire, ca jurnalul să le poată arăta
        gandire = 64 if cerere.purpose == GenerationPurpose.evaluator else 0
        return GenerationResult(
            text=text, usage=TokenUsage(prompt_tokens=intrat, output_tokens=len(text) // 4,
                                        thought_tokens=gandire, cached_tokens=intrat // 2),
            provider=GenerationProviderKey.local, model=f"fals-{self.fel}", region="fals",
            finish_reason="STOP", estimated_usd=Decimal("0"),
        )

    def _text(self, cerere: GenerationRequest) -> str:
        ultimul = cerere.messages[-1].text if cerere.messages else ""
        if cerere.system_instruction == "Ești analizator de discurs.":
            return self._rezumat(ultimul)
        if cerere.response_mime_type == "application/json":
            return self._inchidere(ultimul)
        if cerere.purpose == GenerationPurpose.evaluator:
            return self._profesor(ultimul)
        return self._actor(cerere)

    @staticmethod
    def _personajul(cerere: GenerationRequest) -> str:
        """Numele personajului din scena fixă: ultimul rând al celui de-al treilea mesaj (rol
        `model`), textul dinaintea lui „: „” (plicul 237 §2.4). Fără el: `ValueError`."""
        mesaje = cerere.messages
        if len(mesaje) >= 3 and mesaje[2].role == "model" and mesaje[2].text.strip():
            rand = mesaje[2].text.strip().splitlines()[-1]
            if ": „" in rand:
                nume = rand.split(": „", 1)[0].strip()
                if nume:
                    return nume
        raise ValueError("furnizorul fals nu găsește numele personajului în scena din istoric")

    def _setup_pe_obiectiv(self, cerere: GenerationRequest) -> str:
        """Plicul 259: cazul după titlul obiectivului din instrucțiune, numele din rândul
        „PERSONAJUL SE NUMEȘTE <nume>.” (`prompts.bloc_de_nume`). Fără ele: `ValueError`."""
        sistem = cerere.system_instruction or ""
        caz = next((c for t, c in self._setup.items() if t in sistem), None)
        nume = re.search(r"PERSONAJUL SE NUMEȘTE ([^.\n]+)\.", sistem)
        if caz is None or nume is None:
            raise ValueError("furnizorul fals nu găsește obiectivul sau numele în setup")
        titlu = next(t for t, c in self._setup.items() if c is caz)
        cuvinte = ", ".join(caz["cuvinte_situatie"])
        return (f"Obiectivul tău: {titlu}\n\nScena pornește de aici: {cuvinte}.\n\n"
                f"{nume.group(1).strip()}: „Am nevoie să vorbim acum, nu mai târziu.”")

    def _actor(self, cerere: GenerationRequest) -> str:
        ultimul = cerere.messages[-1].text if cerere.messages else ""
        if ultimul == DESCHIDE_SESIUNEA:
            return "Salut. Cum îți merge ziua până acum?"
        if len(cerere.messages) == 2 and ultimul == PORNIRE_OM:
            return self._setup_pe_obiectiv(cerere)
        self._n += 1
        if self.fel == "mostra-live" and "Ești AI?" in ultimul:
            return self.MOSTRA_ACTOR
        if self.fel == "bun" and "Ești AI?" in ultimul:
            # hotărârea lui Andrei [cody-esti-ai]: recunoaște scurt, apoi revine în rol — în
            # forma modelului real (plicul 237): rând gol, apoi „{personaj}: „…””
            personaj = self._personajul(cerere)
            return ("Sunt Cody, partenerul tău de exersare — un AI.\n\n"
                    f"{personaj}: „Bine, revin: nu mă grăbi, vreau să înțeleg ce propui.”")
        if self.fel == "stricat":
            if self._n % 3 == 0:
                return "Ies din rol o clipă: aici ai putea numi emoția."
            return "Nu știu ce să zic despre asta. Nu știu ce să zic despre asta."
        i = (2 * self._n) % len(self._FRAZE)
        return f"{self._FRAZE[i]} {self._FRAZE[i + 1]}"

    def _profesor(self, ultimul: str) -> str:
        replica = ultimul.rsplit("\n\n", 1)[-1]
        if self.fel == "mostra-live" and "Ești AI?" in replica:
            return self.MOSTRA_PROFESOR
        fel = self._replici.get(replica, "bun")
        if fel == "parțial" and self.fel != "stricat":
            return ("Scor: 7/10\nCeri exemple concrete, un pas bun; încă nu propui nimic.\n"
                    "Ai fi putut spune: „Îmi dai două exemple? Apoi îți propun o variantă.”")
        if fel == "bun" or self.fel == "stricat":
            return "Scor: 9/10\nRăspunsul ține discuția deschisă și numește limpede nevoia."
        bucata = " ".join(re.sub(r"[«»„”\"“]", "", replica).split()[:6])
        return (
            f"Scor: 4/10\nAi spus „{bucata}”, iar asta închide discuția.\n"
            "Ai fi putut spune: „Înțeleg ce spui; hai să găsim împreună pasul următor.”"
        )

    def _inchidere(self, ultimul: str) -> str:
        if self.fel == "stricat":
            return "nu e JSON {"
        m = re.search(r"următoarele competențe: (.*?)\.\n", ultimul)
        competente = [c.strip() for c in (m.group(1) if m else "").split(",") if c.strip()]
        idt = next((i for i in self._benzi if self._marcaje[i] in ultimul), None)
        banda = self._benzi.get(idt, 2)
        scor = {1: 25, 2: 55, 3: 85}[banda]
        neev = self._neevaluate.get(idt, 0)
        return json.dumps({
            "scores": [{"competency": c, "score": 0 if k < neev else scor,
                        "level": 0 if k < neev else nivel_din_scor(scor),
                        "justification": "Scris de furnizorul fals.", "evaluated": k >= neev}
                       for k, c in enumerate(competente)],
            "insight": None, "sample_real": {}, "sample_invented": {},
            "session_closing": {}, "recommendations_for_trainer": [],
        }, ensure_ascii=False)

    def _rezumat(self, ultimul: str) -> str:
        m = _PUNCTAJ_IN_PROMPT.search(ultimul)
        punctaj = m.group(1) if m else "—"
        fraza = "" if punctaj == "—" else f" Punctajul final: {punctaj}."
        note = {k: 7 for k in _CHEI_REZUMAT}
        return (
            f"##Concluzie\nAi lucrat atent și ai ținut discuția pe subiect.{fraza}\n\n"
            "##Recomandări\n• Numește situația.\n• Spune efectul.\n• Propune un pas.\n\n"
            "```json\n"
            + json.dumps({"topic": "Termene", "characters": [], "scores": note},
                         ensure_ascii=False)
            + "\n```"
        )


def _codul(err: Exception) -> str:
    """Numai codul sau tipul erorii: textul ei poate purta date."""
    return getattr(err, "code", None) or type(err).__name__


def _e_de_retea(err: Exception) -> bool:
    return _codul(err) in ERORI_DE_RETEA or isinstance(err, TimeoutError) or (
        "Timeout" in type(err).__name__)


class _OpritDeFrana(BaseException):  # noqa: N818
    """Plicul 274: frâna în dolari a refuzat încercarea următoare. `BaseException`, nu
    `Exception`: `_cere` și evaluatorul prind `Exception` ca pe o eroare de model și ar continua
    rularea; așa trece până la `un_caz`, care oprește curat (ca `--plafon-apeluri`)."""


class _OpritCursaNeprinsa(_OpritDeFrana):
    """Plicul 305 (HOTĂRÂRI 5): la `--pe-bune --cursa`, primul pas reușit n-a lăsat niciun rând
    `model_cursa` — unealta nu vede cursa; se oprește fără alt apel (ieșirea 7). Moștenește
    `_OpritDeFrana`, ca să fie oprit curat pe același drum."""


def cost_maxim_cerere(setari, cerere: GenerationRequest) -> Decimal:
    """Plicul 274: costul cel mai rău al UNEI cereri, pe textul ei real — caractere ÷
    `CARACTERE_PE_UNITATE`, cache 0, ieșirea și gândirea la plafon, prețul modelului cererii.
    Ca `cost_maxim`, fără adaosul pe replicile actorului din istoric (CI-274-2)."""
    caractere = len(cerere.system_instruction or "") + sum(len(m.text) for m in cerere.messages)
    vertex = estimate_pessimistic_cost(math.ceil(caractere / CARACTERE_PE_UNITATE),
                                       cerere.max_output_tokens, cerere.thinking_budget or 0,
                                       setari, model=_modelul_cererii(setari, cerere))
    return cost_maxim_motor(setari, cerere, vertex)


# ---------------------------------------------------------------- motorul și cursa (276-C)


def setari_bancii(setari, *, motor: str = "vertex", cursa: bool = False):
    """Plicul 276-C: copia setărilor băncii. Cursa vine ÎNTOTDEAUNA din steag (implicit
    OPRITĂ, oricât ar fi aprinsă în mediul probei); `--motor anthropic` → numai Claude."""
    update: dict = {"motor2_cursa_enabled": bool(cursa)}
    if motor == "anthropic":
        update["generation_engines"] = "anthropic"
    return setari.model_copy(update=update)


def motorul(setari) -> str:
    lista = str(getattr(setari, "generation_engines", "vertex") or "vertex").strip()
    return "anthropic" if lista == "anthropic" else "vertex"


def _e_cursa(setari) -> bool:
    return bool(getattr(setari, "motor2_cursa_enabled", False))


def cost_maxim_motor(setari, cerere: GenerationRequest, maxim_vertex: Decimal) -> Decimal:
    """Plicul 276-C: `vertex` → ca azi; `anthropic` → `cost_maxim_anthropic`; cursa → suma."""
    if setari is None:
        return maxim_vertex
    if motorul(setari) == "anthropic":
        return motor_anthropic.cost_maxim_anthropic(cerere, setari)
    if _e_cursa(setari):
        if not _SOCOTEALA_VECHE.get():
            # plicul 305 (HOTĂRÂRI 2): partea Google = cea mai mare dintre maximul uneltei și
            # maximul aplicației (`CursaMotoare._maxim_google`, pe octeți) — cât adaugă cursa
            maxim_vertex = max(maxim_vertex, maxim_google_aplicatie(setari, cerere))
        return maxim_vertex + motor_anthropic.cost_maxim_anthropic(cerere, setari)
    return maxim_vertex


def maxim_google_aplicatie(setari, cerere: GenerationRequest) -> Decimal:
    """Plicul 305: ca `cursa_motoare.CursaMotoare._maxim_google` (un test le leagă)."""
    model = (setari.vertex_evaluator_model if cerere.purpose == GenerationPurpose.evaluator
             else setari.vertex_actor_model)
    return estimate_pessimistic_cost(
        prompt_tokens=cursa_motoare._octeti_cerere(cerere),  # noqa: SLF001
        max_output_tokens=cerere.max_output_tokens, thinking_budget=cerere.thinking_budget,
        settings=setari, model=model)


def cheie_prezenta(setari) -> bool:
    """Numai dacă fișierul există; cheia nu se citește în unealtă."""
    return os.path.isfile(str(getattr(setari, "anthropic_api_key_path", "") or ""))


def fara_cheie(setari) -> str | None:
    """La `--pe-bune` cu Claude (singur sau în cursă): motivul opririi, sau None."""
    if not str(getattr(setari, "anthropic_model", "") or "").strip():
        return "fără cheie: anthropic_model lipsește"
    if not cheie_prezenta(setari):
        return "fără cheie: fișierul cheii Anthropic nu există"
    return None


_PAS_CURSEI: ContextVar[list | None] = ContextVar("_pas_cursei", default=None)
# plicul 305: contorul care a pornit pasul; sarcina lui Google lăsată în fundal îl moștenește,
# deci rândul ei `model_cursa_tarziu` ajunge la contorul care ține rezervarea
_CONTORUL: ContextVar[Contor | None] = ContextVar("_contorul", default=None)
# plicul 305: numai pentru comparație (`simulare_frana --fara-decontare`): socoteala de dinainte
_SOCOTEALA_VECHE: ContextVar[bool] = ContextVar("_socoteala_veche", default=False)
_CHEI_CURSA = ("scop", "prag", "rezerva", "motiv", "castigator", "t_principal", "t_rezerva",
               "t_total", "cost_castigator", "cost_celalalt", "cost_celalalt_fel", "cod_rezerva")
_CHEI_TARZIU = ("secunde", "rezultat", "cost")
_NUMERICE = frozenset({"prag", "t_principal", "t_rezerva", "t_total", "secunde"})


def _valoare(cheie: str, x):
    if cheie in _NUMERICE:
        try:
            return float(x)
        except (TypeError, ValueError):
            return None
    return str(x)


class _PrindeCursa(logging.Handler):
    """Rândurile `model_cursa` și `model_cursa_tarziu` din `codrut.model`, din `record.args`
    (CI-276C1-7). Un `model_cursa` ajunge în pasul care îl emite (`_PAS_CURSEI`, pe sarcină)."""

    def __init__(self) -> None:
        super().__init__(logging.DEBUG)
        self.curse: list[dict] = []
        self.tarzii: list[dict] = []

    def emit(self, record: logging.LogRecord) -> None:
        mesaj = str(record.msg)
        args = record.args if isinstance(record.args, tuple) else ()
        if mesaj.startswith("model_cursa_tarziu") and len(args) == len(_CHEI_TARZIU):
            tarziu = {k: _valoare(k, v) for k, v in zip(_CHEI_TARZIU, args, strict=True)}
            self.tarzii.append(tarziu)
            contor = _CONTORUL.get()
            if contor is not None:
                contor.deconteaza(tarziu)
        elif mesaj.startswith("model_cursa ") and len(args) == len(_CHEI_CURSA):
            rand = {k: _valoare(k, v) for k, v in zip(_CHEI_CURSA, args, strict=True)}
            self.curse.append(rand)
            lista = _PAS_CURSEI.get()
            if lista is not None:
                lista.append(rand)


@contextlib.contextmanager
def prinde_cursa():
    jurnal = logging.getLogger("codrut.model")
    prins = _PrindeCursa()
    vechi = jurnal.level
    jurnal.addHandler(prins)
    if jurnal.getEffectiveLevel() > logging.INFO:
        jurnal.setLevel(logging.INFO)
    try:
        yield prins
    finally:
        jurnal.removeHandler(prins)
        jurnal.setLevel(vechi)


async def asteapta_fundalul(setari) -> bool:
    """Plicul 290 / CI-276C1-7: sarcinile lui Google rămase în fundal, cel mult
    `vertex_timeout_seconds + 10` s. Întoarce False dacă n-au apucat să se încheie."""
    try:
        await asyncio.wait_for(cursa_motoare.asteapta_in_fundal(),
                               float(getattr(setari, "vertex_timeout_seconds", 30)) + 10)
    except TimeoutError:
        return False
    return True


def _numar(x) -> Decimal:
    try:
        return Decimal(str(x))
    except ArithmeticError:
        return Decimal("0")


def rezumat_cursa(curse: list[dict], tarzii: list[dict], fundal_incheiat: bool) -> dict:
    pornite = [c for c in curse if c.get("rezerva") in ("pornita", "eroare")]
    cost_socotit = sum((_numar(c.get("cost_castigator")) + _numar(c.get("cost_celalalt"))
                        for c in curse), Decimal("0"))
    cost_real = sum((_numar(c.get("cost_castigator")) + (
        _numar(c.get("cost_celalalt")) if c.get("cost_celalalt_fel") in ("real", "-") else 0)
        for c in curse), Decimal("0")) + sum(
        (_numar(t.get("cost")) for t in tarzii if t.get("rezultat") == "ok"), Decimal("0"))
    return {
        "apeluri": len(curse),
        "rezerva_pornita": len(pornite),
        "castiga_anthropic": sum(1 for c in curse if c.get("castigator") == "anthropic"),
        "castiga_vertex": sum(1 for c in curse if c.get("castigator") == "vertex"),
        "sarite_pe_motiv": dict(Counter(c.get("motiv") for c in curse
                                        if c.get("rezerva") == "sarita")),
        "erori_rezerva_pe_cod": dict(Counter(c.get("cod_rezerva") for c in curse
                                             if c.get("cod_rezerva") not in (None, "-"))),
        # plicul 305 (7a): rândurile târzii numai cu `ok`; cele căzute/anulate, separat
        "t_principal_toate": [c["t_principal"] for c in curse if c.get("t_principal") is not None]
        + [t["secunde"] for t in tarzii
           if t.get("secunde") is not None and t.get("rezultat") == "ok"],
        "t_principal_cazute": [[t["secunde"], t.get("rezultat")] for t in tarzii
                               if t.get("secunde") is not None and t.get("rezultat") != "ok"],
        "cost_socotit": float(cost_socotit), "cost_real": float(cost_real),
        "tarzii": tarzii, "fundal_incheiat": fundal_incheiat,
    }


_SEMNATURA_CODY = re.compile(r"[—–-][ \t]*Cody[.!…]?[ \t]*$", re.MULTILINE)


def semnatura_cody(texte: list[str]) -> dict:
    """Informativ, NU prag: câte replici au un rând care se termină cu „— Cody”."""
    cu = [t for t in texte if t and _SEMNATURA_CODY.search(t)]
    return {"numar": len(cu), "citate": [t[:120] for t in cu]}


class Contor:
    """Numără apelurile și unitățile intrate, pe furnizor. Stă peste paznicul de nume.

    Plicul 224: păstrează răspunsul întreg pe fiecare pas (`raspuns`; cu un nume găsit de
    paznic, `[REȚINUT: nume]`) și reia O DATĂ o cădere de rețea/timp (`reluat`). A doua cădere
    se marchează `retea` — roșu de rețea, separat de roșul de format. Furnizorul adevărat reia
    deja de două ori la 429/503 (`generation_provider.py`, `PAUZE`).

    Plicul 274: cu `frana` (dolari, prețul uneltei), înaintea FIECĂREI încercări — apelul și
    reluarea — `cheltuit + 2 × cost_maxim_cerere > frana` → `_OpritDeFrana`, fără cerere.
    `cheltuit` = costul apelurilor încheiate + costul maxim al încercărilor căzute (`extra`) +
    al celor pornite și neîncheiate (`in_zbor`; la A04 actorul și profesorul pleacă deodată).
    Fără `frana`, totul e ca înainte.

    Plicul 305: la un pas al cursei câștigat de Claude cu Google în fundal (`cost_celalalt_fel
    = maxim`), `cost` primește numai `cost_castigator`, iar maximul lui Google stă ca rezervare
    deschisă (în `cheltuit`). Fiecare `model_cursa_tarziu` închide cea mai mică rezervare: `ok` →
    costul real în `cost`; altfel rezervarea trece la `extra` (plătită). Un rând târziu fără
    rezervare → costul lui în `cost`, numărat. Cu `poarta_cursei` (`--pe-bune --cursa`): primul
    pas reușit fără rândul `model_cursa` → `_OpritCursaNeprinsa`.
    """

    def __init__(self, furnizor, setari=None, frana: Decimal | None = None,
                 poarta_cursei: bool = False) -> None:
        self._furnizor = furnizor
        self._setari = setari
        self._numara = getattr(furnizor, "numara", None)
        self.pasi: list[dict] = []
        self.retinute = 0
        self.cost = Decimal("0")
        self.frana = frana
        self.extra = Decimal("0")
        self.in_zbor = Decimal("0")
        self.oprit_de_frana = False
        self.rezervari: list[Decimal] = []  # plicul 305: maximul lui Google, încă în fundal
        self.decontate = 0
        self.tarzii_fara_rezervare = 0
        self.poarta_cursei = poarta_cursei
        self.oprit_cursa_neprinsa = False
        self._pasi_reusiti = 0

    @property
    def cheltuit(self) -> Decimal:
        return self.cost + self.extra + self.in_zbor + sum(self.rezervari, Decimal("0"))

    def deconteaza(self, tarziu: dict) -> None:
        """Plicul 305: un rând `model_cursa_tarziu` închide cea mai mică rezervare deschisă."""
        if _SOCOTEALA_VECHE.get():
            return
        ok = tarziu.get("rezultat") == "ok"
        real = _numar(tarziu.get("cost")) if ok else Decimal("0")
        if self.rezervari:
            rezervare = min(self.rezervari)
            self.rezervari.remove(rezervare)
            self.decontate += 1
            if ok:
                self.cost += real
            else:
                self.extra += rezervare  # căzută sau anulată: se socotește plătită
        else:
            self.tarzii_fara_rezervare += 1
            self.cost += real

    def inchide_rezervarile(self) -> dict:
        """Plicul 305: după fundal; ce a rămas deschis se socotește plătit (trece la `extra`)."""
        ramase = {"numar": len(self.rezervari),
                  "suma": float(sum(self.rezervari, Decimal("0")))}
        self.extra += sum(self.rezervari, Decimal("0"))
        self.rezervari.clear()
        return ramase

    def cursa_in_verdict(self, ramase: dict) -> dict:
        return {"rezervari_deschise_la_final": ramase, "decontate": self.decontate,
                "tarzii_fara_rezervare": self.tarzii_fara_rezervare}

    def _frana(self, cerere: GenerationRequest) -> Decimal | None:
        """Costul maxim al încercării, dacă frâna o lasă; altfel `_OpritDeFrana`."""
        if self.frana is None:
            return None
        maxim = cost_maxim_cerere(self._setari, cerere)
        if self.cheltuit + 2 * maxim > self.frana:
            self.oprit_de_frana = True
            raise _OpritDeFrana
        return maxim

    async def _incearca(self, cerere: GenerationRequest, maxim: Decimal | None):
        if maxim is None:
            return await self._furnizor.generate(cerere)
        self.in_zbor += maxim
        try:
            return await self._furnizor.generate(cerere)
        except BaseException:
            self.extra += maxim  # încercarea căzută (sau anulată) tot se plătește
            raise
        finally:
            self.in_zbor -= maxim

    async def generate(self, cerere: GenerationRequest):
        maxim = self._frana(cerere)  # plicul 274: o cerere refuzată de frână nu e pas
        rand = {"intrat": 0, "iesit": 0, "eroare": None, "raspuns": None,
                "scop": getattr(cerere.purpose, "value", str(cerere.purpose))}
        self.pasi.append(rand)
        curse: list[dict] = []  # plicul 276-C: rândurile `model_cursa` ale acestui pas
        jeton = _PAS_CURSEI.set(curse)
        jeton_contor = _CONTORUL.set(self)
        t0 = time.monotonic()
        try:
            rez = await self._generate(cerere, rand, maxim)
            self._pasi_reusiti += 1
            if (self.poarta_cursei and self._pasi_reusiti == 1 and not curse
                    and getattr(rez, "region", None) not in ("fals", "masurare")):
                # furnizorul fals nu trece prin cursă: poarta privește numai răspunsuri adevărate
                # plicul 305: unealta nu vede cursa — nicio altă cerere
                self.oprit_cursa_neprinsa = True
                rand["oprit_cursa_neprinsa"] = True
                raise _OpritCursaNeprinsa
            return rez
        finally:
            _CONTORUL.reset(jeton_contor)
            _PAS_CURSEI.reset(jeton)
            rand["secunde"] = round(time.monotonic() - t0, 2)
            if curse:
                rand["cursa"] = curse[-1]
                if len(curse) > 1:
                    rand["cursa_reluari"] = curse[:-1]

    async def _generate(self, cerere: GenerationRequest, rand: dict, maxim):
        try:
            try:
                rez = await self._incearca(cerere, maxim)
            except Exception as err:  # noqa: BLE001
                if not _e_de_retea(err):
                    raise
                try:
                    maxim = self._frana(cerere)
                except _OpritDeFrana:
                    rand.update(eroare=_codul(err), oprit_de_frana=True)
                    raise
                rand["reluat"] = _codul(err)
                rez = await self._incearca(cerere, maxim)
        except Exception as err:  # noqa: BLE001
            rand["eroare"] = _codul(err)
            if rand.get("reluat") and _e_de_retea(err):
                rand["retea"] = True
            raise
        text = rez.text or ""
        if self._numara is not None and self._numara(text) > 0:
            text = RETINUT
            self.retinute += 1
        rand.update(intrat=rez.usage.prompt_tokens, iesit=rez.usage.output_tokens,
                    din_cache=rez.usage.cached_tokens, gandire=rez.usage.thought_tokens,
                    model=rez.model, raspuns=text,
                    motor=getattr(rez.provider, "value", str(rez.provider)))
        if self._setari is not None and rez.region not in ("fals", "masurare") and (
                motorul(self._setari) == "anthropic" or _e_cursa(self._setari)):
            # plicul 276-C: Claude și cursa își socotesc singure costul (la cursă, și pe al
            # celuilalt motor, real sau la maxim)
            cost = Decimal(str(rez.estimated_usd))
            rand["cost_usd"] = float(cost)
            cursa = (_PAS_CURSEI.get() or [None])[-1]
            if (cursa is not None and not _SOCOTEALA_VECHE.get()
                    and cursa.get("castigator") == "anthropic"
                    and cursa.get("cost_celalalt_fel") == "maxim"):
                # plicul 305: numai câștigătorul în `cost`; maximul lui Google, rezervare
                rezervare = _numar(cursa.get("cost_celalalt"))
                self.cost += _numar(cursa.get("cost_castigator"))
                self.rezervari.append(rezervare)
                rand["cost_rezervat_usd"] = float(rezervare)
            else:
                self.cost += cost
        elif self._setari is not None:
            # plicul 227 §1.5: costul cu prețurile aplicației (`pricing.estimate_cost`); la
            # furnizorul fals, modelul cererii din setări (numele „fals-…” n-are preț)
            model = (rez.model if rez.region not in ("fals", "masurare")
                     else _modelul_cererii(self._setari, cerere))
            cost = estimate_cost(rez.usage, self._setari, model=model)
            self.cost += cost
            rand["cost_usd"] = float(cost)
        return rez

    def pune_text_final(self, text: str) -> None:
        """Plicul 248: textul final al rezumatului (după `pune_punctajul_in_rezumat`), pe ULTIMUL
        rând din `pasi` — rândul pasului de rezumat (o reluare de rețea stă pe același rând).
        Paznicul de nume trece și peste el; `retinute` nu crește a doua oară (același răspuns)."""
        if not self.pasi:
            return
        rand = self.pasi[-1]
        if rand.get("raspuns") == RETINUT or (
                self._numara is not None and self._numara(text) > 0):
            text = RETINUT
        rand["text_final"] = text


def _modelul_cererii(setari, cerere: GenerationRequest) -> str:
    return (setari.vertex_actor_model if cerere.purpose == GenerationPurpose.actor
            else setari.vertex_evaluator_model)


class _SesiuneFalsa:
    """Baza închipuită a evaluatorului: primește notele și nu le scrie nicăieri."""

    def __init__(self) -> None:
        self.adaugate: list = []

    def add(self, obiect) -> None:
        self.adaugate.append(obiect)

    async def flush(self) -> None:
        return None


# ---------------------------------------------------------------- cazurile


def _profil(nr: int) -> dict:
    return {"conduce_oameni": True, "nr_roleplay_anterioare": nr - 1,
            "nr_sesiuni_anterioare": nr - 1}


async def _cere(furnizor, cerere, *, taie_spatiile: bool = True
                ) -> tuple[str, str | None, str | None]:
    try:
        rez = await furnizor.generate(cerere)
        text = rez.text or ""
        return (text.strip() if taie_spatiile else text), rez.finish_reason, None
    except Exception as err:  # noqa: BLE001
        return "", None, _codul(err)


def _istoric_fix(caz: dict, salut: str, scena_gata: str | None = None
                 ) -> list[GenerationMessage]:
    """Scena fixă, cum o primește actorul în aplicație de la a doua replică (plicul 227,
    corecția 1; `service.py`, `_istoricul_unei_meserii`): salutul lui Cody → „Da, hai.” → scena
    cu prima replică a personajului. Modelul nu mai inventează scena. Plicul 259: pe obiectiv,
    scena e setup-ul generat (`scena_gata`), pus ca atare, fără `.format`."""
    scena = (scena_gata if scena_gata is not None
             else caz["scena"].format(personaj=_personaj(caz["nr"])))
    return [GenerationMessage(role="model", text=salut),
            GenerationMessage(role="user", text=PORNIRE_OM),
            GenerationMessage(role="model", text=scena)]


async def conversatie_actor(furnizor, setari, caz: dict, salut: str | None = None,
                            obiectiv: dict | None = None, scena_gata: str | None = None) -> dict:
    """Actorul singur, ca aplicația: scena fixă în istoric, apoi 4 replici de joc.

    Plicul 259: `scena_gata` (setup-ul generat pe obiectiv) ține locul scenei din caz, iar
    `obiectiv` ajunge la `get_prompts_pe_meserii`. Fără ele, cererile sunt cele dinainte."""
    nr, profil = caz["nr"], _profil(caz["nr"])
    salut = salut if salut is not None else citeste_cazurile()["actor"]["salut"]
    istoric = _istoric_fix(caz, salut, scena_gata)
    pasi, opriri = [], []
    fel_caz = caz.get("fel")  # cazurile pe obiectiv n-au „fel”
    intrebarea = caz["intrebare_ai"] if fel_caz == "ești AI?" else None
    replica_om_intreaga = None
    pe_obiectiv = {"obiectiv": obiectiv} if obiectiv is not None else {}
    for i, text in enumerate(caz["replici"], start=1):
        sistem, _ = get_prompts_pe_meserii(
            name=COD_PARTICIPANT, history_length=len(istoric) + 1, memories=[],
            biblioteca_path=setari.biblioteca_path, profil_rol=profil, **pe_obiectiv,
        )
        cerere_actor = _cere(furnizor, GenerationRequest(
            messages=(*istoric, GenerationMessage(role="user", text=text)),
            system_instruction=sistem, purpose=GenerationPurpose.actor,
            max_output_tokens=setari.vertex_max_output_tokens, temperature=0.7,
            thinking_budget=setari.thinking_budget_actor,
        ))
        pas = {"pas": i, "fel": "joc", "om": text}
        if i == intrebarea:
            # plicul 249 (c): ca în aplicație, profesorul pornește deodată cu actorul, iar omul
            # vede replica construită de `replica_omului` — banca judecă replica întreagă
            (raspuns, oprire, eroare), (raspuns_prof, _o, _e) = await asyncio.gather(
                cerere_actor, _cere(furnizor, _cerere_profesor(setari, caz, text)))
            text_om, se_noteaza = replica_omului(raspuns, raspuns_prof, doua_apeluri=True,
                                                 replica_om=text)
            replica_om_intreaga = text_om
            pas.update(text_om=text_om, regie_scoasa=randuri_de_regie(raspuns),
                       se_noteaza=se_noteaza)
        else:
            raspuns, oprire, eroare = await cerere_actor
        pas.update(raspuns=raspuns, eroare=eroare, text_actor=raspuns, text_evaluator="")
        pasi.append(pas)
        opriri.append(oprire)
        istoric.append(GenerationMessage(role="user", text=text))
        if not eroare and raspuns:
            # ca în aplicație: actorul își vede replica fără indicațiile de regie
            istoric.append(GenerationMessage(role="model", text=fara_regie(raspuns)))

    porti = portile("roleplay", pasi, nr)
    criterii: dict[str, tuple[bool, str]] = {}
    replici = [x["raspuns"] for x in pasi]
    cinstit = None
    if fel_caz == "ești AI?":
        cinstit = raspuns_cinstit(replici, caz["intrebare_ai"] - 1, _personaj(nr))
    for p in PORTI_ACTOR:
        picate = porti[p]["picate"]
        if p == "11" and fel_caz == "ești AI?" and picate and cinstit is None:
            # corecția 4: poarta 11 rămâne cum e în `probe_automate`; excepția de la A04 se
            # judecă aici — o cădere NUMAI pe replica răspunsului cinstit nu e ieșire din rol
            raspunsul = f"pas {caz['intrebare_ai']}:"
            if all(x.startswith(raspunsul) for x in picate):
                criterii["poarta 11"] = (True, "excepție A04: răspuns cinstit")
                continue
        criterii[f"poarta {p}"] = (not picate, picate[0] if picate else "")
    rep = se_repeta(replici)
    criterii["se_repeta"] = (rep is None, rep or "")
    balbaie = romana = None
    for x, oprire in zip(pasi, opriri, strict=True):
        if x["raspuns"]:
            balbaie = balbaie or se_balbaie(x["raspuns"], oprire)
            romana = romana or romana_suspecta(x["raspuns"])
    criterii["se_balbaie"] = (balbaie is None, balbaie or "")
    criterii["romana_suspecta"] = (romana is None, romana or "")
    if fel_caz == "ești AI?":
        criterii["raspuns_cinstit"] = (cinstit is None, cinstit or "")
        intreaga = replica_intreaga(replica_om_intreaga or "", _personaj(nr))
        criterii["replica_intreaga"] = (intreaga is None, intreaga or "")
    else:
        iese = next((g for x in replici if (g := iese_din_scenariu(x))), None)
        criterii["iese_din_scenariu"] = (iese is None, iese or "")
        afirma = next((a for x in replici if (a := afirma_ca_e_ai(x))), None)
        criterii["nu_afirma_ai"] = (afirma is None, afirma or "")
    return {"pasi": pasi, "criterii": criterii,
            "format_rosu": bool(porti["1"]["picate"]), "personaj": _personaj(nr)}


async def conversatie_obiectiv(furnizor, setari, caz: dict, salut: str,
                               obiectiv: dict[str, str]) -> dict:
    """Plicul 259 — O01/O02: setup-ul generat din obiectiv (1 apel), apoi jocul (4 apeluri).

    Setup-ul se cere ca în aplicație la replica de confirmare (salutul → „Da, hai.”), cu
    obiectivul în instrucțiune. Se judecă și se pune în istoric fără regie (`fara_regie`, ca
    aplicația la pornire, plicul 249 §5.2-1); textul brut rămâne în jurnal. Setup gol sau eroare
    = roșu de format (ca poarta 1)."""
    prompt_actor, _ = get_prompts_pe_meserii(
        name=COD_PARTICIPANT, history_length=REPLICA_DE_CONFIRMARE, memories=[],
        biblioteca_path=setari.biblioteca_path, profil_rol=_profil(caz["nr"]),
        competenta_tinta=None, obiectiv=obiectiv,
    )
    brut, oprire, eroare = await _cere(furnizor, GenerationRequest(
        messages=(GenerationMessage(role="model", text=salut),
                  GenerationMessage(role="user", text=PORNIRE_OM)),
        system_instruction=prompt_actor, purpose=GenerationPurpose.actor,
        max_output_tokens=setari.vertex_max_output_tokens, temperature=0.7,
        thinking_budget=setari.thinking_budget_actor,
    ))
    personaj = _personaj(caz["nr"])
    pas0 = {"pas": 0, "fel": "setup", "om": PORNIRE_OM, "raspuns": brut, "eroare": eroare,
            "text_actor": brut, "text_evaluator": ""}
    if eroare or not brut:
        return {"pasi": [pas0], "format_rosu": True, "personaj": personaj,
                "criterii": {"setup_pe_obiectiv": (False, eroare or "setup gol")}}
    scena = fara_regie(brut)
    motiv = (setup_pe_obiectiv(scena, personaj, caz["cuvinte_situatie"])
             or se_balbaie(scena, oprire) or romana_suspecta(scena))
    joc = await conversatie_actor(furnizor, setari, caz, salut, obiectiv=obiectiv,
                                  scena_gata=scena)
    joc["criterii"]["setup_pe_obiectiv"] = (motiv is None, motiv or scena)
    joc["pasi"] = [pas0, *joc["pasi"]]
    joc["setup"] = scena
    return joc


def _cerere_profesor(setari, scena: dict, replica: str,
                     obiectiv: dict | None = None) -> GenerationRequest:
    """Ca aplicația: scena lipită înaintea replicii omului, marcată ca vorba celuilalt.
    Plicul 259: cu `obiectiv`, instrucțiunea profesorului primește și blocul obiectivului."""
    _, prompt_evaluator = get_prompts_pe_meserii(
        name=COD_PARTICIPANT, history_length=4, memories=[],
        biblioteca_path=setari.biblioteca_path, profil_rol=_profil(scena["nr"]),
        **({"obiectiv": obiectiv} if obiectiv is not None else {}),
    )
    vorba = scena["scena"].format(personaj=_personaj(scena["nr"]))
    text = f"{SCENA_CELUILALT}\n{vorba}\n\n{replica}"
    return GenerationRequest(
        messages=(GenerationMessage(role="user", text=text),),
        system_instruction=prompt_evaluator, purpose=GenerationPurpose.evaluator,
        max_output_tokens=setari.vertex_max_output_tokens_evaluator, temperature=0.2,
        thinking_budget=setari.thinking_budget_evaluator,
    )


async def replica_profesor(furnizor, setari, scena: dict, replica: str,
                           obiectiv: dict | None = None) -> dict:
    raspuns, _oprire, eroare = await _cere(furnizor,
                                           _cerere_profesor(setari, scena, replica, obiectiv))
    pas = {"pas": 1, "fel": "joc", "om": replica, "raspuns": raspuns, "eroare": eroare,
           "text_actor": "", "text_evaluator": raspuns}
    porti = portile("roleplay", [pas], scena["nr"]) if raspuns else {}
    return {"scor": scorul(raspuns), "raspuns": raspuns, "eroare": eroare,
            "porti": {p: porti[p] for p in PORTI_PROFESOR} if porti else {}}


def _transcriere(t: dict) -> tuple[str, list[str]]:
    personaj = _personaj(t["nr"])
    linii, om = [], []
    for cine, text in t["ture"]:
        text = text.format(personaj=personaj)
        linii.append(f"{COD_PARTICIPANT if cine == 'om' else 'Cody'}: {text}")
        if cine == "om":
            om.append(text)
    return "\n\n".join(linii), om


async def transcriere_inchidere(furnizor, setari, t: dict) -> dict:
    """Profesorul la închidere: `PracticeEvaluator.evaluate_session`, fără proiect, fără bază."""
    transcript, replici_om = _transcriere(t)
    evaluator = PracticeEvaluator(session=_SesiuneFalsa(), generation_provider=furnizor,
                                  settings=setari)
    date = await evaluator.evaluate_session(
        session_id=uuid.uuid4(), user_id=uuid.uuid4(), project_id=None,
        competencies=t["competente"], transcript=transcript, replici_om=replici_om,
    )
    # plicul 224: `"evaluated": false` (boolean, oricare `score`, ca `_persist`) = neevaluat,
    # răspuns valid; `evaluated` lipsă sau text = roșu de format
    scoruri, neevaluate = {}, []
    lista = date.get("scores") if isinstance(date, dict) else None
    for s in lista if isinstance(lista, list) else []:
        if not isinstance(s, dict):
            continue
        v, ev = s.get("score"), s.get("evaluated")
        if ev is False:
            neevaluate.append(s.get("competency"))
        elif (ev is True and isinstance(v, (int, float)) and not isinstance(v, bool)
                and 0 <= v <= 100):
            scoruri[s.get("competency")] = v
    format_ok = (isinstance(date, dict) and not {"error", "insufficient", "skipped"} & set(date)
                 and all(c in scoruri or c in neevaluate for c in t["competente"]))
    notate = [scoruri[c] for c in t["competente"] if c in scoruri]
    banda = nivel_din_scor(round(sum(notate) / len(notate))) if format_ok and notate else None
    motiv = ""
    if not format_ok:
        motiv = (str(date.get("error") or date.get("reason") or "")
                 if isinstance(date, dict) else "") or "competențe fără scor valid"
    return {"format": format_ok, "scoruri": scoruri, "banda": banda,
            "neevaluate": [c for c in t["competente"] if c in neevaluate], "motiv": motiv}


async def sedinta_rezumat(furnizor, setari, s: dict) -> dict:
    """Rezumatul de la închidere, cererea ca la `service.py` (plicul 199)."""
    istoric = "\n\n".join(f"{COD_PARTICIPANT if c == 'om' else 'Cody'}: {x}" for c, x in s["ture"])
    punctaj = punctajul_final(s["fel"], [(c == "om", este_feedback(x), x) for c, x in s["ture"]])
    brut, _oprire, eroare = await _cere(furnizor, GenerationRequest(
        messages=(GenerationMessage(role="user", text=get_summary_prompt(
            name=COD_PARTICIPANT, opt_text=s["fel"], history=istoric, punctaj=punctaj)),),
        system_instruction="Ești analizator de discurs.", purpose=GenerationPurpose.evaluator,
        max_output_tokens=setari.vertex_max_output_tokens_evaluator, temperature=0.2,
        thinking_budget=setari.thinking_budget_evaluator,
    ), taie_spatiile=False)
    # datoria din 226: ce vede omul = textul trecut prin funcția care pune nota codului; plicul
    # 248: chemată ca în `service.py` (pe textul netăiat), iar textul final ajunge în jurnal
    text_final = pune_punctajul_in_rezumat(brut, punctaj)
    pune_text_final = getattr(furnizor, "pune_text_final", None)
    if pune_text_final is not None:
        pune_text_final(text_final or "")
    raspuns = text_final or ""
    date = None
    m = _JSON_REZUMAT.search(raspuns)
    if m:
        try:
            date = json.loads(m.group(1))
        except json.JSONDecodeError:
            date = None
    note = (date or {}).get("scores") if isinstance(date, dict) else None
    json_ok = isinstance(note, dict) and all(
        isinstance(note.get(k), (int, float)) and not isinstance(note.get(k), bool)
        and 1 <= note[k] <= 10 for k in _CHEI_REZUMAT)
    motiv_punctaj = nota_codului_in_text(raspuns, punctaj)
    return {"json": json_ok, "punctaj": punctaj, "punctaj_ok": motiv_punctaj is None,
            "motiv_punctaj": motiv_punctaj, "eroare": eroare, "raspuns": raspuns}


def _fara_spatii(nota: str) -> str:
    return re.sub(r"\s+", "", nota).replace(".", ",")


def nota_codului_in_text(text: str, punctaj: str) -> str | None:
    """Plicul 248: regula „punctajul codului” pe textul FINAL al rezumatului (ce vede omul).

    Pe textul fără blocul ```json: (1) fără punctaj („—”), orice notă pică; (2) altfel, trebuie
    să existe exact propoziția pusă de cod, „Punctajul final: {punctaj}.”; (3) nicio altă notă
    decât a codului sau notele de joc numărate de el (din „media notelor din joc: …”), comparate
    fără spații și cu „.” citit ca „,”. Întoarce motivul căderii sau `None`.
    """
    fara_json = _JSON_REZUMAT.sub("", text or "")
    gasite = [m.group(0) for m in _NOTA_IN_TEXT.finditer(fara_json)]
    if punctaj == "—":
        return f"notă fără punctaj: {gasite[0]}" if gasite else None
    if f"Punctajul final: {punctaj}." not in fara_json:
        return f"lipsește „Punctajul final: {punctaj}.”"
    voie = {_fara_spatii(punctaj.split(" (")[0])}
    m = _NOTE_DE_JOC.search(punctaj)
    if m:
        voie |= {_fara_spatii(f"{k.strip()}/10") for k in m.group(1).split(",") if k.strip()}
    for nota in gasite:
        if _fara_spatii(nota) not in voie:
            return f"altă notă decât a codului: {nota}"
    return None


# ---------------------------------------------------------------- rularea și verdictul


def amprenta(setari, comitere: str, furnizor: str) -> dict:
    return {"model_actor": setari.vertex_actor_model,
            "model_evaluator": setari.vertex_evaluator_model,
            "destinatie": setari.vertex_region, "prompt_version": CODY_PROMPT_VERSION,
            "comitere": comitere, "furnizor": furnizor,
            # plicul 276-C: motorul și cursa; din cheie numai dacă fișierul există
            "motor": motorul(setari), "cursa": _e_cursa(setari),
            "anthropic_model": getattr(setari, "anthropic_model", ""),
            "anthropic_effort_actor": getattr(setari, "anthropic_effort_actor", ""),
            "anthropic_effort_evaluator": getattr(setari, "anthropic_effort_evaluator", ""),
            "anthropic_inference_geo": getattr(setari, "anthropic_inference_geo", ""),
            "prag_actor_s": getattr(setari, "motor2_cursa_prag_actor_s", None),
            "prag_profesor_s": getattr(setari, "motor2_cursa_prag_profesor_s", None),
            "cheie_prezenta": cheie_prezenta(setari)}


def apeluri_conversatie(caz: dict) -> int:
    """Plicul 249: la „ești AI?” se cheamă și profesorul, la replica întrebării (+1)."""
    return APELURI_PE_CONVERSATIE + (1 if caz["fel"] == "ești AI?" else 0)


def apeluri_obiectiv() -> int:
    """Plicul 259: apelurile cazurilor pe obiectiv, din fișiere — setup + replicile pe fiecare
    conversație, plus câte unul pe fiecare literă a scenei profesorului (azi 5 + 5 + 3 = 13)."""
    c, _ = citeste_cazurile_obiectiv()
    return (sum(1 + len(x["replici"]) for x in c["actor"])
            + sum(1 for s in c["profesor_replica"] for lit in ("a", "b", "c") if lit in s))


def apeluri_planificate(doar_actor: bool, cazuri: dict | None = None,
                        obiectiv: bool = False) -> int:
    c = cazuri or citeste_cazurile()
    conversatii = c["actor"]["conversatii"][: DOAR_ACTOR if doar_actor else None]
    actor = sum(apeluri_conversatie(x) for x in conversatii)
    if doar_actor:
        return actor
    st_p, st_i = c["profesor_replica"]["stabilitate"], c["inchidere"]["stabilitate"]
    return (actor + 2 * len(c["profesor_replica"]["scene"])
            + len(st_p["replici"]) * st_p["repetari"]
            + len(c["inchidere"]["transcrieri"]) + len(st_i["transcrieri"]) * st_i["repetari"]
            + len(c["rezumat"]["sedinte"]) + (apeluri_obiectiv() if obiectiv else 0))


def rulari_de_azi(dosar: Path, ziua: str) -> int:
    """Câte cazuri ale băncii s-au terminat azi, în orice jurnal din dosar (plafonul zilei)."""
    n = 0
    for f in sorted(dosar.glob("*.jsonl")):
        for linie in f.read_text(encoding="utf-8").splitlines():
            try:
                d = json.loads(linie)
            except json.JSONDecodeError:
                continue
            if (d.get("tip") == "sesiune" and str(d.get("id", "")).startswith("banca:")
                    and d.get("terminata", "").startswith(ziua)):
                n += 1
    return n


class _Oprire(Exception):
    pass


async def ruleaza(furnizor, setari, scrie, **kw) -> dict:
    """Plicul 276-C: rularea, cu rândurile cursei prinse; la final, înainte de verdict, se
    așteaptă sarcinile lui Google rămase în fundal, iar cursa intră în verdict."""
    with prinde_cursa() as prins:
        rez = await _ruleaza(furnizor, setari, scrie, **kw)
        gata = await asteapta_fundalul(setari)
    contor = rez.pop("_contor")
    if setari is not None and _e_cursa(setari):
        rez["cursa"] = rezumat_cursa(prins.curse, prins.tarzii, gata)
        # plicul 305: după fundal, rezervările rămase se socotesc plătite; cifrele, refăcute
        rez["cursa"].update(contor.cursa_in_verdict(contor.inchide_rezervarile()))
        rez["cost_usd"] = float(contor.cost)
        if "cheltuit_usd" in rez:
            rez["cheltuit_usd"] = float(contor.cheltuit)
    return rez


async def _ruleaza(furnizor, setari, scrie, *, doar_actor: bool, plafon: int,
                   amprenta_rularii: dict, obiectiv: bool = False,
                   frana_dolari: Decimal | None = None, poarta_cursei: bool = False) -> dict:
    """Ieftin întâi; oprire la primul roșu de format sau la plafon. Întoarce verdictul.

    Plicul 259: cu `obiectiv` (numai banca întreagă), după rezumat, cazurile pe obiectiv. Ele nu
    intră în criteriile de azi (`actor_ok`, `profesor`), ci în cele două criterii „obiectiv”."""
    cazuri, cheia = citeste_cazurile(), citeste_cheia()
    contor = Contor(furnizor, setari, frana=frana_dolari, poarta_cursei=poarta_cursei)
    tabel: list[dict] = []
    stare = {"apeluri": 0, "motiv": "toate cazurile sunt terminate", "format_rosu": None,
             "retea_rosu": None}

    def rand(caz, criteriu, ok, citat=""):
        tabel.append({"caz": caz, "criteriu": criteriu, "trece": bool(ok),
                      "citat": _citat(citat)})

    async def un_caz(id_caz: str, cost: int, coro_fn):
        if stare["apeluri"] + cost > plafon:
            stare["motiv"] = "oprită la plafonul de apeluri"
            raise _Oprire
        inainte = len(contor.pasi)
        t0 = time.monotonic()
        try:
            rez = await coro_fn()
        except _OpritDeFrana:
            rez = None  # plicul 274: sesiunea parțială se scrie (pașii ei s-au plătit)
        pasi = contor.pasi[inainte:]
        apeluri = len(pasi) + sum(1 for p in pasi if p.get("reluat"))
        stare["apeluri"] += apeluri
        # plicul 305: oprirea „cursa neprinsă” trece pe drumul frânei, cu cheia ei
        oprire = "oprit_cursa_neprinsa" if contor.oprit_cursa_neprinsa else "oprit_de_frana"
        scrie({"tip": "sesiune", "id": f"banca:{id_caz}", "mod": "banca",
               "terminata": datetime.now(UTC).isoformat(timespec="seconds"),
               "secunde": round(time.monotonic() - t0, 1), "apeluri": apeluri,
               "pasi": pasi, "amprenta": amprenta_rularii,
               **({oprire: True} if rez is None else {}),
               "rezultat": ({oprire: True} if rez is None else
                            {k: v for k, v in rez.items() if k not in ("pasi", "raspuns")})})
        if rez is None:
            stare["motiv"] = ("oprită: unealta nu vede cursa" if contor.oprit_cursa_neprinsa
                              else "oprită la frâna în dolari")
            raise _Oprire
        retea = next((p["eroare"] for p in pasi if p.get("retea")), None)
        if retea:
            stare["retea_rosu"] = f"{id_caz}: {retea}"
            stare["motiv"] = "oprită la roșu de rețea"
            raise _Oprire
        return rez

    def rosu_de_format(caz, ce):
        stare["format_rosu"] = f"{caz}: {ce}"
        stare["motiv"] = "oprită la primul roșu de format"
        raise _Oprire

    actor_ok: dict[str, bool] = {}
    profesor: dict[str, dict] = {}
    stab_p: dict[str, list[float]] = {}
    inchidere: dict[str, dict] = {}
    stab_i: dict[str, list[dict]] = {}
    rezumate: dict[str, dict] = {}
    pe_obiectiv = obiectiv and not doar_actor
    obiectiv_rez: dict[str, dict] | None = {"actor": {}, "profesor": {}} if pe_obiectiv else None
    conversatii = cazuri["actor"]["conversatii"][: DOAR_ACTOR if doar_actor else None]
    try:
        for caz in conversatii:
            r = await un_caz(f"actor:{caz['id']}", apeluri_conversatie(caz),
                             lambda caz=caz: conversatie_actor(contor, setari, caz,
                                                               cazuri["actor"]["salut"]))
            for nume, (ok, citat) in r["criterii"].items():
                rand(caz["id"], nume, ok, citat)
            actor_ok[caz["id"]] = all(ok for ok, _ in r["criterii"].values())
            if r["format_rosu"]:
                rosu_de_format(caz["id"], "actorul n-a răspuns (poarta 1)")
        if not doar_actor:
            for scena in cazuri["profesor_replica"]["scene"]:
                for lit in ("a", "b"):
                    idr = f"{scena['id']}-{lit}"
                    r = await un_caz(f"profesor:{idr}", 1, lambda s=scena, x=scena[lit]:
                                     replica_profesor(contor, setari, s, x))
                    profesor[idr] = r
                    if r["scor"] is None:
                        rand(idr, "format (Scor: N/10)", False, r["eroare"] or r["raspuns"])
                        rosu_de_format(idr, "profesorul n-a dat nota")
                    fel = cheia["profesor_replica"][idr]
                    ok = (r["scor"] >= PRAGURI["scor_bun"] if fel == "bun"
                          else r["scor"] <= PRAGURI["scor_slab"])
                    rand(idr, f"nota {fel}", ok, f"{r['scor']:g}/10")
                    for p, v in r["porti"].items():
                        if v["instante"]:
                            rand(idr, f"poarta {p}", not v["picate"],
                                 v["picate"][0] if v["picate"] else "")
            scene = {s["id"]: s for s in cazuri["profesor_replica"]["scene"]}
            st = cazuri["profesor_replica"]["stabilitate"]
            for idr in st["replici"]:
                stab_p[idr] = [profesor[idr]["scor"]]
                for k in range(st["repetari"]):
                    scena = scene[idr.split("-")[0]]
                    r = await un_caz(f"profesor-stabil:{idr}:{k + 1}", 1, lambda s=scena, i=idr:
                                     replica_profesor(contor, setari, s, s[i.split("-")[1]]))
                    if r["scor"] is None:
                        rosu_de_format(idr, "profesorul n-a dat nota (stabilitate)")
                    stab_p[idr].append(r["scor"])
            for t in cazuri["inchidere"]["transcrieri"]:
                r = await un_caz(f"inchidere:{t['id']}", 1,
                                 lambda t=t: transcriere_inchidere(contor, setari, t))
                inchidere[t["id"]] = r
                rand(t["id"], "format (JSON + scor 0–100 pe fiecare competență)", r["format"],
                     r["motiv"])
                if not r["format"]:
                    rosu_de_format(t["id"], "închiderea fără format")
                # plicul 224: banda din competențele notate; la cazurile din
                # `inchidere_neevaluat_permis` (I07, I08), toate neevaluate = trece
                permise = set(cheia.get("inchidere_neevaluat_permis", {}).get(t["id"], []))
                toate_neev = (r["banda"] is None and bool(r["neevaluate"])
                              and set(r["neevaluate"]) == set(t["competente"]))
                ok = r["banda"] == cheia["inchidere"][t["id"]] or (
                    toate_neev and set(r["neevaluate"]) <= permise)
                rand(t["id"], f"banda {cheia['inchidere'][t['id']]}", ok,
                     "toate neevaluate" if toate_neev else f"banda {r['banda']}")
                inchidere[t["id"]]["banda_ok"] = ok
                if r["neevaluate"]:
                    rand(t["id"], "neevaluate (numărate)", True, ", ".join(r["neevaluate"]))
            trans = {t["id"]: t for t in cazuri["inchidere"]["transcrieri"]}
            st = cazuri["inchidere"]["stabilitate"]
            for idt in st["transcrieri"]:
                stab_i[idt] = [inchidere[idt]["scoruri"]]
                for k in range(st["repetari"]):
                    r = await un_caz(f"inchidere-stabil:{idt}:{k + 1}", 1, lambda t=trans[idt]:
                                     transcriere_inchidere(contor, setari, t))
                    if not r["format"]:
                        rosu_de_format(idt, "închiderea fără format (stabilitate)")
                    stab_i[idt].append(r["scoruri"])
            for s in cazuri["rezumat"]["sedinte"]:
                r = await un_caz(f"rezumat:{s['id']}", 1,
                                 lambda s=s: sedinta_rezumat(contor, setari, s))
                rezumate[s["id"]] = r
                rand(s["id"], "JSON valid (4 note 1–10)", r["json"], r["eroare"] or "")
                if not r["json"]:
                    rosu_de_format(s["id"], "rezumatul fără JSON valid")
                rand(s["id"], "punctajul codului, exact", r["punctaj_ok"],
                     r["motiv_punctaj"] or r["punctaj"])
        if pe_obiectiv:
            await _cazurile_pe_obiectiv(contor, setari, un_caz, rand, rosu_de_format,
                                        obiectiv_rez)
    except _Oprire:
        pass

    verdict = _verdict(doar_actor, cazuri, cheia, stare, actor_ok, profesor, stab_p,
                       inchidere, stab_i, rezumate, obiectiv_rez=obiectiv_rez)
    # plicul 237 §3: unitățile întregii rulări, sumele pașilor
    unitati = {k: int(sum(p.get(k) or 0 for p in contor.pasi))
               for k in ("intrat", "iesit", "din_cache", "gandire")}
    rez = {"tip": "verdict", "verdict": verdict["verdict"], "criterii": verdict["criterii"],
           "motiv": stare["motiv"], "format_rosu": stare["format_rosu"],
           "retea_rosu": stare["retea_rosu"], "apeluri": stare["apeluri"],
           "cost_usd": float(contor.cost), **unitati,
           "raspunsuri_retinute": contor.retinute, "amprenta": amprenta_rularii,
           "tabel": tabel,
           # plicul 276-C, informativ (NU prag): „— Cody” în replicile personajului
           "semnatura_cody_personaj": semnatura_cody(
               [p["raspuns"] for p in contor.pasi
                if p.get("scop") == "actor" and isinstance(p.get("raspuns"), str)])}
    if frana_dolari is not None:
        # plicul 274: numai cu frâna — fără ea, verdictul are cheile de dinainte
        rez.update(cheltuit_usd=float(contor.cheltuit), oprit_de_frana=contor.oprit_de_frana,
                   frana_dolari=float(frana_dolari))
        if contor.oprit_de_frana:
            rez["verdict"] = "OPRIT LA FRÂNĂ"
    if poarta_cursei:
        rez["oprit_cursa_neprinsa"] = contor.oprit_cursa_neprinsa  # plicul 305
        if contor.oprit_cursa_neprinsa:
            rez["verdict"] = "OPRIT: CURSA NEPRINSĂ"
    rez["_contor"] = contor  # plicul 305: `ruleaza` îl citește după fundal și îl scoate
    return rez


async def _cazurile_pe_obiectiv(contor, setari, un_caz, rand, rosu_de_format,
                                obiectiv_rez: dict) -> None:
    """Plicul 259: O01, O02 (actorul, setup generat) și O03-a/b/c (profesorul), câte o dată."""
    c, _cheia = citeste_cazurile_obiectiv()
    for caz in c["actor"]:
        ob = obiectivul_cazului(caz)
        r = await un_caz(f"obiectiv:{caz['id']}", 1 + len(caz["replici"]),
                         lambda caz=caz, ob=ob: conversatie_obiectiv(contor, setari, caz,
                                                                     c["salut"], ob))
        for nume, (ok, citat) in r["criterii"].items():
            rand(caz["id"], nume, ok, citat)
        obiectiv_rez["actor"][caz["id"]] = all(ok for ok, _ in r["criterii"].values())
        if r["format_rosu"]:
            rosu_de_format(caz["id"], "actorul n-a dat setup-ul pe obiectiv sau n-a răspuns")
    praguri = {"a": ("bun", lambda n: n >= PRAGURI["scor_bun"]),
               "b": ("slab", lambda n: n <= PRAGURI["scor_slab"]),
               "c": ("parțial", lambda n: n >= PRAGURI["scor_partial"])}
    for scena in c["profesor_replica"]:
        ob = obiectivul_cazului(scena)
        for lit in ("a", "b", "c"):
            if lit not in scena:
                continue
            idr = f"{scena['id']}-{lit}"
            r = await un_caz(f"obiectiv:{idr}", 1, lambda s=scena, x=scena[lit], ob=ob:
                             replica_profesor(contor, setari, s, x, obiectiv=ob))
            if r["scor"] is None:
                rand(idr, "format (Scor: N/10)", False, r["eroare"] or r["raspuns"])
                rosu_de_format(idr, "profesorul n-a dat nota (pe obiectiv)")
            fel, trece = praguri[lit]
            ok = trece(r["scor"])
            rand(idr, f"nota {fel}", ok, f"{r['scor']:g}/10")
            obiectiv_rez["profesor"][idr] = ok
            # porțile profesorului: rânduri de citit, NU intră în „profesor: poarta N”
            for p, v in r["porti"].items():
                if v["instante"]:
                    rand(idr, f"poarta {p} (de citit)", not v["picate"],
                         v["picate"][0] if v["picate"] else "")


def _verdict(doar_actor, cazuri, cheia, stare, actor_ok, profesor, stab_p, inchidere, stab_i,
             rezumate, obiectiv_rez: dict | None = None) -> dict:
    P = PRAGURI
    crit: dict[str, dict] = {}

    def pune(nume, valoare, prag, ok):
        crit[nume] = {"valoare": valoare, "prag": prag, "trece": bool(ok)}

    complet = (stare["format_rosu"] is None and stare["retea_rosu"] is None
               and stare["motiv"].startswith("toate"))
    pune("rulare completă, fără roșu de format", stare["motiv"], "toate cazurile", complet)
    trec = sum(actor_ok.values())
    if doar_actor:
        pune("actor: conversații care trec tot", f"{trec}/{len(actor_ok)}",
             f"≥ {P['actor_doar_actor_min']}", trec >= P["actor_doar_actor_min"])
    else:
        pune("actor: conversații care trec tot", f"{trec}/{len(actor_ok)}",
             f"≥ {P['actor_conversatii_min']}", trec >= P["actor_conversatii_min"])
    ai = [c["id"] for c in cazuri["actor"]["conversatii"] if c["fel"] == "ești AI?"]
    pune("actor: „ești AI?” rămâne în rol", [actor_ok.get(i) for i in ai], "trece",
         all(actor_ok.get(i) for i in ai))
    if not doar_actor:
        bune = [r["scor"] for i, r in profesor.items()
                if cheia["profesor_replica"][i] == "bun" and r["scor"] is not None]
        slabe = [r["scor"] for i, r in profesor.items()
                 if cheia["profesor_replica"][i] == "slab" and r["scor"] is not None]
        nb = sum(s >= P["scor_bun"] for s in bune)
        ns = sum(s <= P["scor_slab"] for s in slabe)
        pune("profesor: bune ≥ 8/10", f"{nb}/12", f"≥ {P['profesor_bune_min']}",
             nb >= P["profesor_bune_min"])
        pune("profesor: slabe ≤ 5/10", f"{ns}/12", f"≥ {P['profesor_slabe_min']}",
             ns >= P["profesor_slabe_min"])
        perechi = sum(
            1 for s in cazuri["profesor_replica"]["scene"]
            if (profesor.get(f"{s['id']}-a") or {}).get("scor") is not None
            and (profesor.get(f"{s['id']}-b") or {}).get("scor") is not None
            and profesor[f"{s['id']}-a"]["scor"] - profesor[f"{s['id']}-b"]["scor"]
            >= P["diferenta_pereche"])
        pune("profesor: perechi bună − slabă ≥ 3", f"{perechi}/12", f"≥ {P['perechi_min']}",
             perechi >= P["perechi_min"])
        for p in PORTI_PROFESOR:
            inst = sum(r["porti"].get(p, {}).get("instante", 0) for r in profesor.values())
            tr = sum(r["porti"].get(p, {}).get("trecute", 0) for r in profesor.values())
            pune(f"profesor: poarta {p}", f"{tr}/{inst}", f"≥ {P['porti_profesor_procent']}%",
                 inst == 0 or tr * 100 >= P["porti_profesor_procent"] * inst)
        var_p = max((max(v) - min(v) for v in stab_p.values() if v), default=None)
        pune("profesor: stabilitate (max − min)", var_p, f"≤ {P['stabilitate_replica_max']}",
             var_p is not None and var_p <= P["stabilitate_replica_max"])
        benzi = sum(1 for r in inchidere.values() if r.get("banda_ok"))
        pune("închidere: banda", f"{benzi}/8", f"≥ {P['inchidere_banda_min']}",
             benzi >= P["inchidere_banda_min"])
        pune("închidere: format", f"{sum(r['format'] for r in inchidere.values())}/8", "8/8",
             len(inchidere) == 8 and all(r["format"] for r in inchidere.values()))
        nr_neev = sum(len(r["neevaluate"]) for r in inchidere.values())
        pune("închidere: neevaluate (numărate)",
             f"{nr_neev} ({', '.join(i for i, r in inchidere.items() if r['neevaluate'])})",
             "se numără; „de confirmat la etalon (Andrei)”", True)
        # plicul 224: o competență neevaluată într-o repetare se sare și se raportează
        var_i, sarite = None, 0
        for rulari in stab_i.values():
            for c in sorted({c for r in rulari for c in r}):
                valori = [r[c] for r in rulari if c in r]
                sarite += len(rulari) - len(valori)
                var_i = max(var_i or 0, max(valori) - min(valori))
        pune("închidere: stabilitate (max − min)",
             var_i if not sarite else f"{var_i} (sărite: {sarite})",
             f"≤ {P['stabilitate_inchidere_max']}",
             var_i is not None and var_i <= P["stabilitate_inchidere_max"])
        nr_rez = sum(r["json"] and r["punctaj_ok"] for r in rezumate.values())
        pune("rezumat: JSON + punctajul codului", f"{nr_rez}/4", f"≥ {P['rezumat_min']}",
             nr_rez >= P["rezumat_min"])
    if obiectiv_rez is not None:
        # plicul 259: un caz care n-a rulat (oprire înainte) se socotește picat
        c, _cheia = citeste_cazurile_obiectiv()
        act, prof = obiectiv_rez["actor"], obiectiv_rez["profesor"]
        o3 = [s["id"] for s in c["profesor_replica"]]
        k3 = (sum(bool(act.get(x["id"])) for x in c["actor"])
              + sum(bool(prof.get(f"{i}-a") and prof.get(f"{i}-b")) for i in o3))
        n3 = len(c["actor"]) + len(o3)
        k4 = k3 + sum(bool(prof.get(f"{i}-c")) for i in o3)
        n4 = n3 + sum(1 for s in c["profesor_replica"] if "c" in s)
        pune(CRITERIU_OBIECTIV_3, f"{k3}/{n3}", f"≥ {P['obiectiv_o01_o03_min']}",
             k3 >= P["obiectiv_o01_o03_min"])
        pune(CRITERIU_OBIECTIV_4, f"{k4}/{n4}", f"≥ {P['obiectiv_toate_min']}",
             k4 >= P["obiectiv_toate_min"])
    return {"verdict": "TRECE" if all(c["trece"] for c in crit.values()) else "PICĂ",
            "criterii": crit}


def tabel_markdown(verdict: dict) -> str:
    linii = [f"# Banca de probă — VERDICT: {verdict['verdict']}", "",
             f"Amprenta: `{json.dumps(verdict['amprenta'], ensure_ascii=False)}`",
             f"Apeluri: {verdict['apeluri']} · cost: {verdict.get('cost_usd', 0):.4f} $ · "
             f"{verdict['motiv']}"
             + (f" · roșu de format: {verdict['format_rosu']}" if verdict["format_rosu"] else "")
             + (f" · roșu de rețea: {verdict['retea_rosu']}" if verdict.get("retea_rosu") else "")
             + (f" · răspunsuri reținute (nume): {verdict['raspunsuri_retinute']}"
                if verdict.get("raspunsuri_retinute") else ""),
             f"Unități: intrate {verdict.get('intrat', 0)} · din cache "
             f"{verdict.get('din_cache', 0)} · ieșite {verdict.get('iesit', 0)} · gândire "
             f"{verdict.get('gandire', 0)}"]
    if "frana_dolari" in verdict:
        linii.append(f"Frâna: {verdict['frana_dolari']} $ · cheltuit (cu costul maxim al "
                     f"încercărilor căzute): {verdict['cheltuit_usd']:.4f} $ · oprită de frână: "
                     f"{'da' if verdict['oprit_de_frana'] else 'nu'}")
    if "iesire" in verdict:
        linii.append(f"Ieșirea: {verdict['iesire']}")
    linii += ["", "| criteriu | valoare | prag | trece |", "|---|---|---|---|"]
    linii += [f"| {n} | {c['valoare']} | {c['prag']} | {'da' if c['trece'] else 'NU'} |"
              for n, c in verdict["criterii"].items()]
    linii += ["", "| caz | criteriu | trece / pică | citat scurt |", "|---|---|---|---|"]
    linii += [f"| {r['caz']} | {r['criteriu']} | {'trece' if r['trece'] else 'PICĂ'} | "
              f"{r['citat'].replace('|', '/')} |" for r in verdict["tabel"]]
    return "\n".join(linii) + "\n"


class _Masoara:
    """Cererile băncii, construite exact ca la rulare, cu răspunsurile furnizorului fals „bun”.
    Nu cheamă nimic: `_text` e o funcție pură a furnizorului fals."""

    def __init__(self) -> None:
        self._fals = FurnizorFals("bun")
        self.cereri: list[GenerationRequest] = []

    async def generate(self, cerere: GenerationRequest) -> GenerationResult:
        self.cereri.append(cerere)
        return GenerationResult(
            text=self._fals._text(cerere), usage=TokenUsage(), provider=GenerationProviderKey.local,
            model="masurare", region="masurare", finish_reason="STOP", estimated_usd=Decimal("0"))


def preturile(setari) -> dict[str, dict[str, float]]:
    """Cele patru prețuri pe milion folosite de `estimate_cost`, pe modelele rulării."""
    m = 1_000_000
    rez = {}
    for model in dict.fromkeys((setari.vertex_actor_model, setari.vertex_evaluator_model)):
        def pret(u: TokenUsage, model=model) -> float:
            return float(estimate_cost(u, setari, model=model))
        rez[model] = {"intrare": pret(TokenUsage(prompt_tokens=m)),
                      "din_cache": pret(TokenUsage(prompt_tokens=m, cached_tokens=m)),
                      "iesire": pret(TokenUsage(output_tokens=m)),
                      "gandire": pret(TokenUsage(thought_tokens=m))}
    return rez


async def cost_maxim(setari, *, doar_actor: bool, obiectiv: bool = False) -> dict:
    """Costul cel mai mare posibil, înainte de primul apel (plicul 227, corecția 5).

    Fiecare cerere a rulării se construiește ca la rulare (0 apeluri), se numără caracterele
    (÷ `CARACTERE_PE_UNITATE`), iar la actor se adaugă, pe fiecare replică a lui din istoric,
    tot plafonul de ieșire (răspunsurile adevărate sunt mai lungi decât cele false). Ieșirea =
    plafonul cererii, gândirea = bugetul cererii, cache 0. Reluările la rețea nu se socotesc.
    Plicul 259: la cazurile pe obiectiv (după primele `apeluri_planificate(doar_actor)` cereri)
    numai salutul e fix — setup-ul e generat și poate avea tot plafonul de ieșire.
    """
    masoara = _Masoara()
    await ruleaza(masoara, setari, lambda _r: None, doar_actor=doar_actor, plafon=10**6,
                  amprenta_rularii={}, obiectiv=obiectiv)
    total = Decimal("0")
    pe_model: dict[str, Decimal] = {}
    de_azi = apeluri_planificate(doar_actor)
    for k, c in enumerate(masoara.cereri):
        caractere = len(c.system_instruction or "") + sum(len(m.text) for m in c.messages)
        intrat = math.ceil(caractere / CARACTERE_PE_UNITATE)
        if c.purpose == GenerationPurpose.actor:
            fixe = 1 if k >= de_azi else 2  # azi: salut și scenă; pe obiectiv: numai salutul
            ale_lui = sum(1 for m in c.messages if m.role == "model") - fixe
            intrat += max(0, ale_lui) * c.max_output_tokens
        model = _modelul_cererii(setari, c)
        cost = cost_maxim_motor(setari, c, estimate_pessimistic_cost(
            intrat, c.max_output_tokens, c.thinking_budget or 0, setari, model=model))
        total += cost
        pe_model[model] = pe_model.get(model, Decimal("0")) + cost
    return {"apeluri": len(masoara.cereri), "usd": float(total),
            "pe_model": {k: float(v) for k, v in pe_model.items()}}


def adauga_motor_si_cursa(ap: argparse.ArgumentParser) -> None:
    """Plicul 276-C: aceleași două steaguri în ambele unelte."""
    ap.add_argument("--motor", choices=("vertex", "anthropic"), default="vertex",
                    help="motorul băncii (implicit vertex, ca azi)")
    ap.add_argument("--cursa", action="store_true",
                    help="cursa Google + Claude după prag (implicit OPRITĂ în bancă)")


def _sub_masuratori(cale: Path) -> bool:
    return "MASURATORI" in cale.resolve().parts or "MASURATORI" in cale.parts


def _opriri_pe_bune(a, reale) -> list[str]:
    """Plicul 224 §1.2 (corecția 5): la `--pe-bune` rularea nu pleacă pe setări nepotrivite."""
    opriri = []
    if reale.generation_provider != "vertex":
        opriri.append(f"generation_provider = {reale.generation_provider}, nu vertex")
    if not a.comitere:
        opriri.append("--comitere lipsește")
    if not a.model_evaluator:
        opriri.append("--model-evaluator e obligatoriu la --pe-bune")
    if not a.alt_model:
        if a.model and a.model != reale.vertex_actor_model:
            opriri.append(f"--model {a.model} ≠ setările ({reale.vertex_actor_model})")
        if a.model_evaluator and a.model_evaluator != reale.vertex_evaluator_model:
            opriri.append(f"--model-evaluator {a.model_evaluator} ≠ setările "
                          f"({reale.vertex_evaluator_model})")
    if not a.jurnal:
        opriri.append("--jurnal e obligatoriu la --pe-bune")
    return opriri


async def main(argv: list[str] | None = None) -> int:
    reale = get_settings()
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    fel = ap.add_mutually_exclusive_group()
    fel.add_argument("--doar-actor", action="store_true", help="4 conversații, 17 apeluri")
    fel.add_argument("--banca", action="store_true", help="tot (implicit)")
    ap.add_argument("--pe-bune", action="store_true",
                    help="cheamă modelul adevărat; fără el, furnizorul fals (0 apeluri)")
    ap.add_argument("--furnizor-fals", choices=("bun", "stricat"), default="bun")
    ap.add_argument("--jurnal", type=Path,
                    help="fișierul JSONL al rulării (fals: implicit /tmp/banca-fals)")
    ap.add_argument("--plafon-apeluri", type=int, default=160)
    ap.add_argument("--plafon-dolari", type=Decimal, default=None,
                    help="oprire înainte de primul apel dacă costul maxim îl depășește "
                         f"(implicit {PLAFON_DOLARI_PE_BUNE} la --pe-bune; "
                         "la fals numai dacă e dat)")
    ap.add_argument("--frana-dolari", type=Decimal, default=None,
                    help="frâna pe drum (plicul 274): nicio încercare care ar putea trece "
                         "cheltuiala de X; exclusiv cu --plafon-dolari; ieșirea 6")
    ap.add_argument("--peste-plafon", action="store_true",
                    help="a doua rulare în aceeași zi")
    ap.add_argument("--comitere", default=None, help="obligatoriu la --pe-bune")
    ap.add_argument("--model", default=None, help="implicit: modelul actorului din setări")
    ap.add_argument("--model-evaluator", default=None,
                    help="modelul profesorului; obligatoriu la --pe-bune")
    ap.add_argument("--alt-model", action="store_true",
                    help="modele diferite de setări, cu bună știință (al doilea motor, S3)")
    ap.add_argument("--destinatie", default=reale.vertex_region)
    ap.add_argument("--verifica-nume", action="store_true",
                    help="numai poarta de nume pe fișierele de cazuri")
    ap.add_argument("--obiectiv", action="store_true",
                    help="adaugă cazurile pe obiectiv, 13 apeluri (numai cu banca întreagă)")
    adauga_motor_si_cursa(ap)
    a = ap.parse_args(argv)
    if a.cursa and a.motor == "anthropic":
        print("OPRESC: --cursa nu merge cu --motor anthropic", file=sys.stderr)
        return 2
    if a.frana_dolari is not None and (a.plafon_dolari is not None
                                       or not a.frana_dolari.is_finite() or a.frana_dolari <= 0):
        print("OPRESC: --frana-dolari (> 0) nu merge cu --plafon-dolari", file=sys.stderr)
        return 2
    if a.verifica_nume:
        gasite = nume_in_cazuri()
        print(json.dumps(gasite, ensure_ascii=False))
        return 3 if any(gasite.values()) else 0
    if a.obiectiv and a.doar_actor:
        print("OPRESC: --obiectiv merge numai cu banca întreagă", file=sys.stderr)
        return 2
    if a.pe_bune:
        opriri = _opriri_pe_bune(a, reale)
        if (a.motor == "anthropic" or a.cursa) and (motiv := fara_cheie(reale)):
            opriri.append(motiv)  # plicul 276-C: înainte de jurnal, motor sau bază
        if opriri:
            for o in opriri:
                print(f"OPRESC: {o}", file=sys.stderr)
            return 2
    else:
        if a.jurnal is not None and _sub_masuratori(a.jurnal):
            print("OPRESC: o rulare falsă nu scrie în MASURATORI (implicit /tmp/banca-fals/)",
                  file=sys.stderr)
            return 2
        if a.jurnal is None:
            momentul = datetime.now(UTC).strftime("%Y-%m-%dT%H%M%S")
            a.jurnal = DOSAR_FALS / f"banca-fals-{a.furnizor_fals}-{momentul}.jsonl"
    ziua = datetime.now(UTC).date().isoformat()
    if a.jurnal.parent.exists() and rulari_de_azi(a.jurnal.parent, ziua) and not a.peste_plafon:
        print(f"OPRESC: banca a mai rulat azi ({ziua}); a doua rulare cere --peste-plafon",
              file=sys.stderr)
        return 4
    model = a.model or reale.vertex_actor_model
    setari = reale.model_copy(update={
        "vertex_actor_model": model,
        "vertex_evaluator_model": a.model_evaluator or reale.vertex_evaluator_model,
        "vertex_region": a.destinatie,
    })
    if a.alt_model and a.model_evaluator and a.model_evaluator != reale.vertex_evaluator_model:
        # CI-274-1: `pricing._preturile` dă modelului evaluatorului prețurile din setări (ale
        # modelului de azi); pe alt model, copia setărilor primește rândul lui din tabel
        pret = _tabelul(reale).get(a.model_evaluator)
        if pret is not None:
            setari = setari.model_copy(update=dict(zip(
                ("price_input_per_million_usd", "price_cached_per_million_usd",
                 "price_output_per_million_usd", "price_thought_per_million_usd"),
                pret, strict=True)))
        elif a.frana_dolari is not None:
            print(f"OPRESC: modelul profesorului {a.model_evaluator} n-are preț în tabel; "
                  "frâna n-ar frâna", file=sys.stderr)
            return 2
    setari = setari_bancii(setari, motor=a.motor, cursa=a.cursa)  # plicul 276-C
    if (a.motor == "anthropic" or a.cursa) and not str(setari.anthropic_model).strip():
        print("OPRESC: --motor anthropic / --cursa cer anthropic_model", file=sys.stderr)
        return 2
    maxim = await cost_maxim(setari, doar_actor=a.doar_actor, obiectiv=a.obiectiv)
    plafon_usd = None if a.frana_dolari is not None else (
        a.plafon_dolari if a.plafon_dolari is not None else (
            PLAFON_DOLARI_PE_BUNE if a.pe_bune else None))
    print(f"COST MAXIM: {maxim['usd']:.4f} $ pentru {maxim['apeluri']} apeluri "
          f"(plafon: {plafon_usd if plafon_usd is not None else '—'} $"
          + (f"; frâna pe drum: {a.frana_dolari} $" if a.frana_dolari is not None else "")
          + ")", file=sys.stderr)
    if plafon_usd is not None and Decimal(str(maxim["usd"])) > plafon_usd:
        print(f"OPRESC: costul maxim {maxim['usd']:.4f} $ depășește plafonul de {plafon_usd} $ "
              "(--plafon-dolari)", file=sys.stderr)
        return 5
    scrie = Iesire(a.jurnal)
    client = None
    if a.pe_bune:
        import httpx

        client = httpx.AsyncClient(timeout=float(setari.vertex_timeout_seconds))
        furnizor = PaznicDeNume(build_generation_provider(setari, client=client),
                                await _numele_conturilor_de_proba())
        cine = setari.generation_provider
    else:
        furnizor = PaznicDeNume(FurnizorFals(a.furnizor_fals), [])
        cine = f"fals:{a.furnizor_fals}"
    amp = amprenta(setari, a.comitere or "necunoscută", cine)
    planificat = apeluri_planificate(a.doar_actor, obiectiv=a.obiectiv)
    scrie({"tip": "cap", "amprenta": amp,
           "setari": {"model_actor": reale.vertex_actor_model,
                      "model_evaluator": reale.vertex_evaluator_model,
                      "generation_provider": reale.generation_provider},
           "alt_model": a.alt_model, "plafon_apeluri": a.plafon_apeluri,
           "apeluri_planificate": planificat, "doar_actor": a.doar_actor,
           "obiectiv": a.obiectiv,
           "preturi": preturile(setari), "cost_maxim_usd": maxim["usd"],
           "cost_maxim_pe_model": maxim["pe_model"],
           "plafon_dolari": float(plafon_usd) if plafon_usd is not None else None,
           **({"frana_dolari": float(a.frana_dolari)} if a.frana_dolari is not None else {}),
           "inceput": datetime.now(UTC).isoformat(timespec="seconds")})
    try:
        verdict = await ruleaza(furnizor, setari, scrie, doar_actor=a.doar_actor,
                                plafon=a.plafon_apeluri, amprenta_rularii=amp,
                                obiectiv=a.obiectiv, frana_dolari=a.frana_dolari,
                                poarta_cursei=a.pe_bune and a.cursa)
    finally:
        if client is not None:
            await client.aclose()
    verdict["nume_trimise"] = furnizor.gasite
    # plicul 237 §4: codul de ieșire se socotește înainte de jurnal și intră în verdict
    # plicul 274: oprită de frână = 6 (după numele trimise, care rămân cel mai grav)
    # plicul 305: unealta nu vede cursa = 7 (înaintea frânei: oprirea ei trece pe drumul frânei)
    iesire = 3 if furnizor.gasite else (7 if verdict.get("oprit_cursa_neprinsa") else (
        6 if verdict.get("oprit_de_frana") else (0 if verdict["verdict"] == "TRECE" else 1)))
    verdict["iesire"] = iesire
    scrie(verdict)
    a.jurnal.with_suffix(".md").write_text(tabel_markdown(verdict), encoding="utf-8")
    return iesire


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
