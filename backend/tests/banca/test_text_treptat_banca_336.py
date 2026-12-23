"""Plicul 336 — banca textului care apare treptat. Zero apeluri: furnizorul fals.

Numele noi se importă în corpul testelor, ca roșul să fie pe fiecare test, nu la colectare.
"""

from __future__ import annotations

import asyncio
import importlib
import inspect
import json
from decimal import Decimal

from codrut.core.config import get_settings


def _tt():
    return importlib.import_module("codrut.tools.banca.text_treptat_banca")


def _ruleaza(furnizor, **kw) -> tuple[dict, list[dict]]:
    tt, randuri = _tt(), []
    setari = tt.setari_bancii(get_settings())
    return asyncio.run(tt.ruleaza(furnizor, setari, randuri.append, **kw)), randuri


def test_t1_primele_cuvinte_vin_inaintea_sfarsitului() -> None:
    v, randuri = _ruleaza(_tt().FurnizorFalsTreptat(pauza_s=0.02), conversatii=2)
    assert v["verdict"] == "TRECE" and v["replici"] == v["planificate"] == 8
    for r in (x for caz in randuri for x in caz["replici"] if x["bucati"]):
        assert 0 < r["ms_prima"] < r["ms_total"]
    assert v["ms_castigate"]["mediana"] > 0


def test_t2_un_rand_de_regie_iesit_pe_jumatate_se_vede() -> None:
    tt = _tt()
    final = "*Revine în rol:*\n\nMara: „Bine, hai să vedem ce avem de făcut până joi dimineață.”"
    assert tt.se_potriveste("Mara: „Bine, hai să vedem ce", final)
    assert tt.se_potriveste("", final)
    assert not tt.se_potriveste("*Revine în", final)
    assert not tt.se_potriveste("Nota ta", "Mara: „Da.”\n***\nNota ta e 8.")


def test_t3_o_replica_scurta_nu_pica_dar_una_lunga_fara_bucati_da() -> None:
    tt = _tt()
    buna = {
        "ms_prima": 5,
        "ms_total": 9,
        "bucati": 2,
        "eroare": None,
        "potrivita": True,
        "scurta": False,
    }
    fara = {**buna, "ms_prima": None, "bucati": 0}
    assert (
        tt.verdictul([buna, {**fara, "scurta": True}], 2, False, Decimal(0))["verdict"] == "TRECE"
    )
    v = tt.verdictul([buna, fara], 2, False, Decimal(0))
    assert v["verdict"] == "PICĂ" and not v["criterii"]["cel_putin_o_bucata"]
    assert tt.verdictul([], 0, False, Decimal(0))["verdict"] == "PICĂ"

    class Alb(tt.FurnizorFalsTreptat):
        async def generate_stream(self, cerere, la_delta):
            await la_delta("\n\n")
            return await self.generate(cerere)

    assert not _ruleaza(Alb(), conversatii=1)[0]["criterii"]["cel_putin_o_bucata"]


def test_t4_un_apel_cazut_pica() -> None:
    tt = _tt()

    class Cade(tt.FurnizorFalsTreptat):
        async def generate_stream(self, cerere, la_delta):
            await la_delta("Mara: „" + "începutul unei replici destul de lungi ca să iasă ")
            raise RuntimeError("rupt")

    v, _ = _ruleaza(Cade(), conversatii=1)
    assert v["verdict"] == "PICĂ" and v["replici"] == 0 and v["cazute"] == 4
    assert tt.iesirea(v) == 1


def test_t5_frana_opreste_inainte_de_primul_apel() -> None:
    v, randuri = _ruleaza(_tt().FurnizorFalsTreptat(), frana=Decimal("0.000001"))
    assert v["oprit_de_frana"] and _tt().iesirea(v) == 6
    assert v["cost_usd"] == 0 and len(randuri) == 1 and randuri[0]["replici"] == []


def test_t6_cap_coada_numai_cifre_in_jurnal(tmp_path) -> None:
    j = tmp_path / "tt.jsonl"
    assert asyncio.run(_tt().main(["--jurnal", str(j)])) == 0
    randuri = [json.loads(x) for x in j.read_text(encoding="utf-8").splitlines()]
    assert [r["tip"] for r in randuri] == ["cap", *["sesiune"] * 12, "verdict"]
    assert randuri[0]["amprenta"]["cursa"] is False
    assert randuri[-1]["replici"] == 48 and randuri[-1]["nume_trimise"] == 0
    for caz in randuri[1:-1]:
        for r in caz["replici"]:
            assert not any(isinstance(x, str) for x in r.values())
    md = j.with_suffix(".md").read_text(encoding="utf-8")
    assert "| până la primele cuvinte |" in md and "fără drumul până la telefon" in md


def test_t7_pe_bune_fara_frana_sau_comitere_nu_porneste(tmp_path, capsys) -> None:
    j = tmp_path / "tt.jsonl"
    assert asyncio.run(_tt().main(["--pe-bune", "--jurnal", str(j)])) == 2
    mesaje = capsys.readouterr().err
    assert "--plafon-dolari e obligatoriu" in mesaje and "--comitere lipsește" in mesaje
    assert not j.exists()


def test_t8_acelasi_filtru_si_acelasi_flux_ca_aplicatia() -> None:
    from codrut.modules.practice.service import PracticeSessionService

    aplicatia = inspect.getsource(PracticeSessionService._actorul)
    banca = inspect.getsource(_tt().MasoaraFluxul)
    for bucata in ("BucatiSigure()", "filtru.adauga(delta)", ".generate_stream("):
        assert bucata in aplicatia and bucata in banca
