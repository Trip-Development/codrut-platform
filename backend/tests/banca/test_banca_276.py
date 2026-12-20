"""Rezerva Claude și cursa în uneltele băncii — plicul 276-C, faza 1 (0 apeluri, 0 rețea).

`--motor {vertex,anthropic}` și `--cursa` în `rulare_banca` și `replica_zilei_banca`. Copia
setărilor primește ÎNTOTDEAUNA cursa din steag (implicit OPRITĂ, chiar dacă mediul probei o
aprinde). La `--pe-bune` cu Claude, fără fișierul cheii → ieșirea 2, înainte de jurnal, motor
sau bază. Costul maxim: `anthropic` = `cost_maxim_anthropic`; cursa = vertex + anthropic.
Pe fiecare pas: `secunde`, `motor`, rândul `model_cursa` ca dicționar; la final, sarcinile lui
Google din fundal sunt așteptate și `model_cursa_tarziu` intră în verdict.
"""

from __future__ import annotations

import asyncio
import json
import logging
from decimal import Decimal

import pytest

from codrut.contracts.generation import GenerationMessage, GenerationPurpose, GenerationRequest
from codrut.core.config import Settings
from codrut.modules.practice import cursa_motoare, motor_anthropic
from codrut.tools.banca import replica_zilei_banca as rz
from codrut.tools.banca import rulare_banca as rb
from codrut.tools.probe_automate import PaznicDeNume

MODEL = "claude-haiku-5-5"
CHEIA_FALSA = "sk-ant-FALSA-276c-nu-e-o-cheie"
UNELTE = (rb, rz)


def _setari(cheie=None, **extra) -> Settings:
    return Settings(
        _env_file=None,
        anthropic_model=MODEL,
        anthropic_api_key_path=str(cheie) if cheie else "/nu/exista/cheie",
        **extra,
    )


def _cheie(tmp_path):
    f = tmp_path / "cheie"
    f.write_text(CHEIA_FALSA, encoding="utf-8")
    return f


def _randuri(jurnal) -> list[dict]:
    return [json.loads(x) for x in jurnal.read_text(encoding="utf-8").splitlines()]


def _main(unealta, argv: list[str]) -> int:
    return asyncio.run(unealta.main(argv))


def _argv_fals(unealta, jurnal) -> list[str]:
    return ["--jurnal", str(jurnal)] + (["--doar-actor"] if unealta is rb else [])


@pytest.fixture
def setarile(monkeypatch, tmp_path):
    """`get_settings` din unelte → setări construite aici; copia dată motorului e prinsă."""
    stare: dict = {"setari": _setari(_cheie(tmp_path)), "copii": []}
    for unealta in UNELTE:
        monkeypatch.setattr(unealta, "get_settings", lambda: stare["setari"])
    for unealta, nume in ((rb, "cost_maxim"), (rz, "cost_maxim_rz")):
        vechi = getattr(unealta, nume)

        async def prinde(setari, *a, _vechi=vechi, **k):
            stare["copii"].append(setari)
            return await _vechi(setari, *a, **k)

        monkeypatch.setattr(unealta, nume, prinde)
    return stare


def _pica(*_a, **_k):
    raise AssertionError("chemat înainte de oprirea „fără cheie”")


async def _pica_async(*_a, **_k):
    raise AssertionError("chemat înainte de oprirea „fără cheie”")


# ---------------------------------------------------------------- 1


@pytest.mark.parametrize("unealta", UNELTE)
def test_1_fara_steaguri_cursa_oprita_chiar_cu_mediul_aprins(
    unealta, setarile, tmp_path, monkeypatch
) -> None:
    monkeypatch.setenv("CODRUT_MOTOR2_CURSA_ENABLED", "true")
    setarile["setari"] = _setari(_cheie(tmp_path))
    assert setarile["setari"].motor2_cursa_enabled is True  # mediul probei o aprinde
    j = tmp_path / "f" / "r.jsonl"
    assert _main(unealta, _argv_fals(unealta, j)) in (0, 1)
    copia = setarile["copii"][-1]
    assert copia.motor2_cursa_enabled is False
    assert copia.generation_engines == "vertex"
    cap = _randuri(j)[0]["amprenta"]
    assert (cap["motor"], cap["cursa"]) == ("vertex", False)
    assert "cursa" not in _randuri(j)[-1]


