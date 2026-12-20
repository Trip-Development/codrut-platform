"""Banca rezervei Claude, pregătirea fazei 2 — plicul 305 (0 rețea, 0 bani, cheie FALSĂ).

Frâna numără corect la cursă (rezervarea maximului lui Google, decontată la rândul târziu),
maximul la cursă = maximul aplicației, simularea zilei aglomerate (275), poarta „cursa neprinsă”
(ieșirea 7), adaptorul Claude își închide clientul, timpii, semnătura, costul lui Claude.
"""

from __future__ import annotations

import asyncio
import dataclasses
import json
import re
from decimal import Decimal
from pathlib import Path

import httpx
import pytest

from codrut.contracts.generation import (
    GenerationError,
    GenerationMessage,
    GenerationProviderKey,
    GenerationPurpose,
    GenerationRequest,
    GenerationResult,
    TokenUsage,
)
from codrut.core.config import Settings
from codrut.modules.practice import cursa_motoare, motor_anthropic
from codrut.tools.banca import replica_zilei_banca as rz
from codrut.tools.banca import rulare_banca as rb

MODEL = "claude-haiku-5-5"
CHEIA_FALSA = "cheie-falsa-de-test-305"
PRAG = 0.01
BANCA = Path(rb.__file__).parent


def _setari(cheie=None, **extra) -> Settings:
    return Settings(
        _env_file=None,
        anthropic_model=MODEL,
        anthropic_api_key_path=str(cheie) if cheie else "/nu/exista/cheie",
        **extra,
    )


def _cheie(tmp_path) -> Path:
    f = tmp_path / "cheie"
    f.write_text(CHEIA_FALSA, encoding="utf-8")
    return f


def _cu_cursa(prag: float = PRAG) -> Settings:
    s = rb.setari_bancii(_setari(), cursa=True)
    return s.model_copy(
        update={"motor2_cursa_prag_actor_s": prag, "motor2_cursa_prag_profesor_s": prag}
    )


def _cerere() -> GenerationRequest:
    return GenerationRequest(
        messages=(GenerationMessage(role="user", text="x" * 3000),),
        system_instruction="y" * 9000,
        purpose=GenerationPurpose.evaluator,
        max_output_tokens=1024,
        temperature=0.2,
        thinking_budget=512,
    )


class _Motor:
    def __init__(self, secunde: float, cost: str, furnizor, eroare: Exception | None = None):
        self.secunde = secunde
        self.cost = Decimal(cost)
        self.furnizor = furnizor
        self.eroare = eroare
        self.apeluri = 0

    async def generate(self, cerere: GenerationRequest) -> GenerationResult:
        self.apeluri += 1
        await asyncio.sleep(self.secunde)
        if self.eroare is not None:
            raise self.eroare
        return GenerationResult(
            text="Bun.",
            usage=TokenUsage(),
            provider=self.furnizor,
            model="m",
            region="test",
            finish_reason="STOP",
            estimated_usd=self.cost,
        )


def _google(secunde=0.15, cost="0.003", eroare=None) -> _Motor:
    return _Motor(secunde, cost, GenerationProviderKey.vertex, eroare)


def _claude(cost="0.004") -> _Motor:
    return _Motor(0.0, cost, GenerationProviderKey.anthropic)


# ---------------------------------------------------------------- t1


@pytest.mark.parametrize("google_cade", [False, True])
def test_1_decontarea_pe_cursa_adevarata(google_cade: bool) -> None:
    s = _cu_cursa()
    eroare = GenerationError("x", code="vertex_network_error") if google_cade else None
    cursa = cursa_motoare.CursaMotoare(_google(eroare=eroare), _claude(), s)
    cerere = _cerere()
    rezervare = cursa._maxim_google(cerere)

    async def ruleaza():
        with rb.prinde_cursa():
            contor = rb.Contor(cursa, s)
            await contor.generate(cerere)
            assert contor.cost == Decimal("0.004")
            assert contor.rezervari == [rezervare]
            assert contor.cheltuit == Decimal("0.004") + rezervare
            assert contor.pasi[0]["cost_rezervat_usd"] == float(rezervare)
            await cursa_motoare.asteapta_in_fundal()
            await asyncio.sleep(0)
            return contor

    contor = asyncio.run(ruleaza())
    assert contor.rezervari == [] and contor.decontate == 1
    if google_cade:
        assert contor.extra == rezervare
        assert contor.cheltuit == Decimal("0.004") + rezervare
    else:
        assert contor.cheltuit == contor.cost == Decimal("0.007")


