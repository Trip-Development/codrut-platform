"""Plicul 302: baza de date rulează pe o versiune fixă, aleasă prin amprenta imaginii.

Eticheta mobilă (17-bookworm) lăsa orice punere să schimbe baza pe nevăzute. O versiune nouă se pune
numai printr-un plic care schimbă, pe față, rândul din ambele fișiere.

Plicul 306: proba urmează live (PostgreSQL 17.11, citită la P66); c6 cere exact imaginea de pe live.
"""

import re
from pathlib import Path

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
LIVE = PROJECT_ROOT / "compose.yaml"
PROBA = PROJECT_ROOT / "infra" / "test" / "compose.test.yaml"
FORMA = re.compile(r"^postgres:17\.\d+-bookworm@sha256:[0-9a-f]{64}$")
# Citită pe live la P66, 18.12; live e referința — [302-postgres]; se schimbă numai printr-un plic
# care spune ce versiune și de ce, după o citire pe live.
IMAGINEA_DE_PE_LIVE = (
    "postgres:17.11-bookworm"
    "@sha256:051f7b7b3abdd564d5d1bd1e8c4b9c1b6e77087d1dd22020ede611c096a272e0"
)


def _serviciile(cale: Path) -> dict:
    return yaml.safe_load(cale.read_text(encoding="utf-8"))["services"]


def test_c1_baza_din_compose_yaml_are_versiunea_si_amprenta_fixe():
    imagine = _serviciile(LIVE)["db"]["image"]
    assert FORMA.match(imagine), f"compose.yaml, db: etichetă mobilă: {imagine}"


def test_c2_baza_probei_are_versiunea_si_amprenta_fixe():
    imagine = _serviciile(PROBA)["testdb"]["image"]
    assert FORMA.match(imagine), f"compose.test.yaml, testdb: etichetă mobilă: {imagine}"


def test_c3_proba_si_live_folosesc_aceeasi_imagine():
    assert _serviciile(PROBA)["testdb"]["image"] == _serviciile(LIVE)["db"]["image"]


def test_c4_prod_si_dev_nu_suprascriu_imaginea_bazei():
    for nume in ("compose.prod.yaml", "compose.dev.yaml"):
        baza = _serviciile(PROJECT_ROOT / nume).get("db") or {}
        assert "image" not in baza, f"{nume} suprascrie imaginea bazei: {baza.get('image')}"


def test_c5_nicio_alta_baza_postgres_in_cele_doua_fisiere():
    for cale, asteptat in ((LIVE, {"db"}), (PROBA, {"testdb"})):
        gasite = {
            nume
            for nume, serviciu in _serviciile(cale).items()
            if "postgres" in str(serviciu.get("image", "")).split("@")[0]
        }
        assert gasite == asteptat, f"{cale.name}: {gasite}"


def test_c6_baza_e_exact_imaginea_de_pe_live():
    assert _serviciile(LIVE)["db"]["image"] == IMAGINEA_DE_PE_LIVE
    assert _serviciile(PROBA)["testdb"]["image"] == IMAGINEA_DE_PE_LIVE