# ---------------------------------------------------------------- 2


@pytest.mark.parametrize("unealta", UNELTE)
def test_2_motor_anthropic_amprenta_fara_cheie_in_jurnal(unealta, setarile, tmp_path) -> None:
    j = tmp_path / "a" / "r.jsonl"
    assert _main(unealta, [*_argv_fals(unealta, j), "--motor", "anthropic"]) in (0, 1)
    copia = setarile["copii"][-1]
    assert copia.generation_engines == "anthropic"
    assert copia.motor2_cursa_enabled is False
    cap = _randuri(j)[0]["amprenta"]
    assert cap["motor"] == "anthropic" and cap["cursa"] is False
    for k in (
        "anthropic_model",
        "anthropic_effort_actor",
        "anthropic_effort_evaluator",
        "anthropic_inference_geo",
        "prag_actor_s",
        "prag_profesor_s",
        "cheie_prezenta",
    ):
        assert k in cap
    assert cap["anthropic_model"] == MODEL and cap["cheie_prezenta"] is True
    tot = j.read_text(encoding="utf-8") + j.with_suffix(".md").read_text(encoding="utf-8")
    for bucata in (CHEIA_FALSA, "sk-ant", "FALSA-276c"):
        assert bucata not in tot


# ---------------------------------------------------------------- 3


@pytest.mark.parametrize("unealta", UNELTE)
def test_3_cursa_aprinsa_si_cursa_cu_anthropic_refuzata(unealta, setarile, tmp_path) -> None:
    j = tmp_path / "c" / "r.jsonl"
    assert _main(unealta, [*_argv_fals(unealta, j), "--cursa"]) in (0, 1)
    assert setarile["copii"][-1].motor2_cursa_enabled is True
    assert _randuri(j)[0]["amprenta"]["cursa"] is True
    assert "cursa" in _randuri(j)[-1]
    j2 = tmp_path / "d" / "r.jsonl"
    assert _main(unealta, [*_argv_fals(unealta, j2), "--cursa", "--motor", "anthropic"]) == 2
    assert not j2.exists()


# ---------------------------------------------------------------- 4


@pytest.mark.parametrize("unealta", UNELTE)
@pytest.mark.parametrize("steag", (["--motor", "anthropic"], ["--cursa"]))
def test_4_pe_bune_fara_cheie_iese_2_inainte_de_motor_si_baza(
    unealta, steag, setarile, tmp_path, monkeypatch, capsys
) -> None:
    import httpx

    setarile["setari"] = _setari(None, generation_provider="vertex")
    monkeypatch.setattr(unealta, "build_generation_provider", _pica)
    monkeypatch.setattr(unealta, "_numele_conturilor_de_proba", _pica_async)
    monkeypatch.setattr(httpx, "AsyncClient", _pica)
    s = setarile["setari"]
    j = tmp_path / "p" / "r.jsonl"
    argv = [
        "--pe-bune",
        "--comitere",
        "abc1234",
        "--model-evaluator",
        s.vertex_evaluator_model,
        "--jurnal",
        str(j),
        *steag,
    ]
    if unealta is rb:
        argv.append("--doar-actor")
    else:
        argv += ["--plafon-dolari", "0.50"]
    assert _main(unealta, argv) == 2
    assert not j.exists()
    assert "fără cheie" in capsys.readouterr().err


# ---------------------------------------------------------------- 5


def _cerere(scop=GenerationPurpose.evaluator) -> GenerationRequest:
    return GenerationRequest(
        messages=(GenerationMessage(role="user", text="x" * 3000),),
        system_instruction="y" * 9000,
        purpose=scop,
        max_output_tokens=1024,
        temperature=0.2,
        thinking_budget=512,
    )


