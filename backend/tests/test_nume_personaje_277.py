"""Personajul își ia prenumele numai din lista lui Andrei — plicul 277 ([277-text-nume], 6 dec).

Textul de mai jos e fișa `SPEC-CODY/FISE/L7-nume-personaje-aprobat.txt`, scrisă aici de script,
octet cu octet (amprenta `f23838b4…`). Nimeni nu-l reformulează: orice schimbare cere „da”-ul
lui Andrei. Lista din cod (`NUME_FEMEI`, `NUME_BARBATI`) e aceeași cu lista din text.
Numele noi se importă în corpul testelor, ca roșul pe bază să fie al testului, nu al importului.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

TEXT_APROBAT_277 = 'Numele personajului îl alegi DOAR din lista de mai jos, după genul lui. Femei: Ana, Maria, Elena, Ioana, Andreea, Cristina, Mihaela, Raluca, Diana, Simona. Bărbați: Mihai, Vlad, Radu, Bogdan, Cristian, Alexandru, Dan, Sorin, Adrian, George. Folosești numai prenumele, fără nume de familie. Înaintea fiecărei replici a personajului scrii prenumele lui, urmat de două puncte.'  # noqa: E501
AMPRENTA_277 = "f23838b4ec30c12c463a35bd7d5f7c1caa76b84ea7f8f293f83e6ace86ab712c"
BUCATI_277 = (
    "DOAR din lista de mai jos",
    "fără nume de familie",
    "Înaintea fiecărei replici a personajului scrii prenumele lui",
)
BACKEND = Path(__file__).resolve().parents[1]
CALE = BACKEND / "src" / "codrut" / "modules" / "practice" / "prompts" / "actor.md"
AMPRENTA_ACTOR_MD_BAZA = "e0bb998ce837bc24f51ca507cb9334aa1e2d3f581ed48f0d5ebc5c9b06cf43a4"
OMUL = "Fox 34"


def _listele_din_text() -> tuple[list[str], list[str]]:
    femei = TEXT_APROBAT_277.split("Femei: ", 1)[1].split(". Bărbați: ", 1)[0].split(", ")
    barbati = TEXT_APROBAT_277.split("Bărbați: ", 1)[1].split(". ", 1)[0].split(", ")
    return femei, barbati


def test_textul_e_cel_aprobat() -> None:
    octeti = TEXT_APROBAT_277.encode("utf-8")
    assert hashlib.sha256(octeti).hexdigest() == AMPRENTA_277
    assert len(octeti) == 383
    assert "\n" not in TEXT_APROBAT_277
    assert not any(c in TEXT_APROBAT_277 for c in "şţŞŢ")


def test_textul_e_in_actor_md_o_data() -> None:
    from codrut.modules.practice.prompts import ACTOR_PROMPT

    assert CALE.read_bytes().count(TEXT_APROBAT_277.encode("utf-8")) == 1
    assert ACTOR_PROMPT.count(TEXT_APROBAT_277) == 1


def test_textul_e_paragraf_dupa_setup() -> None:
    from codrut.modules.practice.prompts import ACTOR_PROMPT

    paragrafe = ACTOR_PROMPT.split("\n\n")
    assert TEXT_APROBAT_277 in paragrafe
    i = paragrafe.index(TEXT_APROBAT_277)
    assert paragrafe[i - 1].startswith("SETUP (o singură dată):")
    assert paragrafe[i + 1].startswith("ÎN ROLUL PERSONAJULUI:")


def test_actor_md_e_baza_plus_paragraful() -> None:
    octeti = CALE.read_bytes()
    text = TEXT_APROBAT_277.encode("utf-8")
    # întâi: paragraful e acolo (pe bază `replace` n-ar schimba nimic) — CI-277-4
    assert octeti.count(text) == 1
    fara = octeti.replace(text + b"\n\n", b"", 1)
    assert hashlib.sha256(fara).hexdigest() == AMPRENTA_ACTOR_MD_BAZA


def test_ambele_drumuri_primesc_textul() -> None:
    from codrut.modules.practice.prompts import (
        get_prompts_pe_meserii,
        get_system_prompt_for_kind,
    )

    for h in range(5):
        un_apel = get_system_prompt_for_kind("roleplay", name=OMUL, history_length=h)
        actor, profesor = get_prompts_pe_meserii(name=OMUL, history_length=h)
        for mod in ("knowledge", "coaching"):
            alt = get_system_prompt_for_kind(mod, name=OMUL, history_length=h)
            assert not any(b in alt for b in BUCATI_277), (mod, h)
        assert not any(b in profesor for b in BUCATI_277), h
        assert un_apel.count(TEXT_APROBAT_277) == 1, h
        assert actor.count(TEXT_APROBAT_277) == 1, h


def test_textul_sta_intr_un_singur_loc() -> None:
    surse = BACKEND / "src" / "codrut"
    frontend = BACKEND.parent / "frontend" / "src"
    assert surse.is_dir()
    assert frontend.is_dir()
    gasite: dict[str, set[str]] = {}
    fisiere = [p for p in surse.rglob("*") if p.suffix in (".py", ".md", ".json")]
    fisiere += [p for p in frontend.rglob("*") if p.suffix in (".ts", ".tsx")]
    for p in fisiere:
        continut = p.read_text(encoding="utf-8", errors="replace")
        for bucata in (TEXT_APROBAT_277, *BUCATI_277):
            if bucata in continut:
                gasite.setdefault(bucata, set()).add(str(p.relative_to(BACKEND.parent)))
    asteptat = {"backend/src/codrut/modules/practice/prompts/actor.md"}
    assert gasite == {b: asteptat for b in (TEXT_APROBAT_277, *BUCATI_277)}


def test_lista_din_cod_e_lista_din_text() -> None:
    from codrut.modules.practice.prompts import NUME_BARBATI, NUME_FEMEI, NUME_PERSONAJ

    femei, barbati = _listele_din_text()
    assert list(NUME_FEMEI) == femei
    assert list(NUME_BARBATI) == barbati
    pe_rand = [n for pereche in zip(femei, barbati, strict=True) for n in pereche]
    assert list(NUME_PERSONAJ) == pe_rand
    assert len(NUME_PERSONAJ) == 20
    assert len(set(NUME_PERSONAJ)) == 20
    assert all(len(n.split()) == 1 for n in NUME_PERSONAJ)


def test_personajul_primeste_numai_prenume_din_lista() -> None:
    from codrut.modules.practice.prompts import (
        NUME_PERSONAJ,
        _numele_personajului,
        bloc_de_nume,
        regula_setupului_la_doua_apeluri,
    )

    for n in range(60):
        for prenume in ("Fox", "Ana", "Mihai", ""):
            nume = _numele_personajului(n, prenume)
            assert nume in NUME_PERSONAJ, (n, prenume, nume)
            assert len(nume.split()) == 1, (n, prenume, nume)
            assert nume != prenume, (n, prenume)
            bloc = bloc_de_nume({"nr_roleplay_anterioare": n}, prenume)
            assert f"PERSONAJUL SE NUMEȘTE {nume}." in bloc, (n, prenume)
        nume_fox = _numele_personajului(n, "Fox")
        regula = regula_setupului_la_doua_apeluri({"nr_roleplay_anterioare": n}, OMUL)
        assert f"„{nume_fox}:”" in regula, n


def test_versiunea() -> None:
    from codrut.modules.practice.prompts import CODY_PROMPT_VERSION

    assert CODY_PROMPT_VERSION == "v3.17"
