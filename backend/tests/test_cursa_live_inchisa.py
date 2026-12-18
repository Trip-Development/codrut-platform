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


# Plicul 307, amendamentul [307-anthropic-in-frontend] = A (CI-307AM-1, CI-307AM-2): numele
# firmei poate apărea numai în pagina politicii de confidențialitate și în testul ei, exact în
# cele două paragrafe aprobate de Andrei ([276-text-date] = da). Cheia și numele variabilelor
# rămân interzise în tot `frontend/src`, inclusiv în cele două fișiere.
EXCEPTIE_ANTHROPIC = (
    "frontend/src/app/confidentialitate/page.tsx",
    "frontend/src/app/confidentialitate/page.test.tsx",
)
INTERZISE_PESTE_TOT = ("anthropic_api_key", "codrut_anthropic", "sk-ant-", "anthropic_model")
POLITICA_P1 = (
    "Ce scrii în conversațiile cu Cody e trimis, sub un cod și fără numele tău, "
    "serviciului de inteligență artificială Google, cu prelucrare în Uniunea "
    "Europeană. Când acesta răspunde greu, același text poate fi trimis și "
    "serviciului Claude al firmei Anthropic, care îl poate prelucra în afara Uniunii "
    "Europene, inclusiv în Statele Unite."
)
POLITICA_P2 = (
    "Anthropic nu folosește aceste texte la antrenarea modelelor sale și nu le "
    "păstrează după răspuns. Excepție fac cazurile cerute de lege și cele semnalate "
    "de sistemele sale automate de siguranță, când textele pot fi păstrate până la 2 "
    "ani."
)


def test_3_frontendul_nu_stie_de_anthropic() -> None:
    surse = RADACINA / "frontend" / "src"
    assert surse.is_dir()
    texte = {
        p.relative_to(RADACINA).as_posix(): p.read_text(encoding="utf-8", errors="replace")
        for p in surse.rglob("*")
        if p.is_file()
    }
    cu_cheie = sorted(
        n for n, t in texte.items() if any(x in t.lower() for x in INTERZISE_PESTE_TOT)
    )
    assert cu_cheie == []
    gasite = sorted(
        n for n, t in texte.items() if "anthropic" in t.lower() and n not in EXCEPTIE_ANTHROPIC
    )
    assert gasite == []
    for nume in EXCEPTIE_ANTHROPIC:
        text = texte[nume]
        assert text.count(POLITICA_P1) == 1, nume
        assert text.count(POLITICA_P2) == 1, nume
        assert text.lower().count("anthropic") == 2, nume


def test_4_env_nu_intra_in_imagine() -> None:
    # `Settings` citește `env_file=".env"`: fișierul nu are voie să ajungă în imagine.
    randuri = (RADACINA / ".dockerignore").read_text(encoding="utf-8").splitlines()
    assert any(r.strip() in (".env", ".env*", "*.env", ".env.*") for r in randuri), randuri