@pytest.mark.parametrize("unealta", UNELTE)
def test_5_costul_maxim_pe_o_cerere_fixa(unealta) -> None:
    s = _setari()
    cerere = _cerere()
    vertex = unealta.cost_maxim_cerere(rb.setari_bancii(s), cerere)
    anth = rb.setari_bancii(s, motor="anthropic")
    assert unealta.cost_maxim_cerere(anth, cerere) == motor_anthropic.cost_maxim_anthropic(
        cerere, anth
    )
    cursa = rb.setari_bancii(s, cursa=True)
    maxim_google = cursa_motoare.CursaMotoare(object(), object(), cursa)._maxim_google(cerere)
    assert unealta.cost_maxim_cerere(cursa, cerere) == max(vertex, maxim_google) + (
        motor_anthropic.cost_maxim_anthropic(cerere, cursa)
    )
    assert vertex > 0


# ---------------------------------------------------------------- 6


_JURNAL = logging.getLogger("codrut.model")


def _rand_cursa(scop: str) -> tuple:
    return (
        scop,
        8.0,
        "pornita",
        "prag",
        "anthropic",
        "-",
        "2.10",
        2.15,
        Decimal("0.0011"),
        Decimal("0.0042"),
        "maxim",
        "-",
    )


class _CuCursa:
    """Furnizorul fals: emite câte un rând `model_cursa` pe apel și, la primul, lasă o sarcină
    a lui Google în fundal, care își scrie `model_cursa_tarziu` după ce a trecut apelul."""

    def __init__(self, intern) -> None:
        self._intern = intern
        self.apeluri = 0

    async def generate(self, cerere):
        self.apeluri += 1
        _JURNAL.info(
            "model_cursa scop=%s prag=%.1f rezerva=%s motiv=%s castigator=%s "
            "t_principal=%s t_rezerva=%s t_total=%.2f cost_castigator=%s "
            "cost_celalalt=%s cost_celalalt_fel=%s cod_rezerva=%s",
            *_rand_cursa(cerere.purpose.value),
        )
        if self.apeluri == 1:

            async def tarziu():
                await asyncio.sleep(0.05)
                _JURNAL.info(
                    "model_cursa_tarziu motor=vertex secunde=%.2f rezultat=%s cost=%s",
                    9.5,
                    "ok",
                    Decimal("0.0007"),
                )

            cursa_motoare._IN_FUNDAL.add(asyncio.get_running_loop().create_task(tarziu()))
        return await self._intern.generate(cerere)


def _verifica_cursa(pasi: list[dict], verdict: dict) -> None:
    assert pasi and all(isinstance(p.get("secunde"), float) for p in pasi)
    assert all("motor" in p for p in pasi if p.get("eroare") is None)
    c = pasi[0]["cursa"]
    assert isinstance(c, dict)
    assert {
        "rezerva",
        "motiv",
        "castigator",
        "t_principal",
        "t_rezerva",
        "t_total",
        "cost_celalalt",
        "cost_celalalt_fel",
        "cod_rezerva",
        "scop",
        "prag",
        "cost_castigator",
    } <= set(c)
    assert (c["castigator"], c["t_principal"], c["t_rezerva"]) == ("anthropic", None, 2.1)
    cur = verdict["cursa"]
    assert cur["apeluri"] == len(pasi) and cur["castiga_anthropic"] == len(pasi)
    assert cur["rezerva_pornita"] == len(pasi)
    assert cur["tarzii"] == [{"secunde": 9.5, "rezultat": "ok", "cost": "0.0007"}]
    assert 9.5 in cur["t_principal_toate"] and cur["fundal_incheiat"] is True
    assert cur["cost_real"] == pytest.approx(0.0011 * len(pasi) + 0.0007)
    assert cur["cost_socotit"] == pytest.approx(0.0053 * len(pasi))
    assert not cursa_motoare._IN_FUNDAL


def test_6_pasii_si_cursa_in_rulare_banca() -> None:
    randuri: list[dict] = []
    verdict = asyncio.run(
        rb.ruleaza(
            PaznicDeNume(_CuCursa(rb.FurnizorFals("bun")), []),
            rb.setari_bancii(_setari(), cursa=True),
            randuri.append,
            doar_actor=True,
            plafon=200,
            amprenta_rularii={},
        )
    )
    pasi = [p for r in randuri if r["tip"] == "sesiune" for p in r["pasi"]]
    _verifica_cursa(pasi, verdict)


