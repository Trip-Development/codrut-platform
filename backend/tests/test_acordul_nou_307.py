"""Acordul nou — plicul 307 ([276-text-date] = da, 18 decembrie).

Paragrafele 1–3 ale acordului spun acum că replica poate ajunge și la Claude (Anthropic), posibil
în afara UE. Textul e al lui Andrei, cuvânt cu cuvânt, verificat prin amprente; restul acordului
rămâne neschimbat. Amprenta acordului se schimbă, deci acordul se cere din nou.
"""

from __future__ import annotations

import hashlib

from codrut.modules.practice import acord

AMPRENTE_PARAGRAFE = (
    "2c24cbb79362b30b54e8c831087962502d62e3b0adbbaa8a5f5ab6400422750f",
    "99ac43bfb576f8cf439011ab796b5659a5612d53ff3a55d183ccb235d0e44e3d",
    "ec88506e5ef821ba71ea1c610147a27a80ef8158b01a8fae8a2b6a2ac6be1fe5",
)
AMPRENTA_NOUA = "9fcfe2715ca12103cdbecd0aaca27f62dc9acdfc2f65d7080be9d21cde4c990c"
AMPRENTA_VECHE = "eb34c357b1d40607e4ae57eb224c6b0930d8c24f061e5be03e11533e03905ba9"


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def test_a1_paragrafele_1_3_sunt_textul_aprobat() -> None:
    primele = [p.replace(acord.LOC_COD, "[codul omului]") for p in acord.PARAGRAFE[:3]]
    assert [_sha(p) for p in primele] == list(AMPRENTE_PARAGRAFE)


def test_a2_restul_acordului_e_neschimbat() -> None:
    assert len(acord.PARAGRAFE) == 5
    assert acord.TITLU == "Exersează cu Cody"
    assert acord.PARAGRAFE[3] == (
        "Conversațiile tale sunt păstrate în aplicație pe durata programului și sunt șterse la "
        "finalul acestuia. Până atunci, în aplicație le poate consulta doar trainerul tău. "
        "Poți cere oricând ștergerea lor mai devreme."
    )
    assert acord.PARAGRAFE[4] == (
        "Compania ta nu vede nimic individual, doar rezultate de grup, fără nume."
    )
    assert acord.BIFA == "Am înțeles și vreau să încep."


def test_a3_amprenta_acordului_e_cea_noua() -> None:
    assert acord.AMPRENTA == AMPRENTA_NOUA
    assert acord.AMPRENTA != AMPRENTA_VECHE


def test_a4_textul_vechi_nu_mai_e_si_anthropic_e_numit() -> None:
    for paragraf in acord.PARAGRAFE:
        assert "datele păstrate în Uniunea Europeană" not in paragraf
        assert "sistemului AI" not in paragraf
    assert "Anthropic" in acord.PARAGRAFE[0]
    assert "Statele Unite" in acord.PARAGRAFE[0]


def test_a5_codul_omului_intra_tot_in_paragraful_2() -> None:
    assert acord.paragrafele_pentru("Fox 34")[1] == (
        "Aici intri sub un cod: Fox 34. Numele tău nu e trimis sistemelor AI."
    )
