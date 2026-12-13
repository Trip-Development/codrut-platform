"""Claude direct de la Anthropic: citirea răspunsului și costul — plicul 276-A (§3, răspunsul 1–6).

Zero rețea (`httpx.MockTransport`), cheie FALSĂ în `tmp_path`. Prețurile din tabel sunt cele
din sursa [AP] (6 dec 2026); suprascrierea din testul de setare e inventată.
"""

from __future__ import annotations

import logging
from decimal import Decimal

import httpx
import pytest

from codrut.contracts.generation import (
    GenerationError,
    GenerationMessage,
    GenerationRequest,
    TokenUsage,
)
from codrut.core.config import Settings

CHEIE_FALSA = "cheie-falsa-de-test-276"


def setari(tmp_path, **extra) -> Settings:
    fisier = tmp_path / "cheie-anthropic"
    fisier.write_text(CHEIE_FALSA, encoding="utf-8")
    valori = {"anthropic_model": "claude-haiku-5-5", "anthropic_api_key_path": str(fisier)}
    valori.update(extra)
    return Settings(**valori)


def cerere() -> GenerationRequest:
    return GenerationRequest(
        messages=(GenerationMessage(role="user", text="Salut"),), system_instruction="Ești Cody."
    )


def corp(usage: dict, **extra) -> dict:
    valori = {
        "content": [{"type": "text", "text": "Bună"}],
        "stop_reason": "end_turn",
        "usage": usage,
    }
    valori.update(extra)
    return valori


async def primeste(tmp_path, raspuns: httpx.Response, **extra):
    from codrut.modules.practice import motor_anthropic

    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _r: raspuns)) as client:
        motor = motor_anthropic.construieste(setari(tmp_path, **extra), None, client)
        return await motor.generate(cerere())


async def test_1_raspuns_intreg(tmp_path) -> None:
    from codrut.contracts.generation import GenerationProviderKey

    r = await primeste(
        tmp_path,
        httpx.Response(
            200,
            json={
                "content": [
                    {"type": "thinking", "thinking": "", "signature": "x"},
                    {"type": "text", "text": "Bună"},
                    {"type": "text", "text": " ziua"},
                ],
                "stop_reason": "end_turn",
                "usage": {
                    "input_tokens": 1000,
                    "cache_creation_input_tokens": 40000,
                    "cache_read_input_tokens": 0,
                    "output_tokens": 80,
                    "inference_geo": "global",
                },
            },
        ),
    )
    assert r.text == "Bună ziua"
    assert r.finish_reason == "STOP"
    assert r.usage == TokenUsage(
        prompt_tokens=41000, output_tokens=80, thought_tokens=0, cached_tokens=0
    )
    assert r.provider == GenerationProviderKey.anthropic
    assert r.model == "claude-haiku-5-5"
    assert r.region == "anthropic-global"
    assert r.estimated_usd == Decimal("0.005140")


async def test_2_din_cache(tmp_path) -> None:
    r = await primeste(
        tmp_path,
        httpx.Response(
            200,
            json=corp({"input_tokens": 200, "cache_read_input_tokens": 40000, "output_tokens": 80}),
        ),
    )
    assert r.usage.cached_tokens == 40000
    assert r.usage.prompt_tokens == 40200
    assert r.estimated_usd == Decimal("0.000460")


async def test_3_pragul_de_100k(tmp_path, caplog) -> None:
    caplog.set_level(logging.INFO)
    jos = await primeste(
        tmp_path,
        httpx.Response(
            200,
            json=corp(
                {"input_tokens": 1000, "cache_read_input_tokens": 99000, "output_tokens": 80}
            ),
        ),
    )
    assert jos.estimated_usd == Decimal("0.001130")  # 1000×0,10 + 99000×0,01 + 80×0,50
    assert "anthropic_peste_100k" not in caplog.text
    sus = await primeste(
        tmp_path,
        httpx.Response(
            200,
            json=corp(
                {"input_tokens": 1001, "cache_read_input_tokens": 99000, "output_tokens": 80}
            ),
        ),
    )
    # 1001×0,50 + 99000×0,05 + 80×2,50 = 500,5 + 4950 + 200
    assert sus.estimated_usd == Decimal("0.005651")
    assert "anthropic_peste_100k unitati=100001" in caplog.text