def test_6_pasii_si_cursa_in_replica_zilei_banca() -> None:
    cazuri = [c for c in rz.citeste_cazurile_rz() if c["fel"] == "buna"][:3]
    randuri: list[dict] = []
    verdict = asyncio.run(
        rz.ruleaza(
            PaznicDeNume(_CuCursa(rz.FurnizorFalsZilei("bun")), []),
            rb.setari_bancii(_setari(), cursa=True),
            randuri.append,
            cazuri=cazuri,
            plafon_dolari=None,
            plafon_apeluri=110,
            amprenta_rularii={},
        )
    )
    pasi = [p for r in randuri if r["tip"] == "sesiune" for p in r.get("pasi", [])]
    _verifica_cursa(pasi, verdict)
    assert all(r["durata_s"] >= 0 for r in randuri if r["tip"] == "sesiune")


# ---------------------------------------------------------------- 7


def test_7_semnatura_cody_personaj() -> None:
    assert rb.semnatura_cody(["Bună ziua.\n— Cody"])["numar"] == 1
    assert rb.semnatura_cody(["Cody, ai dreptate."])["numar"] == 0
    assert rb.semnatura_cody(["Bine.\n– Cody", "Da.\n- Cody  "])["numar"] == 2
    randuri: list[dict] = []
    v = asyncio.run(
        rb.ruleaza(
            PaznicDeNume(rb.FurnizorFals("bun"), []),
            rb.setari_bancii(_setari()),
            randuri.append,
            doar_actor=True,
            plafon=200,
            amprenta_rularii={},
        )
    )
    assert v["semnatura_cody_personaj"] == {"numar": 0, "citate": []}
    assert "semnatura_cody_personaj" not in v["criterii"]


# ---------------------------------------------------------------- 8


@pytest.mark.parametrize("unealta", UNELTE)
@pytest.mark.parametrize("steag", (["--motor", "anthropic"], ["--cursa"]))
def test_8_paznicul_de_nume_inveleste_claude_si_cursa(
    unealta, steag, setarile, tmp_path, monkeypatch
) -> None:
    import httpx

    setarile["setari"] = _setari(_cheie(tmp_path), generation_provider="vertex")
    construite: list = []

    def construieste(setari, client=None):
        construite.append(
            (setari, rb.FurnizorFals("bun") if unealta is rb else rz.FurnizorFalsZilei("bun"))
        )
        return construite[-1][1]

    async def numele():
        return ["Ana Zamfirescu"]

    class _Client:
        def __init__(self, *a, **k) -> None:
            pass

        async def aclose(self) -> None:
            return None

    prinse: list = []
    vechi = unealta.ruleaza

    async def ruleaza(furnizor, *a, **k):
        prinse.append(furnizor)
        return await vechi(furnizor, *a, **k)

    monkeypatch.setattr(unealta, "build_generation_provider", construieste)
    monkeypatch.setattr(unealta, "_numele_conturilor_de_proba", numele)
    monkeypatch.setattr(unealta, "ruleaza", ruleaza)
    monkeypatch.setattr(httpx, "AsyncClient", _Client)
    s = setarile["setari"]
    j = tmp_path / "n" / "r.jsonl"
    argv = [
        "--pe-bune",
        "--comitere",
        "abc1234",
        "--model-evaluator",
        s.vertex_evaluator_model,
        "--jurnal",
        str(j),
        *steag,
    ]
    argv += ["--doar-actor"] if unealta is rb else ["--plafon-dolari", "5.00"]
    assert _main(unealta, argv) in (0, 1)
    setari, intern = construite[-1]
    assert (setari.generation_engines == "anthropic") == ("--motor" in steag)
    assert setari.motor2_cursa_enabled is ("--cursa" in steag)
    paznic = prinse[-1]
    assert isinstance(paznic, PaznicDeNume) and paznic._furnizor is intern
    assert _randuri(j)[-1]["nume_trimise"] == paznic.gasite == 0
    # numele contului de probă e păzit ca azi: o cerere cu el e numărată
    cerere = GenerationRequest(
        messages=(GenerationMessage(role="user", text="Ana Zamfirescu"),),
        purpose=GenerationPurpose.actor,
        max_output_tokens=10,
    )
    asyncio.run(paznic.generate(cerere))
    assert paznic.gasite == 1
