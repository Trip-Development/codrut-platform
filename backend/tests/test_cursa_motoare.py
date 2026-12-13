"""Cursa: Google întâi, Claude după prag — plicul 276-A (§3, cursa 1–15, CI-276A-4/5/8/9/10).

Furnizori FALȘI, ținuți de `asyncio.Event`: testul le dă drumul când vrea. Pragul se pune prin
atribuire după construire (`ge=1.0` din setări nu se aplică la atribuire), ca singura așteptare
reală să fie pragul, cel mult 0,1 s. Zero rețea, cheie FALSĂ în `tmp_path`.
"""

from __future__ import annotations

import asyncio
import logging
from decimal import Decimal
from unittest.mock import MagicMock

import pytest
from google.oauth2 import service_account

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
from codrut.core.errors import DomainError

CHEIE_FALSA = "cheie-falsa-de-test-276"
PRAG = 0.05
MARCAJ = "MARCAJ-UNIC-TEXT-276"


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
    cursa_motoare._IN_FUNDAL.clear()


class Fals:
    """Un motor fals: răspunde când i se dă drumul (sau imediat), numără cererile, vede anularea."""

    def __init__(
        self,
        nume: str,
        *,
        text: str = "ok",
        cost: str = "0.001",
        eroare: Exception | None = None,
        imediat: bool = False,
    ) -> None:
        self.nume = nume
        self.text = text
        self.cost = Decimal(cost)
        self.eroare = eroare
        self.drum = asyncio.Event()
        if imediat:
            self.drum.set()
        self.cereri = 0
        self.anulat = False
        self.audio = 0

    async def generate(self, request: GenerationRequest) -> GenerationResult:
        self.cereri += 1
        try:
            await self.drum.wait()
        except asyncio.CancelledError:
            self.anulat = True
            raise
        if self.eroare is not None:
            raise self.eroare
        return GenerationResult(
            text=self.text,
            usage=TokenUsage(),
            provider=GenerationProviderKey.vertex,
            model=self.nume,
            region="fals",
            finish_reason="STOP",
            estimated_usd=self.cost,
        )

    async def transcribe_audio(self, audio_bytes: bytes, mime_type: str = "audio/webm"):
        self.audio += 1
        return "transcris", TokenUsage(), Decimal("0")


def setari(tmp_path, **extra) -> Settings:
    fisier = tmp_path / "cheie-anthropic"
    fisier.write_text(CHEIE_FALSA, encoding="utf-8")
    valori = {
        "anthropic_model": "claude-haiku-5-5",
        "anthropic_api_key_path": str(fisier),
        "motor2_cursa_enabled": True,
    }
    valori.update(extra)
    s = Settings(**valori)
    # Pragul mic se pune prin atribuire: `ge=1.0` nu se verifică la atribuire (CI-276A-4).
    s.motor2_cursa_prag_actor_s = PRAG
    s.motor2_cursa_prag_profesor_s = PRAG * 2
    return s


def cerere(scop: GenerationPurpose = GenerationPurpose.actor, **extra) -> GenerationRequest:
    valori = {
        "messages": (GenerationMessage(role="user", text="Salut"),),
        "system_instruction": "Ești Cody.",
        "purpose": scop,
        "max_output_tokens": 100,
    }
    valori.update(extra)
    return GenerationRequest(**valori)


def cursa(tmp_path, google: Fals, claude: Fals, **extra):
    from codrut.modules.practice.cursa_motoare import CursaMotoare

    # CI-276A-5: argumentele pe nume, exact ca la 276-B.
    return CursaMotoare(principal=google, rezerva=claude, settings=setari(tmp_path, **extra))


def maxim_claude(tmp_path, req: GenerationRequest) -> Decimal:
    from codrut.modules.practice.motor_anthropic import cost_maxim_anthropic

    return cost_maxim_anthropic(req, setari(tmp_path))


def maxim_google(tmp_path, req: GenerationRequest) -> Decimal:
    from codrut.modules.practice.pricing import estimate_pessimistic_cost

    s = setari(tmp_path)
    octeti = len((req.system_instruction or "").encode()) + sum(
        len(m.text.encode()) for m in req.messages
    )
    model = (
        s.vertex_evaluator_model
        if req.purpose == GenerationPurpose.evaluator
        else s.vertex_actor_model
    )
    return estimate_pessimistic_cost(
        octeti, req.max_output_tokens, req.thinking_budget, s, model=model
    )


async def test_1_google_inainte_de_prag(tmp_path, caplog) -> None:
    caplog.set_level(logging.INFO)
    g, c = Fals("g", imediat=True, cost="0.002"), Fals("c", imediat=True)
    r = await cursa(tmp_path, g, c).generate(cerere())
    assert r.model == "g"
    assert r.estimated_usd == Decimal("0.002")
    assert c.cereri == 0
    assert "rezerva=nu" in caplog.text and "castigator=vertex" in caplog.text


