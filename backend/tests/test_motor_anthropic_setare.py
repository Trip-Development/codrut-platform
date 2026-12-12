"""Claude direct de la Anthropic: setarea și pornirea — plicul 276-A (§3, setarea 1–4, CI-276A-3).

Modelul fără valoare implicită și cheia într-un fișier: fără ele motorul nu pornește, nici din
greșeală. Cheie FALSĂ în `tmp_path`; prețurile suprascrise sunt INVENTATE de test.
"""

from __future__ import annotations

from decimal import Decimal
from unittest.mock import MagicMock

import httpx
import pytest
from google.oauth2 import service_account

from codrut.contracts.generation import GenerationMessage, GenerationRequest
from codrut.core.config import Settings
from codrut.core.errors import DomainError
from codrut.modules.practice.generation_provider import (
    VertexGenerationProvider,
    build_generation_provider,
)

CHEIE_FALSA = "cheie-falsa-de-test-276"


@pytest.fixture(autouse=True)
def _starea_goala():
    try:
        from codrut.modules.practice import cursa_motoare, motoare
    except ImportError:
        yield
        return
    motoare.STAREA.goleste()
    cursa_motoare._OPRITA_SCRISA.clear()
    yield
    motoare.STAREA.goleste()
    cursa_motoare._OPRITA_SCRISA.clear()


@pytest.fixture
def cheie_google_falsa(tmp_path, monkeypatch):
    """Ca la 234: fișierul Google există, dar se citește printr-un înlocuitor."""
    fisier = tmp_path / "cheie-google-falsa.json"
    fisier.write_text("{}", encoding="utf-8")

    def _din_fisier(cale, scopes=None):
        acreditari = MagicMock()
        acreditari.valid = True
        acreditari.token = "token-fals-276-setare"  # noqa: S105
        return acreditari

    monkeypatch.setattr(
        service_account.Credentials, "from_service_account_file", staticmethod(_din_fisier)
    )
    return str(fisier)


def cheie(tmp_path, continut: str = CHEIE_FALSA) -> str:
    fisier = tmp_path / "cheie-anthropic"
    fisier.write_text(continut, encoding="utf-8")
    return str(fisier)


def setari(tmp_path, **extra) -> Settings:
    valori = {"anthropic_model": "claude-haiku-5-5", "anthropic_api_key_path": cheie(tmp_path)}
    valori.update(extra)
    return Settings(**valori)


def neconfigurat(s: Settings) -> DomainError:
    from codrut.modules.practice import motor_anthropic

    with pytest.raises(DomainError) as prins:
        motor_anthropic.construieste(s)
    assert prins.value.code == "anthropic_neconfigurat"
    return prins.value


def test_1_implicit_nimic_nu_se_schimba(cheie_google_falsa) -> None:
    s = Settings()
    assert s.motor2_cursa_enabled is False
    assert s.anthropic_model == ""
    assert s.anthropic_inference_geo == "global"
    assert s.anthropic_effort_actor == "low"
    assert s.anthropic_effort_evaluator == "medium"
    assert s.motor2_cursa_prag_actor_s == 5.0
    assert s.motor2_cursa_prag_profesor_s == 8.0
    assert s.motor2_cursa_si_json is True
    assert s.motor2_cursa_scopuri == "actor,evaluator,summary,coach"
    assert s.generation_engines == "vertex"
    # Paza 233, neschimbată: cu setările implicite, exact obiectul de azi.
    p = build_generation_provider(
        Settings(generation_provider="vertex", vertex_credentials_path=cheie_google_falsa)
    )
    assert type(p) is VertexGenerationProvider


