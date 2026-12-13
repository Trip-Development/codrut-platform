"""Cursa nu se poate aprinde pe live, iar cheia nu ajunge în browser — plicul 276-A (§3,
„live închis” 1–3, CI-276A-4).

Citește fișiere din depozit, fără rețea.
"""

from __future__ import annotations

import re
from pathlib import Path

RADACINA = Path(__file__).resolve().parents[2]
RANDURI_PROBA = (
    "CODRUT_MOTOR2_CURSA_ENABLED: ${CODRUT_MOTOR2_CURSA_ENABLED:-true}",
    "CODRUT_ANTHROPIC_MODEL: ${CODRUT_ANTHROPIC_MODEL:-claude-haiku-5-5}",
    "CODRUT_ANTHROPIC_API_KEY_PATH: /run/codrut-anthropic/cheie",
    "- /etc/codrut/anthropic:/run/codrut-anthropic:ro",
)


def test_1_live_si_dev_nu_au_cursa() -> None:
    for nume in ("compose.prod.yaml", "compose.yaml", "compose.dev.yaml"):
        text = (RADACINA / nume).read_text(encoding="utf-8")
        assert "MOTOR2" not in text, nume
        assert "ANTHROPIC" not in text, nume
        assert "anthropic" not in text, nume


def _servicii(text: str) -> dict[str, str]:
    """Blocul fiecărui serviciu de sub `services:` (indentare de 2 spații)."""
    blocuri: dict[str, str] = {}
    nume = None
    for rand in text.splitlines():
        m = re.match(r"^  ([a-z][a-z0-9_-]*):\s*$", rand)
        if m:
            nume = m.group(1)
            blocuri[nume] = ""
            continue
        if re.match(r"^\S", rand):
            nume = None
        if nume is not None:
            blocuri[nume] += rand + "\n"
    return blocuri


def test_2_proba_are_randurile_in_fiecare_serviciu_cu_cheia_google() -> None:
    text = (RADACINA / "infra" / "test" / "compose.test.yaml").read_text(encoding="utf-8")
    cu_cheie = {n: b for n, b in _servicii(text).items() if "cody-vertex.json" in b}
    assert len(cu_cheie) >= 2, sorted(cu_cheie)
    for nume, bloc in cu_cheie.items():
        for rand in RANDURI_PROBA:
            assert rand in bloc, (nume, rand)


def test_3_frontendul_nu_stie_de_anthropic() -> None:
    surse = RADACINA / "frontend" / "src"
    assert surse.is_dir()
    gasite = [
        str(p.relative_to(RADACINA))
        for p in surse.rglob("*")
        if p.is_file() and "anthropic" in p.read_text(encoding="utf-8", errors="replace").lower()
    ]
    assert gasite == []


def test_4_env_nu_intra_in_imagine() -> None:
    # `Settings` citește `env_file=".env"`: fișierul nu are voie să ajungă în imagine.
    randuri = (RADACINA / ".dockerignore").read_text(encoding="utf-8").splitlines()
    assert any(r.strip() in (".env", ".env*", "*.env", ".env.*") for r in randuri), randuri
