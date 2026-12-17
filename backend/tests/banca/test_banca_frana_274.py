"""Frâna pe drum a băncii mari, `--frana-dolari X` — plicul 274 (motorul 2).

Înaintea fiecărei încercări spre furnizor (apel sau reluare la rețea): dacă
`cheltuit + 2 × costul maxim al cererii > X`, nu se mai cheamă nimic, rularea se oprește curat
(ca la `--plafon-apeluri`), verdictul se scrie, iar ieșirea e 6 („OPRIT LA FRÂNĂ”).
`cheltuit` = costul apelurilor încheiate + costul maxim al fiecărei încercări căzute.
Cu frâna, poarta de pornire a costului maxim (ieșirea 5) nu se aplică.
Fără frână, nimic nu se schimbă. Plus prețul profesorului pe alt model (CI-274-1).

Ieșirea nouă: 6 (liberă în `rulare_banca.main` la ținta 40a886c: 0–5 folosite).
Niciun apel spre model: furnizorii sunt falși.
"""

from __future__ import annotations

import json
from decimal import Decimal

import pytest

from codrut.contracts.generation import GenerationError
from codrut.core.config import get_settings
from codrut.tools.banca import rulare_banca as rb
from codrut.tools.probe_automate import PaznicDeNume


def _randuri(jurnal) -> list[dict]:
    return [json.loads(x) for x in jurnal.read_text(encoding="utf-8").splitlines()]


def _pasi(randuri: list[dict]) -> list[dict]:
    return [p for r in randuri if r["tip"] == "sesiune" for p in r["pasi"]]


class _Numara(rb.FurnizorFals):
    """Furnizorul fals „bun”, care numără cererile primite."""

    chemari = 0

    async def generate(self, cerere):
        type(self).chemari += 1
        return await super().generate(cerere)


class _CadeLaPrimul(rb.FurnizorFals):
    """Primul apel cade (eroarea dată), restul merg; păstrează prima cerere."""

    def __init__(self, cod: str) -> None:
        super().__init__("bun")
        self.cod = cod
        self.chemari = 0
        self.prima = None

    async def generate(self, cerere):
        self.chemari += 1
        if self.chemari == 1:
            self.prima = cerere
            raise GenerationError("Vertex AI request failed: X", code=self.cod)
        return await super().generate(cerere)


class _Scrie:
    def __init__(self) -> None:
        self.randuri: list[dict] = []

    def __call__(self, obiect: dict) -> None:
        self.randuri.append(obiect)


async def _ruleaza(furnizor_intern, frana: Decimal | None):
    scrie = _Scrie()
    verdict = await rb.ruleaza(
        PaznicDeNume(furnizor_intern, []),
        get_settings(),
        scrie,
        doar_actor=True,
        plafon=200,
        amprenta_rularii={"furnizor": "fals:test"},
        frana_dolari=frana,
    )
    return verdict, scrie.randuri


async def _maxim_primului_apel() -> Decimal:
    """Costul maxim al primei cereri a băncii `--doar-actor` (A01, replica 1)."""
    f = _CadeLaPrimul("vertex_bad_request")
    await _ruleaza(f, None)
    return rb.cost_maxim_cerere(get_settings(), f.prima)


# --- 1. frâna mică: oprire curată, ieșirea 6, nicio cerere după oprire ------------------------


