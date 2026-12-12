"""Claude direct de la Anthropic: erorile, reîncercările, comutarea — plicul 276-A (§3, erorile
1–8, cu CI-276A-11).

Zero rețea (`httpx.MockTransport`), cheie FALSĂ în `tmp_path`, `asyncio.sleep` înlocuit.
"""

from __future__ import annotations

import logging

import httpx
import pytest

from codrut.contracts.generation import (
    GenerationError,
    GenerationMessage,
    GenerationRequest,
)
from codrut.core.config import Settings

CHEIE_FALSA = "cheie-falsa-de-test-276"
BUN = {
    "content": [{"type": "text", "text": "Bună"}],
    "stop_reason": "end_turn",
    "usage": {"input_tokens": 1, "output_tokens": 1},
}


@pytest.fixture(autouse=True)
def _starea_goala():
    try:
        from codrut.modules.practice import motoare
    except ImportError:
        yield
        return
    motoare.STAREA.goleste()
    yield
    motoare.STAREA.goleste()


@pytest.fixture
def pauze(monkeypatch):
    dormit: list[float] = []

    async def _doarme(secunde: float) -> None:
        dormit.append(secunde)

    try:
        from codrut.modules.practice import motor_anthropic
    except ImportError:
        return dormit
    monkeypatch.setattr(motor_anthropic.asyncio, "sleep", _doarme)
    return dormit


def setari(tmp_path) -> Settings:
    fisier = tmp_path / "cheie-anthropic"
    fisier.write_text(CHEIE_FALSA, encoding="utf-8")
    return Settings(anthropic_model="claude-haiku-5-5", anthropic_api_key_path=str(fisier))


def cerere() -> GenerationRequest:
    return GenerationRequest(messages=(GenerationMessage(role="user", text="Salut"),))


async def ruleaza(tmp_path, raspunsuri, *, reincercari: bool = True):
    """`raspunsuri`: listă de httpx.Response sau excepții, în ordine. Întoarce (rezultat|exc, n)."""
    from codrut.modules.practice import motor_anthropic

    cereri: list[httpx.Request] = []

    def raspunde(req: httpx.Request) -> httpx.Response:
        cereri.append(req)
        r = raspunsuri[min(len(cereri), len(raspunsuri)) - 1]
        if isinstance(r, Exception):
            raise r
        return r

    async with httpx.AsyncClient(transport=httpx.MockTransport(raspunde)) as client:
        motor = motor_anthropic.construieste(
            setari(tmp_path), None, client, reincercari=reincercari
        )
        try:
            return await motor.generate(cerere()), len(cereri)
        except GenerationError as exc:
            return exc, len(cereri)


async def test_1_reincercari_apoi_reusita(tmp_path, pauze) -> None:
    r, n = await ruleaza(
        tmp_path, [httpx.Response(429), httpx.Response(529), httpx.Response(200, json=BUN)]
    )
    assert r.text == "Bună"
    assert n == 3
    assert pauze == [2.0, 5.0]


@pytest.mark.parametrize("cod", [429, 503, 529])
async def test_1b_de_trei_ori_ocupat(tmp_path, pauze, cod) -> None:
    e, n = await ruleaza(tmp_path, [httpx.Response(cod)])
    assert isinstance(e, GenerationError)
    assert e.code == "vertex_rate_limited"
    assert e.http_status == cod
    assert n == 3


async def test_2_fara_reincercari_in_cursa(tmp_path, pauze) -> None:
    e, n = await ruleaza(
        tmp_path, [httpx.Response(429), httpx.Response(200, json=BUN)], reincercari=False
    )
    assert isinstance(e, GenerationError)
    assert e.code == "vertex_rate_limited"
    assert n == 1
    assert pauze == []


@pytest.mark.parametrize("cod", [400, 401, 403, 500])
async def test_3_erori_http_o_singura_cerere(tmp_path, pauze, cod) -> None:
    e, n = await ruleaza(tmp_path, [httpx.Response(cod)])
    assert isinstance(e, GenerationError)
    assert e.code == "vertex_http_error"
    assert e.http_status == cod
    assert n == 1


@pytest.mark.parametrize("exc", [httpx.ConnectError("x"), httpx.ReadTimeout("x")])
async def test_4_retea(tmp_path, pauze, exc) -> None:
    e, _ = await ruleaza(tmp_path, [exc])
    assert isinstance(e, GenerationError)
    assert e.code == "vertex_network_error"