# ---------------------------------------------------------------- t2


def test_2_maximul_la_cursa_e_al_aplicatiei() -> None:
    s = rb.setari_bancii(_setari(), cursa=True)
    _caz, cerere = next(rz._cererile(s, rz.citeste_cazurile_rz(), rz.citeste_situatiile()))
    unealta = rz.cost_maxim_cerere(rb.setari_bancii(_setari()), cerere)
    aplicatia = cursa_motoare.CursaMotoare(object(), object(), s)._maxim_google(cerere)
    claude = motor_anthropic.cost_maxim_anthropic(cerere, s)
    assert rz.cost_maxim_cerere(s, cerere) - claude == max(unealta, aplicatia)
    assert rb.cost_maxim_motor(s, cerere, unealta) - claude == max(unealta, aplicatia)
    assert aplicatia > unealta  # pe octeți, aplicația socotește mai mult decât unealta


# ---------------------------------------------------------------- t3


def test_3_replica_zilei_cheltuit_cuprinde_rezervarile() -> None:
    s = _cu_cursa()
    cazuri = [c for c in rz.citeste_cazurile_rz() if c["fel"] == "buna"][:3]
    google = _google(secunde=0.3)
    cursa = cursa_motoare.CursaMotoare(google, _claude(), s)
    randuri: list[dict] = []
    verdict = asyncio.run(
        rz.ruleaza(
            cursa,
            s,
            randuri.append,
            cazuri=cazuri,
            plafon_dolari=None,
            plafon_apeluri=110,
            amprenta_rularii={},
        )
    )
    sesiuni = [r for r in randuri if r["tip"] == "sesiune"]
    assert sesiuni[0]["cheltuit_inainte_usd"] == 0.0
    rez0 = sesiuni[0]["pasi"][-1]["cost_rezervat_usd"]
    assert sesiuni[1]["cheltuit_inainte_usd"] == pytest.approx(0.004 + rez0)
    cur = verdict["cursa"]
    assert cur["rezervari_deschise_la_final"] == {"numar": 0, "suma": 0.0}
    assert cur["decontate"] == 3 and cur["tarzii_fara_rezervare"] == 0
    assert verdict["cost_usd"] == pytest.approx(3 * (0.004 + 0.003))
    assert verdict["cheltuit_usd"] == pytest.approx(verdict["cost_usd"])


# ---------------------------------------------------------------- t4


def test_4_ziua_275_frana_se_poarta_cum_spune_simularea() -> None:
    from codrut.tools.banca import simulare_frana as sf

    zi = sf.citeste_zilele()["275"]
    scara = 0.003

    async def ruleaza():
        nou = await sf.o_zi(zi, 4.0, scara)
        vechi = await sf.o_zi(zi, 4.0, scara, decontare=False)
        p_min = Decimal(str(nou["p_min"]))
        maxim = Decimal(str(nou["maxim_pe_apel"]))
        sus = await sf.o_zi(zi, 4.0, scara, plafon=p_min + maxim)
        jos = await sf.o_zi(zi, 4.0, scara, plafon=p_min - maxim)
        return nou, vechi, sus, jos

    nou, vechi, sus, jos = asyncio.run(ruleaza())
    assert nou["apeluri"] == 96 and not nou["oprit_de_plafon"]
    assert nou["p_min"] <= vechi["p_min"]
    assert sus["apeluri"] == 96 and sus["oprit_de_plafon"] is False
    assert jos["oprit_de_plafon"] is True and jos["apeluri"] < 96


# ---------------------------------------------------------------- t5


