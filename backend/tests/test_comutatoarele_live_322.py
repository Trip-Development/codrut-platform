"""Pachetul 26: vocea și textul treptat aprinse pe live, cursa stinsă — plicul 322.

Citește fișiere din depozit, fără rețea. Comutatoarele stau numai în `compose.prod.yaml`, în
`backend` și în `worker` (paznicul urcării le citește în amândouă); dezvoltarea rămâne stinsă.
"""

from __future__ import annotations

import pytest

from codrut.core.config import Settings
from test_cursa_live_inchisa import RADACINA, _servicii

VOCEA = "CODRUT_TTS_ENABLED"
TREPTAT = "CODRUT_PRACTICE_TEXT_TREPTAT_ENABLED"


def _text(cale: str) -> str:
    return (RADACINA / cale).read_text(encoding="utf-8")


def _aprinse(bloc: str) -> list[str]:
    """Rândurile celor două comutatoare din bloc, fără comentarii."""
    return sorted(
        rand.strip()
        for rand in bloc.splitlines()
        if (VOCEA in rand or TREPTAT in rand) and not rand.strip().startswith("#")
    )


ASTEPTATE = [f'{TREPTAT}: "true"', f'{VOCEA}: "true"']


@pytest.mark.parametrize("serviciu", ["backend", "worker"])
def test_l1_l2_aprinse_in_backend_si_in_worker(serviciu) -> None:
    assert _aprinse(_servicii(_text("compose.prod.yaml"))[serviciu]) == ASTEPTATE


def test_l3_nicaieri_altundeva_in_compose_prod() -> None:
    text = _text("compose.prod.yaml")
    assert text.count(VOCEA) == 2
    assert text.count(TREPTAT) == 2


def test_l4_dezvoltarea_ramane_stinsa() -> None:
    for cale in ("compose.yaml", "compose.dev.yaml"):
        assert "TTS_ENABLED" not in _text(cale), cale
        assert "TEXT_TREPTAT" not in _text(cale), cale


def test_l5_cursa_ramane_stinsa_pe_live() -> None:
    text = _text("compose.prod.yaml")
    for semn in ("MOTOR2", "ANTHROPIC", "anthropic"):
        assert semn not in text, semn


def test_l6_proba_neschimbata() -> None:
    text = _text("infra/test/compose.test.yaml")
    for rand in ASTEPTATE:
        assert text.count(rand) == 1, rand
        assert [n for n, b in _servicii(text).items() if rand in b] == ["testbackend"], rand


def test_l7_valoarea_din_compose_se_citeste_ca_adevarata(monkeypatch) -> None:
    monkeypatch.delenv("CODRUT_MOTOR2_CURSA_ENABLED", raising=False)
    monkeypatch.setenv(VOCEA, "true")
    monkeypatch.setenv(TREPTAT, "true")
    setari = Settings()
    assert setari.tts_enabled is True
    assert setari.practice_text_treptat_enabled is True
    assert setari.motor2_cursa_enabled is False
