"""Conversația cu voce, partea A — plicul 278-A: alegerea vocii, curățarea textului, bucățile.

Fără rețea: nicio funcție de aici nu cheamă Google. Modulul se importă ÎN fiecare test, ca pe
bază fiecare test să pice singur, cu motivul lui. Toate textele sunt inventate.
"""

from __future__ import annotations

import hashlib
import importlib
import pathlib
from types import SimpleNamespace

import pytest

from codrut.core.config import Settings

RADACINA = pathlib.Path(__file__).resolve().parents[2]

FEMEI = (
    "Ana",
    "Maria",
    "Elena",
    "Ioana",
    "Andreea",
    "Cristina",
    "Mihaela",
    "Raluca",
    "Diana",
    "Simona",
)
BARBATI = (
    "Mihai",
    "Vlad",
    "Radu",
    "Bogdan",
    "Cristian",
    "Alexandru",
    "Dan",
    "Sorin",
    "Adrian",
    "George",
)
CHARON = "ro-RO-Chirp3-HD-Charon"
BARBAT = "ro-RO-Chirp3-HD-Puck"
AOEDE = "ro-RO-Chirp3-HD-Aoede"
DESPINA = "ro-RO-Chirp3-HD-Despina"

TEXT_PROBA_PROFESOR = (
    "Ai spus limpede ce poți face și până când: „Raportul îl termin mâine la 10.” "
    "Asta e asertiv: fără scuze, cu un termen clar.\n\n[🏆 Scor: 8/10]\n\n"
    "**Ai fi putut spune** și ce nu mai intră azi: „Azi nu mai încape, dar mâine la 10 îl ai.”"
    "\n\n— Cody"
)
TEXT_PROBA_PERSONAJ = (
    "Mihai Popescu: „Știu că e vineri, dar raportul ăsta chiar e urgent. "
    "Îl poți termina până diseară?”"
)


@pytest.fixture
def voce():
    return importlib.import_module("codrut.modules.practice.voce")


@pytest.mark.parametrize("loc,prenume", list(enumerate(FEMEI + BARBATI)))
def test_a1_cele_20_de_prenume(voce, loc, prenume) -> None:
    v, t = voce.vocea_personajului(f"{prenume} Pop: „Bună ziua.”")
    if prenume in BARBATI:
        assert v == BARBAT
    else:
        assert v == (AOEDE if loc % 2 == 0 else DESPINA)  # locul 1, 3, 5, 7, 9 → Aoede
    assert t == "Bună ziua."


@pytest.mark.parametrize(
    "text",
    [
        "Tudor Crețu: „Da.”",
        "Alex Pîrvu: „Da.”",
        "Daniela Pop: „Da.”",
        "Anamaria Pop: „Da.”",
        "Ana-Maria Pop: „Da.”",
        "mihai pop: „Da.”",
        "„Fără nume la început.”",
        "Sunt Cody, partenerul tău de exersare — un AI.\n\n*„Robot”... asta e tot?*",
        "Radu Pop:",
        "",
    ],
)
def test_a2_nerecunoscute_fara_voce(voce, text) -> None:
    assert voce.vocea_personajului(text) == (None, "")


def test_a3_profesorul_mereu_charon(voce) -> None:
    assert voce.vocea_profesorului("Ai fost clar.") == (CHARON, "Ai fost clar.")
    v, t = voce.vocea_profesorului("Mihai Pop: „Profesorul nu caută nume.”")
    assert v == CHARON and t == "Mihai Pop: „Profesorul nu caută nume.”"
    assert voce.vocea_profesorului("   \n\n  ") == (None, "")


def test_a4_curatarea(voce) -> None:
    assert voce.curata("Bine.\n\n[🏆 Scor: 10/10]\n\nCum îi răspunzi acum?") == (
        "Bine.\n\nCum îi răspunzi acum?"
    )
    assert voce.curata("Text\n\n***\n\nAltul — Cody") == "Text\n\nAltul"
    assert voce.curata("## Titlu\n_Subliniat_ și 🏆 emoji ✅ aici []") == (
        "Titlu\nSubliniat și emoji aici"
    )
    assert voce.curata("**Gras** și *aplecat*") == "Gras și aplecat"
    assert voce.curata("Rămâne la fel.") == "Rămâne la fel."
    _, prof = voce.vocea_profesorului(TEXT_PROBA_PROFESOR)
    _, pers = voce.vocea_personajului(TEXT_PROBA_PERSONAJ)
    assert (len(prof), len(pers)) == (210, 81)
    assert hashlib.sha256(prof.encode()).hexdigest() == (
        "b40db2d9d60c8adf7f6d29d71e46924188d2d4de4bddf3d4f51544c2569d00e3"
    )
    assert hashlib.sha256(pers.encode()).hexdigest() == (
        "1308c17d961ef249fcb6f112ac8977d99726d93ec9aa82b10f2f04be06d72557"
    )