async def test_2_google_lent_claude_castiga_google_continua(tmp_path, caplog) -> None:
    from codrut.modules.practice import cursa_motoare

    caplog.set_level(logging.INFO)
    g, c = Fals("g", cost="0.002"), Fals("c", imediat=True, cost="0.003")
    req = cerere()
    r = await cursa(tmp_path, g, c).generate(req)
    assert r.model == "c"
    assert r.estimated_usd == Decimal("0.003") + maxim_google(tmp_path, req)
    assert "castigator=anthropic" in caplog.text and "motiv=prag" in caplog.text
    assert not g.anulat
    assert len(cursa_motoare._IN_FUNDAL) == 1
    g.drum.set()
    await cursa_motoare.asteapta_in_fundal()
    assert not g.anulat
    assert "model_cursa_tarziu motor=vertex" in caplog.text
    assert "rezultat=ok cost=0.002" in caplog.text
    assert not cursa_motoare._IN_FUNDAL


async def test_3_google_castiga_dupa_ce_claude_a_pornit(tmp_path) -> None:
    g, c = Fals("g", cost="0.002"), Fals("c")
    req = cerere()
    sarcina = asyncio.create_task(cursa(tmp_path, g, c).generate(req))
    while c.cereri == 0:
        await asyncio.sleep(0.01)
    g.drum.set()
    r = await sarcina
    assert r.model == "g"
    assert c.anulat
    assert r.estimated_usd == Decimal("0.002") + maxim_claude(tmp_path, req)


@pytest.mark.parametrize(
    "eroare",
    [
        GenerationError("x", code="vertex_rate_limited", http_status=429),
        GenerationError("x", code="vertex_network_error"),
        GenerationError("x", code="vertex_http_error", http_status=503),
    ],
)
async def test_4_eroare_care_comuta_porneste_claude_imediat(tmp_path, caplog, eroare) -> None:
    caplog.set_level(logging.INFO)
    g, c = Fals("g", imediat=True, eroare=eroare), Fals("c", imediat=True, cost="0.003")
    curs = cursa(tmp_path, g, c)
    curs.settings.motor2_cursa_prag_actor_s = 30.0  # nu se așteaptă pragul
    r = await asyncio.wait_for(curs.generate(cerere()), timeout=5)
    assert r.model == "c"
    assert r.estimated_usd == Decimal("0.003")
    assert "motiv=eroare_principal" in caplog.text


@pytest.mark.parametrize(
    "eroare",
    [
        GenerationError("x", code="vertex_http_error", http_status=400),
        GenerationError("x", code="vertex_no_candidates"),
    ],
)
async def test_5_eroare_care_nu_comuta_se_ridica(tmp_path, eroare) -> None:
    g, c = Fals("g", imediat=True, eroare=eroare), Fals("c", imediat=True)
    with pytest.raises(GenerationError) as prins:
        await cursa(tmp_path, g, c).generate(cerere())
    assert prins.value is eroare
    assert c.cereri == 0


async def test_6_text_gol_porneste_claude_imediat(tmp_path, caplog) -> None:
    caplog.set_level(logging.INFO)
    g, c = Fals("g", imediat=True, text="  ", cost="0.002"), Fals("c", imediat=True, cost="0.003")
    curs = cursa(tmp_path, g, c)
    curs.settings.motor2_cursa_prag_actor_s = 30.0
    r = await asyncio.wait_for(curs.generate(cerere()), timeout=5)
    assert r.model == "c"
    assert r.estimated_usd == Decimal("0.005")
    assert "motiv=gol_principal" in caplog.text


@pytest.mark.parametrize(
    "eroare",
    [
        GenerationError("x", code="vertex_http_error", http_status=400),
        GenerationError("x", code="vertex_http_error", http_status=401),
        GenerationError("x", code="vertex_rate_limited", http_status=429),
    ],
)
async def test_7_eroarea_lui_claude_se_asteapta_google(tmp_path, caplog, eroare) -> None:
    caplog.set_level(logging.INFO)
    g, c = Fals("g", cost="0.002"), Fals("c", imediat=True, eroare=eroare)
    req = cerere()
    sarcina = asyncio.create_task(cursa(tmp_path, g, c).generate(req))
    while c.cereri == 0:
        await asyncio.sleep(0.01)
    await asyncio.sleep(0.02)
    assert not sarcina.done()
    g.drum.set()
    r = await sarcina
    assert r.model == "g"
    assert r.estimated_usd == Decimal("0.002") + maxim_claude(tmp_path, req)
    assert "rezerva=eroare" in caplog.text
    assert f"cod_rezerva={eroare.code}" in caplog.text