class _FaraCursa:
    """Răspunde fără să scrie `model_cursa` (unealta nu vede cursa), cu o regiune adevărată:
    la furnizorul fals (`region = fals`) poarta nu se aplică — el nu trece prin cursă."""

    def __init__(self, intern) -> None:
        self._intern = intern
        self.apeluri = 0

    async def generate(self, cerere):
        self.apeluri += 1
        rez = await self._intern.generate(cerere)
        return dataclasses.replace(rez, region="europe-west1")


@pytest.mark.parametrize("unealta", [rb, rz])
def test_5_poarta_cursei_neprinse_iese_7_dupa_un_apel(unealta, tmp_path, monkeypatch) -> None:
    s = _setari(_cheie(tmp_path), generation_provider="vertex")
    monkeypatch.setattr(unealta, "get_settings", lambda: s)
    construit: list[_FaraCursa] = []

    def construieste(setari, client=None):
        intern = rb.FurnizorFals("bun") if unealta is rb else rz.FurnizorFalsZilei("bun")
        construit.append(_FaraCursa(intern))
        return construit[-1]

    async def numele():
        return []

    class _Client:
        def __init__(self, *a, **k) -> None:
            pass

        async def aclose(self) -> None:
            return None

    monkeypatch.setattr(unealta, "build_generation_provider", construieste)
    monkeypatch.setattr(unealta, "_numele_conturilor_de_proba", numele)
    monkeypatch.setattr(httpx, "AsyncClient", _Client)
    j = tmp_path / "p" / "r.jsonl"
    argv = [
        "--pe-bune",
        "--cursa",
        "--comitere",
        "abc1234",
        "--model-evaluator",
        s.vertex_evaluator_model,
        "--jurnal",
        str(j),
    ]
    argv += ["--doar-actor"] if unealta is rb else ["--plafon-dolari", "5.00"]
    assert asyncio.run(unealta.main(argv)) == 7
    assert construit[-1].apeluri == 1
    verdict = json.loads(j.read_text(encoding="utf-8").splitlines()[-1])
    assert verdict["oprit_cursa_neprinsa"] is True and verdict["iesire"] == 7


# ---------------------------------------------------------------- t6


def test_6_formatul_adevarat_al_jurnalului() -> None:
    s = _cu_cursa()
    cursa = cursa_motoare.CursaMotoare(_google(), _claude(), s)

    async def ruleaza():
        with rb.prinde_cursa() as prins:
            contor = rb.Contor(cursa, s)
            await contor.generate(_cerere())
            await cursa_motoare.asteapta_in_fundal()
            await asyncio.sleep(0)
        return prins, contor

    prins, contor = asyncio.run(ruleaza())
    assert len(prins.curse) == 1 and set(prins.curse[0]) == set(rb._CHEI_CURSA)
    c = prins.curse[0]
    assert (c["castigator"], c["rezerva"], c["cost_celalalt_fel"]) == (
        "anthropic",
        "pornita",
        "maxim",
    )
    assert contor.pasi[0]["cursa"] == c
    assert contor.pasi[0]["cost_rezervat_usd"] == float(Decimal(c["cost_celalalt"]))
    assert len(prins.tarzii) == 1 and set(prins.tarzii[0]) == set(rb._CHEI_TARZIU)
    assert prins.tarzii[0]["rezultat"] == "ok"


# ---------------------------------------------------------------- t7


@pytest.mark.parametrize("cade", [False, True])
def test_7_adaptorul_isi_inchide_clientul(cade: bool, tmp_path, monkeypatch) -> None:
    clienti: list[httpx.AsyncClient] = []
    adevarat = httpx.AsyncClient

    def raspunde(_req: httpx.Request) -> httpx.Response:
        if cade:
            raise httpx.ConnectError("fără rețea")
        return httpx.Response(
            200,
            json={
                "content": [{"type": "text", "text": "Bună"}],
                "stop_reason": "end_turn",
                "usage": {"input_tokens": 1, "output_tokens": 1},
            },
        )

    def fabrica(*_a, **_k) -> httpx.AsyncClient:
        clienti.append(adevarat(transport=httpx.MockTransport(raspunde)))
        return clienti[-1]

    s = Settings(
        _env_file=None, anthropic_model=MODEL, anthropic_api_key_path=str(_cheie(tmp_path))
    )
    monkeypatch.setattr(httpx, "AsyncClient", fabrica)
    motor = motor_anthropic.construieste(s, None, None)
    cerere = GenerationRequest(messages=(GenerationMessage(role="user", text="Salut"),))
    if cade:
        with pytest.raises(GenerationError):
            asyncio.run(motor.generate(cerere))
    else:
        asyncio.run(motor.generate(cerere))
    assert len(clienti) == 1 and clienti[0].is_closed


