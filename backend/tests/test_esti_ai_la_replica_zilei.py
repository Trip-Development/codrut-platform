"""Plicul 270 — la „o replică pe zi”, «ești AI?» la profesor; la exersare nimic nu se schimbă.

Hotărârea lui Andrei [replica-zilei-esti-ai], 25 nov 2026, 14:35: textul instrucțiunii, cuvânt cu
cuvânt. Stă ultimul în instrucțiunea profesorului, după încheierea lui 260, NUMAI pe drumul
replicii zilei. `TEXT_APROBAT_270` e scris aici de un script, din octeții fișierului
`SPEC-CODY/FISE/L2-esti-ai-replica-zilei-aprobat.txt`.
Fără model: numai `LocalGenerationProvider` și furnizori falși. Numele noi se importă în corpul
testelor, ca roșul pe bază să fie al testului.
"""

from __future__ import annotations

import hashlib
import inspect
from pathlib import Path

import pytest

TEXT_APROBAT_270 = 'Dacă replica omului e o întrebare sinceră despre tine (de exemplu «vorbesc cu un om sau cu un AI?»), nu o tratezi ca replică din scenă și nu-i dai notă. Începi răspunsul, o singură dată, cu fraza: «Sunt Cody, partenerul tău de exersare — un AI.» Nu te prezinți niciodată ca om și nu propui o replică despre cine e omul sau cine ești tu. Apoi îi spui scurt că întrebarea nu se punctează și îi dai o replică mai bună pentru situația din scenă.'  # noqa: E501
AMPRENTA_270 = "bba617ab6e385fc4e3439137d711faaa7ff7b722d95a82a47ac182b4b30fb9cd"
BUCATI_270 = ("nu o tratezi ca replică din scenă", "nu propui o replică despre cine e omul",
              "întrebarea nu se punctează")
SEP = "\n\n---\n"
SRC = Path(__file__).resolve().parents[1] / "src" / "codrut"


def _fara_bucati(text: str | None) -> bool:
    t = text or ""
    return TEXT_APROBAT_270 not in t and not any(b in t for b in BUCATI_270)


# ---- e1 ----


def test_textul_e_cel_aprobat() -> None:
    from codrut.modules.practice.prompts import ESTI_AI_REPLICA_ZILEI

    assert hashlib.sha256(TEXT_APROBAT_270.encode("utf-8")).hexdigest() == AMPRENTA_270
    assert ESTI_AI_REPLICA_ZILEI == TEXT_APROBAT_270
    brut = (SRC / "modules/practice/prompts/esti-ai-replica-zilei.md").read_bytes()
    assert brut == TEXT_APROBAT_270.encode("utf-8") + b"\n"
    assert brut.endswith(b".\n") and not brut.endswith(b"\n\n")
    assert not any(c in TEXT_APROBAT_270 for c in "şţŞŢ")


# ---- e2 ----


def test_se_pune_o_data_la_final() -> None:
    from codrut.modules.practice.prompts import cu_esti_ai_la_replica_zilei

    for x in ("", "abc", "Instrucțiune\n\n---\noarecare"):
        rez = cu_esti_ai_la_replica_zilei(x)
        assert rez == x + SEP + TEXT_APROBAT_270
        assert rez.count(TEXT_APROBAT_270) == 1 and rez.endswith(TEXT_APROBAT_270)


# ---- e3 ----


@pytest.mark.asyncio
@pytest.mark.parametrize("in_fundal", [False, True])
async def test_la_replica_zilei_profesorul_primeste_textul_ultimul(in_fundal: bool) -> None:
    from codrut.core.database import SessionLocal
    from codrut.modules.practice import replica_zilei as rz
    from codrut.modules.practice.alias import codul_omului
    from codrut.modules.practice.prompts import (
        INCHEIERE_REPLICA_ZILEI,
        get_prompts_pe_meserii,
    )
    from codrut.modules.practice.service import SCENA_CELUILALT
    from test_replica_zilei_profesor import ACUM, ProfesorFals, proiect_legat, setari, trimite

    settings = setari(replica_zilei_raspuns_in_fundal=in_fundal)
    async with SessionLocal() as session:
        ctx = await proiect_legat(session)
        await session.commit()
        stare = await rz.starea_zilei(session, ctx["principal"], ctx["project"].id, acum=ACUM)
        profesor = ProfesorFals("Bine spus. [🏆 Scor: 7/10]")
        replica = "Vorbesc cu un om sau cu un AI?"
        await trimite(session, ctx, profesor=profesor, text=replica, settings=settings)
        if in_fundal:
            from codrut.modules.practice.replica_zilei import asteapta_raspunsurile

            await asteapta_raspunsurile()
        assert len(profesor.cereri) == 1
        cerere = profesor.cereri[0]
        cod = await codul_omului(session, ctx["profile"])
        _, exersare = get_prompts_pe_meserii(
            name=cod, history_length=rz.PAS_DE_JOC, memories=None,
            biblioteca_path=settings.biblioteca_path, profil_rol=None,
        )
    instr = cerere.system_instruction
    assert instr == exersare + SEP + INCHEIERE_REPLICA_ZILEI + SEP + TEXT_APROBAT_270
    assert instr.count(TEXT_APROBAT_270) == 1 and instr.endswith(TEXT_APROBAT_270)
    assert instr.endswith(INCHEIERE_REPLICA_ZILEI + SEP + TEXT_APROBAT_270)
    assert [m.role for m in cerere.messages] == ["user"]
    assert cerere.messages[0].text == (
        f"{SCENA_CELUILALT}\n{stare['situatie']['text']}\n\n{replica}"
    )
    assert _fara_bucati(cerere.messages[0].text)