async def test_5_corpul_erorii_nu_scapa(tmp_path, pauze, caplog) -> None:
    caplog.set_level(logging.DEBUG)
    corp = {
        "type": "error",
        "error": {"type": "overloaded_error", "message": "TEXT-DIN-CORP-SECRET-276"},
    }
    e, _ = await ruleaza(tmp_path, [httpx.Response(529, json=corp)])
    assert "TEXT-DIN-CORP-SECRET-276" not in str(e)
    assert "TEXT-DIN-CORP-SECRET-276" not in caplog.text
    assert "tip=overloaded_error" in caplog.text


async def test_6_limita_de_cheltuieli_numai_indiciu(tmp_path, pauze, caplog) -> None:
    caplog.set_level(logging.DEBUG)
    corp = {
        "type": "error",
        "error": {
            "type": "invalid_request_error",
            "message": "You have reached your specified API usage limits. SECRET-MESAJ-276",
        },
    }
    e, n = await ruleaza(tmp_path, [httpx.Response(400, json=corp)])
    assert isinstance(e, GenerationError)
    assert (e.code, e.http_status, n) == ("vertex_http_error", 400, 1)
    assert "limita_cheltuieli=da" in caplog.text
    assert "SECRET-MESAJ-276" not in caplog.text


async def test_6b_429_limita_impusa_nu_se_reincearca(tmp_path, pauze, caplog) -> None:
    caplog.set_level(logging.DEBUG)
    corp = {
        "type": "error",
        "error": {
            "type": "rate_limit_error",
            "message": "x",
            "details": {"error_code": "enforced_spend_limit_reached"},
        },
    }
    e, n = await ruleaza(tmp_path, [httpx.Response(429, json=corp)])
    assert isinstance(e, GenerationError)
    assert e.code == "vertex_rate_limited"
    assert n == 1
    assert pauze == []
    assert "cod_anthropic=enforced_spend_limit_reached" in caplog.text


async def test_6c_x_should_retry_false(tmp_path, pauze) -> None:
    e, n = await ruleaza(tmp_path, [httpx.Response(529, headers={"x-should-retry": "false"})])
    assert isinstance(e, GenerationError)
    assert e.code == "vertex_rate_limited"
    assert n == 1


async def test_6d_codul_ciudat_nu_se_scrie(tmp_path, pauze, caplog) -> None:
    caplog.set_level(logging.DEBUG)
    corp = {
        "type": "error",
        "error": {"type": "Tip Ciudat!", "message": "x", "details": {"error_code": "COD; DROP"}},
    }
    await ruleaza(tmp_path, [httpx.Response(400, json=corp)])
    assert "Tip Ciudat" not in caplog.text
    assert "COD; DROP" not in caplog.text


@pytest.mark.parametrize(
    ("raspunsuri", "comuta"),
    [
        ([httpx.Response(429)], True),
        ([httpx.Response(503)], True),
        ([httpx.Response(529)], True),
        ([httpx.Response(500)], True),
        ([httpx.Response(599)], True),
        ([httpx.ConnectError("x")], True),
        ([httpx.Response(400)], False),
        ([httpx.Response(404)], False),
        ([httpx.Response(200, content=b"nu e json")], False),
        ([httpx.Response(200, json={**BUN, "stop_reason": "refusal"})], False),
        ([httpx.Response(200, json={**BUN, "stop_reason": "pause_turn"})], False),
    ],
)
async def test_7_clasificarea(tmp_path, pauze, raspunsuri, comuta) -> None:
    from codrut.modules.practice import motoare

    e, _ = await ruleaza(tmp_path, raspunsuri)
    assert isinstance(e, GenerationError)
    assert motoare.se_comuta(e) is comuta


async def test_8_fara_audio(tmp_path) -> None:
    from codrut.modules.practice import motor_anthropic

    cereri: list[httpx.Request] = []

    def raspunde(req: httpx.Request) -> httpx.Response:
        cereri.append(req)
        return httpx.Response(200, json=BUN)

    async with httpx.AsyncClient(transport=httpx.MockTransport(raspunde)) as client:
        motor = motor_anthropic.construieste(setari(tmp_path), None, client)
        assert motor.suporta_audio is False
        with pytest.raises(GenerationError) as prins:
            await motor.transcribe_audio(b"abc")
    assert prins.value.code == "transcription_unsupported"
    assert cereri == []


async def test_9_clientul_primit_nu_se_inchide(tmp_path) -> None:
    from codrut.modules.practice import motor_anthropic

    transport = httpx.MockTransport(lambda _r: httpx.Response(200, json=BUN))
    async with httpx.AsyncClient(transport=transport) as client:
        motor = motor_anthropic.construieste(setari(tmp_path), None, client)
        await motor.generate(cerere())
        assert not client.is_closed
        await motor.generate(cerere())
