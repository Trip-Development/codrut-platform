"""Plicul 290: așteptările din fundal nu se agață din cauza unei sarcini rămase de la altă buclă."""

import asyncio

import pytest

from codrut.modules.practice import cursa_motoare, service, voce

CAZURI = [
    (service, "_NOTE_IN_LUCRU", "asteapta_notele"),
    (voce, "_PREGATIRI", "asteapta_pregatirile"),
    (cursa_motoare, "_IN_FUNDAL", "asteapta_in_fundal"),
]


@pytest.mark.parametrize(("modul", "setul", "functia"), CAZURI)
def test_sarcina_altei_bucle_nu_agata(modul, setul, functia) -> None:
    veche = asyncio.new_event_loop()
    try:
        ramasa = veche.create_task(asyncio.sleep(3600))
    finally:
        veche.close()
    sarcini = getattr(modul, setul)
    sarcini.add(ramasa)
    try:
        asyncio.run(asyncio.wait_for(getattr(modul, functia)(), timeout=2))
    finally:
        sarcini.discard(ramasa)
    assert ramasa not in sarcini