async def test_8_amandoua_cad_eroarea_lui_google(tmp_path) -> None:
    eg = GenerationError("g", code="vertex_rate_limited", http_status=429)
    ec = GenerationError("c", code="vertex_http_error", http_status=500)
    g, c = Fals("g", imediat=True, eroare=eg), Fals("c", imediat=True, eroare=ec)
    req = cerere()
    with pytest.raises(GenerationError) as prins:
        await cursa(tmp_path, g, c).generate(req)
    assert prins.value is eg
    assert prins.value.cost_risipit_usd == maxim_claude(tmp_path, req)


async def test_8b_google_gol_claude_cazut(tmp_path) -> None:
    ec = GenerationError("c", code="vertex_http_error", http_status=500)
    g = Fals("g", imediat=True, text="", cost="0.002")
    c = Fals("c", imediat=True, eroare=ec)
    req = cerere()
    r = await cursa(tmp_path, g, c).generate(req)
    assert r.text == ""
    assert r.estimated_usd == Decimal("0.002") + maxim_claude(tmp_path, req)


async def test_8c_claude_gol_e_ca_o_eroare(tmp_path, caplog) -> None:
    caplog.set_level(logging.INFO)
    eg = GenerationError("g", code="vertex_network_error")
    g = Fals("g", imediat=True, eroare=eg)
    c = Fals("c", imediat=True, text="", cost="0.0007")
    with pytest.raises(GenerationError) as prins:
        await cursa(tmp_path, g, c).generate(cerere())
    assert prins.value is eg
    assert prins.value.cost_risipit_usd == Decimal("0.0007")
    assert "cod_rezerva=gol_rezerva" in caplog.text


async def test_9_anularea_din_afara(tmp_path, caplog) -> None:
    caplog.set_level(logging.INFO)
    g, c = Fals("g"), Fals("c")
    inainte = set(asyncio.all_tasks())
    with pytest.raises(asyncio.TimeoutError):
        await asyncio.wait_for(cursa(tmp_path, g, c).generate(cerere()), timeout=PRAG * 3)
    assert g.anulat and c.anulat
    ramase = {t for t in asyncio.all_tasks() if t not in inainte and not t.done()}
    assert ramase == set()
    assert "model_cursa_anulata scop=actor rezerva=pornita" in caplog.text


@pytest.mark.parametrize(
    ("scop", "camp"),
    [
        (GenerationPurpose.actor, "motor2_cursa_prag_actor_s"),
        (GenerationPurpose.evaluator, "motor2_cursa_prag_profesor_s"),
        (GenerationPurpose.summary, "motor2_cursa_prag_profesor_s"),
        (GenerationPurpose.coach, "motor2_cursa_prag_profesor_s"),
    ],
)
async def test_10_pragul_dupa_scop(tmp_path, scop, camp) -> None:
    g, c = Fals("g"), Fals("c")
    curs = cursa(tmp_path, g, c)
    curs.settings.motor2_cursa_prag_actor_s = 30.0
    curs.settings.motor2_cursa_prag_profesor_s = 30.0
    setattr(curs.settings, camp, PRAG)
    sarcina = asyncio.create_task(curs.generate(cerere(scop)))
    await asyncio.sleep(PRAG * 4)
    assert c.cereri == 1
    c.drum.set()
    g.drum.set()
    await sarcina


async def test_11_fara_rezerva_json_si_scop(tmp_path, caplog) -> None:
    caplog.set_level(logging.INFO)
    g, c = Fals("g"), Fals("c", imediat=True)
    curs = cursa(tmp_path, g, c, motor2_cursa_si_json=False)
    sarcina = asyncio.create_task(curs.generate(cerere(response_mime_type="application/json")))
    await asyncio.sleep(PRAG * 3)
    g.drum.set()
    await sarcina
    assert c.cereri == 0
    assert "motiv=json" in caplog.text

    g2, c2 = Fals("g"), Fals("c", imediat=True)
    curs = cursa(tmp_path, g2, c2, motor2_cursa_scopuri="evaluator")
    sarcina = asyncio.create_task(curs.generate(cerere(GenerationPurpose.actor)))
    await asyncio.sleep(PRAG * 3)
    g2.drum.set()
    await sarcina
    assert c2.cereri == 0
    assert "motiv=scop" in caplog.text


def test_11b_scop_necunoscut_la_construire(tmp_path) -> None:
    from codrut.modules.practice.cursa_motoare import CursaMotoare

    with pytest.raises(DomainError) as prins:
        CursaMotoare(
            principal=Fals("g"),
            rezerva=Fals("c"),
            settings=setari(tmp_path, motor2_cursa_scopuri="actor,necunoscut"),
        )
    assert prins.value.code == "anthropic_neconfigurat"