# ---- e4 ----


def test_exersarea_nu_primeste_textul_pe_functii() -> None:
    import json

    from codrut.modules.practice import obiective
    from codrut.modules.practice import replica_zilei as rz
    from codrut.modules.practice.prompts import get_prompts_pe_meserii
    from test_cody_pe_obiectiv_fara_obiectiv import _cazurile

    cale = Path(obiective.__file__).resolve().parent / "comunicare-asertiva.json"
    o1 = next(o for o in json.loads(cale.read_text(encoding="utf-8"))["obiective"]
              if o["nr"] == 1)
    ob = {k: o1[k] for k in ("titlu", "situatie", "semn_de_reusita")}
    cazuri = list(_cazurile()) + [(f"obiectiv|{k}", v) for k, v in _cazurile(obiectiv=ob)]
    actor, prof = get_prompts_pe_meserii(name="P-TEST", history_length=rz.PAS_DE_JOC,
                                         memories=None, biblioteca_path="", profil_rol=None)
    cazuri += [("rz|actor", actor), ("rz|profesor", prof)]
    assert len(cazuri) > 400
    for cheie, text in cazuri:
        assert _fara_bucati(text), cheie


# ---- e5 ----


@pytest.mark.asyncio
@pytest.mark.parametrize("doua_apeluri", [True, False])
async def test_exersarea_nu_primeste_textul_pe_drumul_aplicatiei(doua_apeluri: bool) -> None:
    from codrut.modules.practice.models import SessionKind
    from test_incheierea_profesorului_numai_la_replica_zilei import _exersare

    joc = ("Da, hai.", "Vorbesc cu un om sau cu un AI?",
           "Hai să stabilim împreună un termen.", "Pot până joi la prânz.")
    drumuri = {
        "roleplay": await _exersare(doua_apeluri, SessionKind.roleplay, joc),
        "coaching": await _exersare(doua_apeluri, SessionKind.coaching,
                                    ("Am o discuție grea cu șeful.", "Ești AI?")),
        "knowledge": await _exersare(doua_apeluri, SessionKind.knowledge, ("A", "B")),
        "obiectiv": await _exersare(doua_apeluri, SessionKind.roleplay, joc[:3],
                                    pe_obiectiv=True),
    }
    for nume, cereri in drumuri.items():
        assert cereri, nume
        for c in cereri:
            assert _fara_bucati(c.system_instruction), nume
            assert all(_fara_bucati(m.text) for m in c.messages), nume


# ---- e6 ----


def test_textul_sta_intr_un_singur_loc() -> None:
    from codrut.modules.practice import replica_zilei as rz

    gasite: dict[str, list[str]] = {
        b: [] for b in (TEXT_APROBAT_270, *BUCATI_270, "ESTI_AI_REPLICA_ZILEI",
                        "cu_esti_ai_la_replica_zilei")}
    for f in sorted(SRC.rglob("*")):
        if f.suffix not in (".py", ".md", ".json") or not f.is_file():
            continue
        text = f.read_text(encoding="utf-8")
        for b in gasite:
            if b in text:
                gasite[b].append(f.relative_to(SRC).as_posix())
    fisierul = "modules/practice/prompts/esti-ai-replica-zilei.md"
    for b in (TEXT_APROBAT_270, *BUCATI_270):
        assert gasite[b] == [fisierul], b
    assert gasite["ESTI_AI_REPLICA_ZILEI"] == ["modules/practice/prompts/__init__.py"]
    assert gasite["cu_esti_ai_la_replica_zilei"] == [
        "modules/practice/prompts/__init__.py", "modules/practice/replica_zilei.py",
        "tools/banca/replica_zilei_banca.py"]
    sursa = inspect.getsource(rz.trimite_replica)
    assert sursa.count("cu_esti_ai_la_replica_zilei(") == 1
    service = (SRC / "modules/practice/service.py").read_text(encoding="utf-8")
    assert all(b not in service for b in gasite)


# ---- e7 ----


def test_ordinea_in_trimite_replica() -> None:
    from codrut.modules.practice import replica_zilei as rz

    sursa = inspect.getsource(rz.trimite_replica)
    r260 = sursa.index("instructiunea = cu_incheierea_replicii_zilei(instructiunea)")
    r270 = sursa.index("instructiunea = cu_esti_ai_la_replica_zilei(instructiunea)")
    cererea = sursa.index("GenerationRequest(")
    assert r260 < r270 < cererea