async def test_3b_scrierea_in_cache_peste_prag(tmp_path) -> None:
    r = await primeste(
        tmp_path,
        httpx.Response(
            200,
            json=corp(
                {"input_tokens": 1, "cache_creation_input_tokens": 100000, "output_tokens": 0}
            ),
        ),
    )
    assert r.estimated_usd == Decimal("0.062501")  # 1×0,50 + 100000×0,625


async def test_4a_setarea_us_costul_ori_1_1(tmp_path) -> None:
    r = await primeste(
        tmp_path,
        httpx.Response(
            200, json=corp({"input_tokens": 1000, "output_tokens": 80, "inference_geo": "us"})
        ),
        anthropic_inference_geo="us",
    )
    assert r.estimated_usd == Decimal("0.000154")  # (100 + 40) × 1,1
    assert r.region == "anthropic-us"


async def test_4b_setarea_global_raspunsul_us_fara_1_1(tmp_path) -> None:
    r = await primeste(
        tmp_path,
        httpx.Response(
            200, json=corp({"input_tokens": 1000, "output_tokens": 80, "inference_geo": "us"})
        ),
    )
    assert r.estimated_usd == Decimal("0.000140")
    assert r.region == "anthropic-us"


async def test_4c_geo_ciudat_in_raspuns_nu_intra_in_regiune(tmp_path) -> None:
    r = await primeste(
        tmp_path,
        httpx.Response(
            200, json=corp({"input_tokens": 1, "output_tokens": 1, "inference_geo": "US; rm -rf"})
        ),
    )
    assert r.region == "anthropic-global"


@pytest.mark.parametrize(
    ("oprire", "asteptat"),
    [
        ("end_turn", "STOP"),
        ("stop_sequence", "STOP"),
        ("max_tokens", "MAX_TOKENS"),
    ],
)
async def test_5_opririle_bune(tmp_path, oprire, asteptat) -> None:
    r = await primeste(tmp_path, httpx.Response(200, json=corp({}, stop_reason=oprire)))
    assert r.finish_reason == asteptat


async def test_5b_refuzul(tmp_path) -> None:
    with pytest.raises(GenerationError) as prins:
        await primeste(tmp_path, httpx.Response(200, json=corp({}, stop_reason="refusal")))
    assert prins.value.code == "anthropic_refuz"


@pytest.mark.parametrize(
    "oprire", ["tool_use", "pause_turn", "model_context_window_exceeded", None]
)
async def test_5c_opririle_necunoscute(tmp_path, oprire) -> None:
    date = corp({})
    if oprire is None:
        date.pop("stop_reason")
    else:
        date["stop_reason"] = oprire
    with pytest.raises(GenerationError) as prins:
        await primeste(tmp_path, httpx.Response(200, json=date))
    assert prins.value.code == "vertex_finish_reason_error"
    assert prins.value.message == f"Generation did not finish normally: {oprire or ''}"


async def test_6_continut_gol_si_stricat(tmp_path) -> None:
    r = await primeste(tmp_path, httpx.Response(200, json=corp({}, content=[])))
    assert r.text == ""
    fara = corp({})
    fara.pop("content")
    with pytest.raises(GenerationError) as prins:
        await primeste(tmp_path, httpx.Response(200, json=fara))
    assert prins.value.code == "vertex_no_candidates"
    with pytest.raises(GenerationError) as prins:
        await primeste(tmp_path, httpx.Response(200, json=corp({}, content="text")))
    assert prins.value.code == "vertex_no_candidates"
    with pytest.raises(GenerationError) as prins:
        await primeste(tmp_path, httpx.Response(200, content=b"nu e json"))
    assert prins.value.code == "vertex_invalid_json"