async def test_12_peste_100k_fara_rezerva(tmp_path, caplog) -> None:
    caplog.set_level(logging.INFO)
    g, c = Fals("g"), Fals("c", imediat=True)
    mare = cerere(system_instruction="x" * 200_000)
    sarcina = asyncio.create_task(cursa(tmp_path, g, c).generate(mare))
    await asyncio.sleep(PRAG * 3)
    g.drum.set()
    await sarcina
    assert c.cereri == 0
    assert "motiv=peste_100k" in caplog.text


async def test_13_jurnalul_fara_text_si_fara_cheie(tmp_path, caplog) -> None:
    from codrut.modules.practice import cursa_motoare

    caplog.set_level(logging.DEBUG)
    g, c = Fals("g"), Fals("c", imediat=True)
    req = cerere(
        system_instruction=f"Instrucțiune {MARCAJ}",
        messages=(GenerationMessage(role="user", text=f"Mesaj {MARCAJ}"),),
    )
    await cursa(tmp_path, g, c).generate(req)
    g.drum.set()
    await cursa_motoare.asteapta_in_fundal()
    assert "model_cursa " in caplog.text
    assert MARCAJ not in caplog.text
    assert CHEIE_FALSA not in caplog.text


async def test_14_audio_numai_la_principal(tmp_path) -> None:
    g, c = Fals("g"), Fals("c")
    text, _, _ = await cursa(tmp_path, g, c).transcribe_audio(b"abc")
    assert text == "transcris"
    assert (g.audio, c.audio) == (1, 0)


async def test_15_doua_cereri_deodata(tmp_path) -> None:
    g, c = Fals("g", imediat=True), Fals("c", imediat=True)
    curs = cursa(tmp_path, g, c)
    a, b = await asyncio.gather(
        curs.generate(cerere()), curs.generate(cerere(GenerationPurpose.evaluator))
    )
    assert (a.model, b.model) == ("g", "g")
    assert g.cereri == 2


@pytest.fixture
def cheie_google_falsa(tmp_path, monkeypatch):
    fisier = tmp_path / "cheie-google-falsa.json"
    fisier.write_text("{}", encoding="utf-8")

    def _din_fisier(cale, scopes=None):
        acreditari = MagicMock()
        acreditari.valid = True
        acreditari.token = "token-fals-276-cursa"  # noqa: S105
        return acreditari

    monkeypatch.setattr(
        service_account.Credentials, "from_service_account_file", staticmethod(_din_fisier)
    )
    return str(fisier)


def test_16_build_generation_provider(tmp_path, cheie_google_falsa, caplog) -> None:
    from codrut.modules.practice import motoare
    from codrut.modules.practice.cursa_motoare import CursaMotoare
    from codrut.modules.practice.generation_provider import (
        VertexGenerationProvider,
        build_generation_provider,
    )
    from codrut.modules.practice.motor_anthropic import AnthropicGenerationProvider

    caplog.set_level(logging.WARNING)

    def s(**extra) -> Settings:
        return setari(
            tmp_path,
            generation_provider="vertex",
            vertex_credentials_path=cheie_google_falsa,
            **extra,
        )

    lipsa = str(tmp_path / "nu-exista")
    p1 = build_generation_provider(s(anthropic_api_key_path=lipsa))
    p2 = build_generation_provider(s(anthropic_api_key_path=lipsa))
    assert type(p1) is VertexGenerationProvider and type(p2) is VertexGenerationProvider
    assert caplog.text.count("model_cursa_oprita motiv=anthropic_neconfigurat") == 1

    p = build_generation_provider(s())
    assert type(p) is CursaMotoare
    assert type(p.principal) is VertexGenerationProvider
    assert type(p.rezerva) is AnthropicGenerationProvider
    assert p.rezerva.reincercari is False

    p = build_generation_provider(s(motor2_cursa_enabled=False))
    assert type(p) is VertexGenerationProvider

    p = build_generation_provider(s(generation_engines="vertex,anthropic"))
    assert type(p) is motoare.ComutareMotoare

    p = build_generation_provider(s(motor2_cursa_scopuri="actor,gresit"))
    assert type(p) is VertexGenerationProvider

    p = build_generation_provider(
        s(
            generation_engines="vertex,claude_vertex",
            claude_vertex_model="m",
            claude_vertex_region="eu",
            prices_by_model='{"m": ["1", "1", "1", "1"]}',
        )
    )
    assert type(p) is CursaMotoare
    assert type(p.principal) is motoare.ComutareMotoare
