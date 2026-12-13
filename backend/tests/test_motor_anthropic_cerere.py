"""Claude direct de la Anthropic: forma cererii — plicul 276-A (§3, cererea 1–7).

Zero rețea: numai `httpx.MockTransport`. Cheia e FALSĂ, scrisă în `tmp_path` (nu forma
`sk-ant-…`). Importurile din codul nou se fac în teste, ca roșul să fie din motivul potrivit.
"""

from __future__ import annotations

import json
import logging

import httpx
import pytest

from codrut.contracts.generation import (
    GenerationMessage,
    GenerationPurpose,
    GenerationRequest,
)
from codrut.core.config import Settings

CHEIE_FALSA = "cheie-falsa-de-test-276"
RASPUNS_BUN = {
    "content": [{"type": "text", "text": "Bună"}],
    "stop_reason": "end_turn",
    "usage": {"input_tokens": 10, "output_tokens": 5},
}
CHEI_ADMISE = {"model", "max_tokens", "messages", "thinking", "output_config", "inference_geo"}
CHEI_INTERZISE = {
    "temperature",
    "top_p",
    "top_k",
    "anthropic_version",
    "generationConfig",
    "contents",
    "response_format",
    "metadata",
    "stream",
    "tools",
}


@pytest.fixture(autouse=True)
def _starea_goala():
    try:
        from codrut.modules.practice import cursa_motoare, motoare
    except ImportError:
        yield
        return
    motoare.STAREA.goleste()
    cursa_motoare._OPRITA_SCRISA.clear()
    cursa_motoare._IN_FUNDAL.clear()
    yield
    motoare.STAREA.goleste()
    cursa_motoare._OPRITA_SCRISA.clear()


def setari(tmp_path, **extra) -> Settings:
    fisier = tmp_path / "cheie-anthropic"
    fisier.write_text(CHEIE_FALSA, encoding="utf-8")
    valori = {"anthropic_model": "claude-haiku-5-5", "anthropic_api_key_path": str(fisier)}
    valori.update(extra)
    return Settings(**valori)


def cerere(**extra) -> GenerationRequest:
    valori = {
        "messages": (GenerationMessage(role="user", text="Salut"),),
        "system_instruction": "Ești Cody.",
        "max_output_tokens": 321,
    }
    valori.update(extra)
    return GenerationRequest(**valori)


async def trimite(tmp_path, request: GenerationRequest, **extra):
    from codrut.modules.practice import motor_anthropic

    cereri: list[httpx.Request] = []

    def raspunde(req: httpx.Request) -> httpx.Response:
        cereri.append(req)
        return httpx.Response(200, json=RASPUNS_BUN)

    async with httpx.AsyncClient(transport=httpx.MockTransport(raspunde)) as client:
        motor = motor_anthropic.construieste(setari(tmp_path, **extra), None, client)
        rezultat = await motor.generate(request)
    assert len(cereri) == 1
    return cereri[0], rezultat, motor


async def test_1_adresa(tmp_path) -> None:
    req, _, _ = await trimite(tmp_path, cerere())
    assert req.method == "POST"
    assert str(req.url) == "https://api.anthropic.com/v1/messages"


async def test_2_antetele_si_cheia_nu_scapa(tmp_path, caplog) -> None:
    caplog.set_level(logging.DEBUG)
    req, _, motor = await trimite(tmp_path, cerere())
    assert req.headers["x-api-key"] == CHEIE_FALSA
    assert req.headers["anthropic-version"] == "2026-10-21"
    assert req.headers["content-type"] == "application/json"
    assert CHEIE_FALSA not in caplog.text
    assert CHEIE_FALSA not in repr(motor)


async def test_2b_cheia_nu_apare_in_exceptie(tmp_path, caplog) -> None:
    from codrut.contracts.generation import GenerationError
    from codrut.modules.practice import motor_anthropic

    caplog.set_level(logging.DEBUG)

    def raspunde(req: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"type": "error", "error": {"type": "x"}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(raspunde)) as client:
        motor = motor_anthropic.construieste(setari(tmp_path), None, client)
        with pytest.raises(GenerationError) as prins:
            await motor.generate(cerere())
    assert CHEIE_FALSA not in str(prins.value)
    # Ca la `_evaluatorul`: eroarea jurnalizată cu `exc_info=True` (traceback-ul întreg).
    logging.getLogger("codrut.model").error("eroare_test_276", exc_info=prins.value)
    assert "eroare_test_276" in caplog.text
    assert CHEIE_FALSA not in caplog.text


async def test_3_corpul_are_exact_cheile(tmp_path) -> None:
    req, _, _ = await trimite(tmp_path, cerere())
    corp = json.loads(req.content)
    assert set(corp) == CHEI_ADMISE | {"system"}
    assert not (set(corp) & CHEI_INTERZISE)
    req, _, _ = await trimite(tmp_path, cerere(system_instruction=None))
    assert set(json.loads(req.content)) == CHEI_ADMISE


async def test_4_system_thinking_geo_max_tokens(tmp_path) -> None:
    text = "Ești Cody.\n«Ghilimele» — „și diacritice” ăîâșț"
    req, _, _ = await trimite(tmp_path, cerere(system_instruction=text))
    corp = json.loads(req.content)
    assert corp["system"] == [
        {"type": "text", "text": text, "cache_control": {"type": "ephemeral"}}
    ]
    assert corp["thinking"] == {"type": "disabled"}
    assert corp["inference_geo"] == "global"
    assert corp["max_tokens"] == 321
    assert corp["model"] == "claude-haiku-5-5"


@pytest.mark.parametrize(
    ("scop", "efort"),
    [
        (GenerationPurpose.actor, "low"),
        (GenerationPurpose.evaluator, "medium"),
        (GenerationPurpose.summary, "medium"),
        (GenerationPurpose.coach, "medium"),
    ],
)
async def test_5_efortul_dupa_scop(tmp_path, scop, efort) -> None:
    req, _, _ = await trimite(tmp_path, cerere(purpose=scop))
    assert json.loads(req.content)["output_config"] == {"effort": efort}


async def test_6_rolurile_si_textele(tmp_path) -> None:
    texte = ("Bună, eu sunt Cody.", "Salut!\nAm o «problemă» — „mare”.", "Spune.", "Gata, ăîâșț")
    mesaje = tuple(
        GenerationMessage(role=r, text=t)
        for r, t in zip(("model", "user", "model", "user"), texte, strict=True)
    )
    req, _, _ = await trimite(tmp_path, cerere(messages=mesaje))
    corp = json.loads(req.content)
    assert [m["role"] for m in corp["messages"]] == ["assistant", "user", "assistant", "user"]
    assert [m["content"] for m in corp["messages"]] == list(texte)


async def test_7_thinking_budget_si_json_nu_schimba_corpul(tmp_path) -> None:
    simplu, _, _ = await trimite(tmp_path, cerere())
    cu_ele, _, _ = await trimite(
        tmp_path, cerere(thinking_budget=1024, response_mime_type="application/json")
    )
    assert json.loads(simplu.content) == json.loads(cu_ele.content)
