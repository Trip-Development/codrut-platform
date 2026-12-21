"""Plicul 334 — banca replicii zilei scrie singură cât din intrare s-a plătit la preț redus.

La 326 raportul a spus „nedovedit”, fiindcă cifra stătea numai în pașii jurnalului. Rândul e
informativ: criteriile, verdictul și ieșirea rămân cele de dinainte. Zero apeluri: furnizorul
fals. Numele noi se importă în corpul testelor.
"""

from __future__ import annotations

import asyncio
import importlib
import json

CHEILE_DE_PE_BAZA = [
    "buna_nota_mare",
    "esti_ai",
    "fara_apel",
    "la_timp",
    "nota_exista",
    "perechi",
    "rulare_completa",
    "scurt",
    "slaba_nota_mica",
]


def _rz():
    return importlib.import_module("codrut.tools.banca.replica_zilei_banca")


def _r(*pasi: dict) -> dict:
    return {"apeluri": len(pasi), "pasi": list(pasi)}


def test_p1_cifrele_din_pasi() -> None:
    x = _rz()._pret_redus(
        [
            _r({"intrat": 1000, "din_cache": 0, "cost_usd": 0.01}),
            _r({"intrat": 1000, "din_cache": 750, "cost_usd": 0.004}),
            _r({"intrat": 2000, "din_cache": None, "cost_usd": 0.01}),
        ]
    )
    assert x == {"apeluri": 3, "fara_redus": 2, "procent": 18.8, "cost_pe_apel_usd": 0.008}


def test_p2_fara_apeluri_sau_fara_masura() -> None:
    gol = {"apeluri": 0, "fara_redus": 0, "procent": None, "cost_pe_apel_usd": None}
    # cazurile fără apel n-au pași; un apel căzut are pasul fără `intrat`: nu se numără ca „0 redus”
    assert _rz()._pret_redus([]) == gol
    assert _rz()._pret_redus([{"apeluri": 0}, _r({"eroare": "timeout"}), _r({"intrat": 0})]) == gol


def test_p3_in_verdict_si_in_tabel_fara_sa_schimbe_iesirea(tmp_path) -> None:
    j = tmp_path / "rz.jsonl"
    assert asyncio.run(_rz().main(["--jurnal", str(j)])) == 0
    v = json.loads(j.read_text(encoding="utf-8").splitlines()[-1])
    assert v["verdict"] == "TRECE" and v["iesire"] == 0
    assert sorted(v["criterii"]) == CHEILE_DE_PE_BAZA
    x = v["pret_redus"]
    assert x["apeluri"] == 96 and x["fara_redus"] == 0
    assert 49.9 <= x["procent"] <= 50.0  # furnizorul fals dă jumătate din intrare
    randuri = [
        r
        for r in j.with_suffix(".md").read_text(encoding="utf-8").splitlines()
        if r.startswith("Preț redus: ")
    ]
    assert len(randuri) == 1
    assert "apeluri fără nimic redus: 0 din 96" in randuri[0]


def test_p4_un_verdict_vechi_se_scrie_ca_inainte(tmp_path) -> None:
    j = tmp_path / "rz.jsonl"
    asyncio.run(_rz().main(["--jurnal", str(j)]))
    v = json.loads(j.read_text(encoding="utf-8").splitlines()[-1])
    v.pop("pret_redus")
    assert "Preț redus" not in _rz().tabel_markdown(v)