async def test_frana_mica_opreste_curat_cu_iesirea_6(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(rb, "FurnizorFals", _Numara)
    _Numara.chemari = 0
    maxim = await _maxim_primului_apel()
    frana = (maxim * 7).quantize(Decimal("0.000001"))  # câteva apeluri, nu toate 17
    _Numara.chemari = 0
    jurnal = tmp_path / "f1" / "a.jsonl"
    jurnal.parent.mkdir()
    iesire = await rb.main(["--doar-actor", "--frana-dolari", str(frana), "--jurnal", str(jurnal)])
    assert iesire == 6
    randuri = _randuri(jurnal)
    verdict = randuri[-1]
    assert verdict["tip"] == "verdict"
    assert verdict["iesire"] == 6
    assert verdict["verdict"] == "OPRIT LA FRÂNĂ"
    assert verdict["oprit_de_frana"] is True
    assert verdict["frana_dolari"] == float(frana)
    assert verdict["cheltuit_usd"] <= float(frana)
    assert verdict["motiv"] == "oprită la frâna în dolari"
    # după oprire, nicio cerere: fiecare cerere primită e un pas din jurnal
    pasi = _pasi(randuri)
    assert 0 < _Numara.chemari < 17
    assert _Numara.chemari == len(pasi)
    assert "Frâna:" in jurnal.with_suffix(".md").read_text(encoding="utf-8")


# --- 2. frâna mare: același verdict ca fără frână ---------------------------------------------


async def test_frana_mare_lasa_rularea_ca_fara_frana(tmp_path) -> None:
    fara = tmp_path / "f2a" / "a.jsonl"
    cu = tmp_path / "f2b" / "b.jsonl"
    fara.parent.mkdir()
    cu.parent.mkdir()
    assert await rb.main(["--doar-actor", "--jurnal", str(fara)]) == 0
    assert await rb.main(["--doar-actor", "--frana-dolari", "100", "--jurnal", str(cu)]) == 0
    v_fara, v_cu = _randuri(fara)[-1], _randuri(cu)[-1]
    assert v_cu["verdict"] == v_fara["verdict"] == "TRECE"
    assert v_cu["criterii"] == v_fara["criterii"]
    assert v_cu["apeluri"] == v_fara["apeluri"] == 17
    assert v_cu["oprit_de_frana"] is False
    assert v_cu["cheltuit_usd"] == pytest.approx(v_cu["cost_usd"], abs=1e-9)


# --- 3. un apel căzut adaugă costul lui maxim ---------------------------------------------------


async def test_apelul_cazut_adauga_costul_maxim() -> None:
    maxim = await _maxim_primului_apel()
    f = _CadeLaPrimul("vertex_bad_request")  # nu e de rețea: nu se reia
    verdict, _ = await _ruleaza(f, Decimal("100"))
    assert verdict["oprit_de_frana"] is False
    assert verdict["cheltuit_usd"] == pytest.approx(verdict["cost_usd"] + float(maxim), abs=1e-6)


# --- 4. frâna și plafonul în dolari, deodată = ieșirea 2, fără jurnal ------------------------


async def test_frana_si_plafonul_deodata_iesirea_2(tmp_path) -> None:
    jurnal = tmp_path / "f4" / "a.jsonl"
    iesire = await rb.main(
        ["--doar-actor", "--frana-dolari", "0.13", "--plafon-dolari", "1", "--jurnal", str(jurnal)]
    )
    assert iesire == 2
    assert not jurnal.exists()


# --- 5. la pe-bune, cu frâna, costul maxim mare nu mai oprește pornirea (CI-274-2) -------------


async def test_pe_bune_cu_frana_costul_maxim_mare_nu_da_5(tmp_path, monkeypatch) -> None:
    reale = get_settings().model_copy(update={"generation_provider": "vertex"})
    monkeypatch.setattr(rb, "get_settings", lambda: reale)
    monkeypatch.setattr(rb, "build_generation_provider", lambda *_a, **_k: rb.FurnizorFals("bun"))

    async def _fara_nume():
        return []

    async def _maxim_mare(*_a, **_k):
        return {"apeluri": 17, "usd": 2.0, "pe_model": {}}

    monkeypatch.setattr(rb, "_numele_conturilor_de_proba", _fara_nume)
    monkeypatch.setattr(rb, "cost_maxim", _maxim_mare)
    # modelul din tabel: cu frâna, un profesor fără preț = ieșirea 2 (CI-274-1)
    baza = [
        "--doar-actor",
        "--pe-bune",
        "--alt-model",
        "--comitere",
        "abc1234",
        "--model",
        "gemini-3.5-flash-lite",
        "--model-evaluator",
        "gemini-3.5-flash-lite",
    ]
    fara = tmp_path / "f5a" / "a.jsonl"
    assert await rb.main([*baza, "--jurnal", str(fara)]) == 5
    assert not fara.exists()
    cu = tmp_path / "f5b" / "b.jsonl"
    assert await rb.main([*baza, "--frana-dolari", "5", "--jurnal", str(cu)]) == 0
    cap = _randuri(cu)[0]
    assert cap["frana_dolari"] == 5.0
    assert cap["cost_maxim_usd"] == 2.0
    assert cap["plafon_dolari"] is None
    # profesor fără preț în tabel + frâna = ieșirea 2, fără jurnal
    fara_pret = tmp_path / "f5c" / "c.jsonl"
    argv = [*baza[:-1], "alt-prof", "--frana-dolari", "5", "--jurnal", str(fara_pret)]
    assert await rb.main(argv) == 2
    assert not fara_pret.exists()


# --- 6. fără frână, verdictul nu are cheile noi --------------------------------------------------


async def test_fara_frana_verdictul_ramane_ca_azi(tmp_path) -> None:
    jurnal = tmp_path / "f6" / "a.jsonl"
    jurnal.parent.mkdir()
    assert await rb.main(["--doar-actor", "--jurnal", str(jurnal)]) == 0
    randuri = _randuri(jurnal)
    for cheie in ("cheltuit_usd", "oprit_de_frana", "frana_dolari"):
        assert cheie not in randuri[-1]
        assert cheie not in randuri[0]
    assert "Frâna:" not in jurnal.with_suffix(".md").read_text(encoding="utf-8")


# --- 7. reluarea la rețea trece și ea prin frână ------------------------------------------------


async def test_reluarea_trece_prin_frana() -> None:
    maxim = await _maxim_primului_apel()
    # încercarea 1: 0 + 2 × maxim ≤ frâna → pleacă și cade (rețea); reluarea:
    # maxim (căzută) + 2 × maxim > frâna → nu mai pleacă
    f = _CadeLaPrimul("vertex_network_error")
    verdict, randuri = await _ruleaza(f, (maxim * Decimal("2.5")).quantize(Decimal("0.000001")))
    assert f.chemari == 1
    assert verdict["oprit_de_frana"] is True
    assert verdict["cheltuit_usd"] == pytest.approx(float(maxim), abs=1e-6)
    # cu frâna mare, reluarea pleacă, iar încercarea căzută se plătește
    f = _CadeLaPrimul("vertex_network_error")
    verdict, randuri = await _ruleaza(f, Decimal("100"))
    assert f.chemari == 18
    assert sum(1 for p in _pasi(randuri) if p.get("reluat")) == 1
    assert verdict["cheltuit_usd"] == pytest.approx(verdict["cost_usd"] + float(maxim), abs=1e-6)


# --- 8. prețul profesorului pe alt model (CI-274-1) --------------------------------------------


async def test_pretul_profesorului_pe_alt_model(tmp_path) -> None:
    s = get_settings()
    cu = tmp_path / "f8a" / "a.jsonl"
    cu.parent.mkdir()
    assert (
        await rb.main(
            [
                "--doar-actor",
                "--alt-model",
                "--model",
                "gemini-3.5-flash-lite",
                "--model-evaluator",
                "gemini-3.5-flash-lite",
                "--frana-dolari",
                "100",
                "--jurnal",
                str(cu),
            ]
        )
        == 0
    )
    preturi = _randuri(cu)[0]["preturi"]
    assert list(preturi) == ["gemini-3.5-flash-lite"]
    assert preturi["gemini-3.5-flash-lite"] == pytest.approx(
        {"intrare": 0.30, "din_cache": 0.03, "iesire": 2.50, "gandire": 2.50}
    )
    # fără --alt-model, rândul rămâne ca azi: profesorul = prețurile din setări
    fara = tmp_path / "f8b" / "b.jsonl"
    fara.parent.mkdir()
    assert (
        await rb.main(
            [
                "--doar-actor",
                "--model",
                "gemini-3.5-flash-lite",
                "--model-evaluator",
                "gemini-3.5-flash-lite",
                "--jurnal",
                str(fara),
            ]
        )
        == 0
    )
    assert _randuri(fara)[0]["preturi"]["gemini-3.5-flash-lite"] == pytest.approx(
        {
            "intrare": float(s.price_input_per_million_usd),
            "din_cache": float(s.price_cached_per_million_usd),
            "iesire": float(s.price_output_per_million_usd),
            "gandire": float(s.price_thought_per_million_usd),
        }
    )