def _rand(**kw):
    baza = {
        "role": "actor",
        "text": "",
        "text_actor": None,
        "text_evaluator": None,
        "evaluare_stare": None,
    }
    baza.update(kw)
    return SimpleNamespace(**baza)


def test_a5_bucatile_randului_fara_retea(voce) -> None:
    aprins = Settings(tts_enabled=True)
    oprit = Settings(tts_enabled=False)
    rand = _rand(text_actor="Elena: „Bine.”", text_evaluator="Ai fost clar.", evaluare_stare="gata")
    assert voce.bucatile_randului(rand, oprit) == []
    assert voce.bucatile_randului(_rand(role="participant", text="Ceva."), aprins) == []
    assert [b.rol for b in voce.bucatile_randului(rand, aprins)] == ["personaj", "profesor"]
    for stare in ("vine", "lipsa"):
        r = _rand(text_actor="Elena: „Bine.”", text_evaluator="Ai fost clar.", evaluare_stare=stare)
        assert [b.rol for b in voce.bucatile_randului(r, aprins)] == ["personaj"]
    prima = _rand(text="Bună! Sunt Cody. Începem?")
    assert [b.rol for b in voce.bucatile_randului(prima, aprins)] == ["scena"]
    zi = SimpleNamespace(teacher_text="Ai fost clar și scurt.")
    assert voce.bucatile_replicii_zilei(zi, True, aprins) == []
    assert voce.bucatile_replicii_zilei(zi, False, oprit) == []
    [b] = voce.bucatile_replicii_zilei(zi, False, aprins)
    assert (b.rol, b.voce, b.text) == ("profesor", CHARON, "Ai fost clar și scurt.")
    lung = SimpleNamespace(teacher_text="a" * 101)
    assert (
        voce.bucatile_replicii_zilei(lung, False, Settings(tts_enabled=True, tts_max_litere=100))
        == []
    )


def test_a5b_limita_in_octeti(voce) -> None:
    # CI-278A-9: o cerere Google primește cel mult 5.000 de octeți; „ș”/„ț” au câte 2.
    text = "ș" * 2990
    assert len(text) <= 3000 and len(text.encode("utf-8")) > 4800
    zi = SimpleNamespace(teacher_text=text)
    assert voce.bucatile_replicii_zilei(zi, False, Settings(tts_enabled=True)) == []
    r = _rand(text_actor=f"Elena: „{text}”")
    assert voce.bucatile_randului(r, Settings(tts_enabled=True)) == []


def test_a6_setarile(voce, monkeypatch) -> None:
    for k in ("CODRUT_TTS_ENABLED", "CODRUT_TTS_ENDPOINT"):
        monkeypatch.delenv(k, raising=False)
    s = Settings()
    assert s.tts_enabled is False
    assert s.tts_endpoint == "https://eu-texttospeech.googleapis.com"


def test_a8_lista_de_nume_e_cea_din_prompturi(voce) -> None:
    from codrut.modules.practice import prompts

    assert voce.FEMEI is prompts.NUME_FEMEI and voce.BARBATI is prompts.NUME_BARBATI
    assert voce.FEMEI == FEMEI and voce.BARBATI == BARBATI


def test_p1_paza_live_aprins_numai_comutatorul() -> None:
    # Plicul 322 (pachetul 26): vocea aprinsă pe live; nicio altă setare a vocii nu se schimbă
    # pe live.
    text = (RADACINA / "compose.prod.yaml").read_text(encoding="utf-8")
    gasite = [
        (serviciu, rand.strip())
        for serviciu, bloc in _blocuri_de_serviciu(text).items()
        for rand in bloc.splitlines()
        if "tts" in rand.lower()
    ]
    rand_aprins = 'CODRUT_TTS_ENABLED: "true"'
    assert gasite == [("backend", rand_aprins), ("worker", rand_aprins)]
    assert text.lower().count("tts") == 2


def _blocuri_de_serviciu(text: str) -> dict[str, str]:
    blocuri: dict[str, list[str]] = {}
    curent = None
    for rand in text.splitlines():
        if rand.startswith("  ") and not rand.startswith("   ") and rand.rstrip().endswith(":"):
            curent = rand.strip()[:-1]
            blocuri[curent] = []
        elif curent is not None:
            blocuri[curent].append(rand)
    return {k: "\n".join(v) for k, v in blocuri.items()}


def test_p2_paza_proba_aprinsa_numai_la_testbackend() -> None:
    text = (RADACINA / "infra/test/compose.test.yaml").read_text(encoding="utf-8")
    rand = 'CODRUT_TTS_ENABLED: "true"'
    assert text.count(rand) == 1
    blocuri = _blocuri_de_serviciu(text)
    assert rand in blocuri["testbackend"]
    assert all(rand not in v for k, v in blocuri.items() if k != "testbackend")