@pytest.mark.parametrize(
    ("extra", "bucata"),
    [
        ({"anthropic_model": ""}, "anthropic_model"),
        ({"anthropic_model": "claude-sonnet-5-5"}, "tabelul de prețuri"),
        ({"anthropic_prices": "nu e json"}, "anthropic_prices"),
        (
            {"anthropic_prices": '{"claude-haiku-5-5": {"pana_la_100k": ["1","1","1","1"]}}'},
            "anthropic_prices",
        ),
        (
            {
                "anthropic_prices": '{"claude-haiku-5-5": {"pana_la_100k": ["1","1","1"], '
                '"peste_100k": ["1","1","1","1"]}}'
            },
            "anthropic_prices",
        ),
        (
            {
                "anthropic_prices": '{"claude-haiku-5-5": {"pana_la_100k": ["1","1","1","-1"], '
                '"peste_100k": ["1","1","1","1"]}}'
            },
            "anthropic_prices",
        ),
        ({"anthropic_inference_geo": "eu"}, "geo"),
        ({"anthropic_effort_actor": "max"}, "efort"),
        ({"anthropic_effort_evaluator": "x"}, "efort"),
    ],
)
def test_2_setari_gresite_nu_pornesc(tmp_path, extra, bucata) -> None:
    e = neconfigurat(setari(tmp_path, **extra))
    assert bucata in e.message
    assert str(tmp_path) not in e.message
    assert CHEIE_FALSA not in e.message


@pytest.mark.parametrize("continut", [None, "", "   \n  "])
def test_2b_cheia_lipsa_sau_goala(tmp_path, continut) -> None:
    goala = tmp_path / "cheie-goala"
    if continut is not None:
        goala.write_text(continut, encoding="utf-8")
    cale = str(tmp_path / "nu-exista") if continut is None else str(goala)
    e = neconfigurat(setari(tmp_path, anthropic_api_key_path=cale))
    assert cale not in e.message
    assert "cheii" in e.message


async def test_3_preturile_suprascrise(tmp_path) -> None:
    from codrut.modules.practice import motor_anthropic

    preturi = (
        '{"claude-haiku-5-5": {"pana_la_100k": ["0.2","0.25","0.02","1.0"], '
        '"peste_100k": ["1","1.25","0.1","5"]}}'
    )
    corp = {
        "content": [{"type": "text", "text": "Bună"}],
        "stop_reason": "end_turn",
        "usage": {
            "input_tokens": 1000,
            "cache_creation_input_tokens": 40000,
            "cache_read_input_tokens": 0,
            "output_tokens": 80,
        },
    }
    transport = httpx.MockTransport(lambda _r: httpx.Response(200, json=corp))
    async with httpx.AsyncClient(transport=transport) as client:
        motor = motor_anthropic.construieste(
            setari(tmp_path, anthropic_prices=preturi), None, client
        )
        r = await motor.generate(
            GenerationRequest(messages=(GenerationMessage(role="user", text="x"),))
        )
    # 1000×0,2 + 40000×0,25 + 80×1,0 = 200 + 10000 + 80
    assert r.estimated_usd == Decimal("0.010280")


def test_4_lista_de_motoare(tmp_path, cheie_google_falsa) -> None:
    from codrut.modules.practice import motoare
    from codrut.modules.practice.motor_anthropic import AnthropicGenerationProvider

    def s(lista: str, **extra) -> Settings:
        return setari(
            tmp_path,
            generation_provider="vertex",
            vertex_credentials_path=cheie_google_falsa,
            generation_engines=lista,
            **extra,
        )

    p = build_generation_provider(s("anthropic"))
    assert type(p) is AnthropicGenerationProvider
    assert p.reincercari is True
    p = build_generation_provider(s("vertex,anthropic"))
    assert type(p) is motoare.ComutareMotoare
    assert [n for n, _ in p._motoare] == ["vertex", "anthropic"]
    assert [type(m) for _, m in p._motoare] == [
        VertexGenerationProvider,
        AnthropicGenerationProvider,
    ]
    p = build_generation_provider(s("anthropic,vertex"))
    assert [n for n, _ in p._motoare] == ["anthropic", "vertex"]
    with pytest.raises(DomainError) as prins:
        build_generation_provider(s("anthropic", anthropic_api_key_path=str(tmp_path / "nu")))
    assert prins.value.code == "anthropic_neconfigurat"
