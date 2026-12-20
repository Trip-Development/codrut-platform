"""Cursa gata de cheie — plicul 315 (CI-276C1-4; CONTROLOR DUPĂ 276-A, obs. 3 și 4).

t1–t2: rândul jurnalului când Google și Claude se termină în același pas.
t3–t4: costul pierdut al lui Claude se ADUNĂ la cel deja pus pe eroarea lui Google.
t5–t6: unealta de probe automate nu pornește cursa, oricare ar fi mediul.
Furnizori FALȘI, zero rețea, cheie FALSĂ în `tmp_path`, zero apeluri plătite.
"""

from __future__ import annotations

import asyncio
import logging
from decimal import Decimal

import pytest

from codrut.contracts.generation import GenerationError
from codrut.core.config import Settings
from test_cursa_motoare import (  # noqa: F401 — fixture-ul autouse golește starea cursei
    CHEIE_FALSA,
    Fals,
    _starea_goala,
    cerere,
    cursa,
    maxim_claude,
)


async def _egalitate(tmp_path, g: Fals, c: Fals):
    """Claude pornește după prag; apoi amândoi primesc drumul deodată (același pas)."""
    req = cerere()
    sarcina = asyncio.create_task(cursa(tmp_path, g, c).generate(req))
    while c.cereri == 0:
        await asyncio.sleep(0.01)
    g.drum.set()
    c.drum.set()
    return req, await sarcina


async def test_t1_egalitate_claude_cu_text_rezerva_pornita_fara_eroare(tmp_path, caplog) -> None:
    caplog.set_level(logging.INFO)
    g, c = Fals("g", cost="0.002"), Fals("c", cost="0.003")
    _req, r = await _egalitate(tmp_path, g, c)
    assert r.model == "g"
    assert not c.anulat  # Claude s-a terminat, nu a fost anulat: e egalitate, nu „anulata”
    assert "castigator=vertex" in caplog.text
    assert "rezerva=pornita" in caplog.text
    assert "cod_rezerva=-" in caplog.text
    assert "gol_rezerva" not in caplog.text
    assert "cost_celalalt_fel=real" in caplog.text
    assert r.estimated_usd == Decimal("0.002") + Decimal("0.003")


async def test_t2_egalitate_claude_fara_text_ramane_eroare(tmp_path, caplog) -> None:
    caplog.set_level(logging.INFO)
    g, c = Fals("g", cost="0.002"), Fals("c", text="", cost="0.0007")
    _req, r = await _egalitate(tmp_path, g, c)
    assert r.model == "g"
    assert "rezerva=eroare" in caplog.text
    assert "cod_rezerva=gol_rezerva" in caplog.text
    assert r.estimated_usd == Decimal("0.002") + Decimal("0.0007")


async def test_t3_amandoua_cad_costul_dinainte_se_aduna(tmp_path) -> None:
    eg = GenerationError("g", code="vertex_rate_limited", http_status=429)
    eg.cost_risipit_usd = Decimal("0.0005")  # type: ignore[attr-defined] — ca de ComutareMotoare
    ec = GenerationError("c", code="vertex_http_error", http_status=500)
    g, c = Fals("g", imediat=True, eroare=eg), Fals("c", imediat=True, eroare=ec)
    req = cerere()
    with pytest.raises(GenerationError) as prins:
        await cursa(tmp_path, g, c).generate(req)
    assert prins.value is eg
    assert prins.value.cost_risipit_usd == Decimal("0.0005") + maxim_claude(tmp_path, req)


async def test_t4_amandoua_cad_fara_cost_dinainte_ca_azi(tmp_path) -> None:
    eg = GenerationError("g", code="vertex_rate_limited", http_status=429)
    ec = GenerationError("c", code="vertex_http_error", http_status=500)
    g, c = Fals("g", imediat=True, eroare=eg), Fals("c", imediat=True, eroare=ec)
    req = cerere()
    with pytest.raises(GenerationError) as prins:
        await cursa(tmp_path, g, c).generate(req)
    assert prins.value.cost_risipit_usd == maxim_claude(tmp_path, req)


class _Santinela(Exception):
    pass


async def _setarile_uneltei(tmp_path, monkeypatch) -> Settings:
    """Rulează `probe_automate.main` până la `build_generation_provider`; ține setările."""
    from codrut.tools import probe_automate

    cheie = tmp_path / "cheie-anthropic"
    cheie.write_text(CHEIE_FALSA, encoding="utf-8")
    mediul = Settings(
        motor2_cursa_enabled=True,
        anthropic_model="claude-haiku-5-5",
        anthropic_api_key_path=str(cheie),
    )
    primite: list[Settings] = []

    def spion(setari, **_k):
        primite.append(setari)
        raise _Santinela

    async def fara_baza() -> list[str]:
        return []

    monkeypatch.setattr(probe_automate, "get_settings", lambda: mediul)
    monkeypatch.setattr(probe_automate, "build_generation_provider", spion)
    monkeypatch.setattr(probe_automate, "_numele_conturilor_de_proba", fara_baza)
    argv = [
        "--sesiuni", "roleplay:1",
        "--jurnal", str(tmp_path / "j" / "r.jsonl"),
        "--model", "model-fals-315",
        "--destinatie", "destinatie-falsa-315",
    ]  # fmt: skip
    with pytest.raises(_Santinela):
        await probe_automate.main(argv)
    assert len(primite) == 1
    return primite[0]


async def test_t5_probe_automate_fara_cursa_chiar_cu_mediul_aprins(tmp_path, monkeypatch) -> None:
    setari = await _setarile_uneltei(tmp_path, monkeypatch)
    assert setari.motor2_cursa_enabled is False
    assert setari.vertex_actor_model == "model-fals-315"
    assert setari.vertex_evaluator_model == "model-fals-315"
    assert setari.vertex_region == "destinatie-falsa-315"


async def test_t6_cu_cursa_intoarce_motorul_de_azi(tmp_path, monkeypatch) -> None:
    from codrut.modules.practice.cursa_motoare import CursaMotoare, cu_cursa

    setari = await _setarile_uneltei(tmp_path, monkeypatch)
    assert (tmp_path / "cheie-anthropic").exists()  # cheia (falsă) e de față
    baza = Fals("g")
    p = cu_cursa(baza, setari, ("vertex",))
    assert p is baza
    assert type(p) is not CursaMotoare