B = (
    "Situația: ești șeful echipei, iar Elena a întârziat cu raportul.\n"
    "Obiectivul tău: să ceri un termen clar, fără reproșuri."
)
SETUP = B + "\n\nElena: „Știu, știu… am avut mult de lucru săptămâna asta.”"

# (nume, text, text_actor, text_evaluator, evaluare_stare, max_litere, așteptat)
CAZURI_A7 = [
    (
        "c01-setup",
        None,
        SETUP,
        None,
        None,
        3000,
        [
            ("scena", CHARON, B),
            ("personaj", AOEDE, "Știu, știu… am avut mult de lucru săptămâna asta."),
        ],
    ),
    (
        "c02-bold",
        None,
        "**Mihai:** „Da, recunosc că am greșit.”",
        None,
        None,
        3000,
        [("personaj", BARBAT, "Da, recunosc că am greșit.")],
    ),
    ("c03-nume-strain", None, "Tudor Crețu: „Dezastru? Serios?”", None, None, 3000, []),
    ("c04-fara-nume", None, "„Termenele? Adică raportul?”", None, None, 3000, []),
    (
        "c05-recunoastere",
        None,
        "Sunt Cody, partenerul tău de exersare — un AI.\n\nIoana: „Robot… asta e tot?”",
        None,
        None,
        3000,
        [
            ("scena", CHARON, "Sunt Cody, partenerul tău de exersare — un AI."),
            ("personaj", DESPINA, "Robot… asta e tot?"),
        ],
    ),
    (
        "c06-salut-din-text",
        "Bună! Ești gata să exersăm o discuție despre termene? 🙂",
        None,
        None,
        None,
        3000,
        [("scena", CHARON, "Bună! Ești gata să exersăm o discuție despre termene?")],
    ),
    (
        "c07-acelasi-personaj",
        None,
        "Radu: „Bine.”\nRadu: „Mai vorbim mâine.”",
        None,
        None,
        3000,
        [("personaj", BARBAT, "Bine.\nMai vorbim mâine.")],
    ),
    (
        "c08-doi-oameni",
        None,
        "Ana: „Eu zic da.”\nMihai: „Eu zic nu.”",
        None,
        None,
        3000,
        [("personaj", AOEDE, "Eu zic da."), ("personaj", BARBAT, "Eu zic nu.")],
    ),
    (
        "c09-cu-nota",
        None,
        "Elena: „Bine, vineri la 12.”",
        "Ai cerut clar un termen.\n\n[🏆 Scor: 9/10]\n\n— Cody",
        "gata",
        3000,
        [
            ("personaj", AOEDE, "Bine, vineri la 12."),
            ("profesor", CHARON, "Ai cerut clar un termen."),
        ],
    ),
    (
        "c10-nota-vine",
        None,
        "Elena: „Bine, vineri la 12.”",
        None,
        "vine",
        3000,
        [("personaj", AOEDE, "Bine, vineri la 12.")],
    ),
    (
        "c11-feedback",
        None,
        "",
        "Până acum ai fost clar.",
        None,
        3000,
        [("profesor", CHARON, "Până acum ai fost clar.")],
    ),
    (
        "c12-un-apel",
        "Mihai: „Și ce propui?”\n\n***\n\nBună întrebare de clarificare. [🏆 Scor: 7/10]",
        None,
        None,
        None,
        3000,
        [
            ("personaj", BARBAT, "Și ce propui?"),
            ("profesor", CHARON, "Bună întrebare de clarificare."),
        ],
    ),
    ("c13-nume-gol", None, "Radu:", None, None, 3000, []),
    (
        "c14-situatia",
        None,
        "Situația: Ana întârzie.",
        None,
        None,
        3000,
        [("scena", CHARON, "Situația: Ana întârzie.")],
    ),
    (
        "c15-sapte-randuri",
        None,
        "Ana: „1.”\nMihai: „2.”\nAna: „3.”\nMihai: „4.”\nAna: „5.”\nMihai: „6.”\nAna: „7.”",
        None,
        None,
        3000,
        [
            ("personaj", AOEDE, "1."),
            ("personaj", BARBAT, "2."),
            ("personaj", AOEDE, "3."),
            ("personaj", BARBAT, "4."),
            ("personaj", AOEDE, "5."),
            ("personaj", BARBAT, "6."),
        ],
    ),
    ("c16-prea-lung", None, "Elena: „Un text mai lung de zece litere.”", None, None, 10, []),
    (
        "c17-nota-lipsa",
        None,
        "Elena: „Bine.”",
        "_Evaluare nelivrată._",
        "lipsa",
        3000,
        [("personaj", AOEDE, "Bine.")],
    ),
]


@pytest.mark.parametrize("caz", CAZURI_A7, ids=[c[0] for c in CAZURI_A7])
def test_a7_bucatile_anexei_2(voce, caz) -> None:
    _, text, ta, te, st, mx, asteptat = caz
    b = voce.bucatile_replicii(text, ta, te, st, mx)
    assert [(x.rol, x.voce, x.text) for x in b] == asteptat