# ---------------------------------------------------------------- t8


def test_8_timpii_fara_randurile_tarzii_cazute() -> None:
    curse = [{"t_principal": 2.0, "castigator": "vertex"}]
    tarzii = [
        {"secunde": 9.5, "rezultat": "ok", "cost": "0.0007"},
        {"secunde": 12.0, "rezultat": "vertex_network_error", "cost": "-"},
        {"secunde": 3.0, "rezultat": "anulat", "cost": "-"},
    ]
    rez = rb.rezumat_cursa(curse, tarzii, True)
    assert rez["t_principal_toate"] == [2.0, 9.5]
    assert rez["t_principal_cazute"] == [[12.0, "vertex_network_error"], [3.0, "anulat"]]


# ---------------------------------------------------------------- t9


def test_9_semnatura_cu_semn_la_final() -> None:
    for text, n in (
        ("Bună ziua.\n— Cody", 1),
        ("Bun.\n— Cody.", 1),
        ("Bun.\n— Cody!", 1),
        ("Bun.\n— Cody…  ", 1),
        ("Cody, ai dreptate.", 0),
    ):
        assert rb.semnatura_cody([text])["numar"] == n, text


# ---------------------------------------------------------------- t10


def test_10_costul_lui_claude_pe_drumul_lui() -> None:
    s = rb.setari_bancii(_setari(), motor="anthropic")
    cerere = _cerere()
    pret = motor_anthropic.cost_maxim_anthropic(cerere, s)

    class _Claude:
        async def generate(self, _cerere):
            return GenerationResult(
                text="Bun.",
                usage=TokenUsage(prompt_tokens=10_000, output_tokens=500),
                provider=GenerationProviderKey.anthropic,
                model=MODEL,
                region="global",
                finish_reason="STOP",
                estimated_usd=pret,
            )

    contor = rb.Contor(_Claude(), s)
    asyncio.run(contor.generate(cerere))
    asyncio.run(contor.generate(cerere))
    assert contor.cost == 2 * pret


# ---------------------------------------------------------------- t11


def test_11_paza_0_dolari_si_numai_cifre() -> None:
    sursa = (BANCA / "simulare_frana.py").read_text(encoding="utf-8")
    for interzis in ("build_generation_provider", "httpx", "construieste(", "pe_bune"):
        assert interzis not in sursa, interzis
    date = json.loads((BANCA / "zile" / "zile-268-275.json").read_text(encoding="utf-8"))
    chei = {"id", "apeluri", "durata_s", "cost_usd", "eroare", "reluat"}
    for zi in ("268", "275"):
        randuri = date["zile"][zi]
        assert len(randuri) == 99 and sum(r["apeluri"] for r in randuri) == 96
        for r in randuri:
            assert set(r) == chei
            assert re.fullmatch(r"banca:rz:[A-Za-z0-9:_-]+", r["id"])
            assert r["eroare"] == "" or re.fullmatch(r"[A-Za-z0-9_]{1,40}", r["eroare"])
            assert all(not isinstance(v, str) or len(v) <= 40 for v in r.values())
    for cale in (BANCA / "simulare_frana.py", BANCA / "zile" / "zile-268-275.json"):
        text = cale.read_text(encoding="utf-8")
        for interzis in (
            "replica_zilei_raspuns_in_fundal",
            "replica_zilei_enabled",
            "ESTI_AI_REPLICA_ZILEI",
            "cu_esti_ai_la_replica_zilei",
            "INCHEIERE_REPLICA_ZILEI",
            "cu_incheierea_replicii_zilei",
        ):
            assert interzis not in text, (cale.name, interzis)
