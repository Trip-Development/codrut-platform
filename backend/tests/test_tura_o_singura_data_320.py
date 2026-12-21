"""O tură retrimisă cu aceeași cheie nu se salvează de două ori — plicul 320.

Ecranul trimite pe ruta treptată antetul `X-Cody-Tura`; serverul ține minte 15 minute, în Redis,
rândurile unei ture reușite. Fără antet, sau cu unul nevalid, totul merge ca înainte.
Zero apeluri la modele: motorul e prefăcut. Texte inventate.
"""

from __future__ import annotations

import json
import logging
import uuid

import pytest
from redis.asyncio import Redis

from codrut.contracts.generation import GenerationError
from codrut.core.config import get_settings
from test_practice_router import make_test_client
from test_text_treptat_312 import OMUL, Motor, _aprinde, _context, _evenimente, _sesiune_pornita

ANTET = "X-Cody-Tura"
ALT_TEXT = "Hai să ne uităm împreună la ce se poate face până vineri la prânz."


def _cheie() -> str:
    return str(uuid.uuid4())


class _Fabrica:
    """Dă serviciului motoare prefăcute și ține minte câte cereri pe bucăți au primit."""

    def __init__(self, **optiuni) -> None:
        self.optiuni = optiuni
        self.motoare: list[Motor] = []

    def __call__(self, setari) -> Motor:
        motor = Motor(setari, **self.optiuni)
        self.motoare.append(motor)
        return motor

    @property
    def fluxuri(self) -> int:
        return sum(m.apeluri_flux for m in self.motoare)


async def _trimite(client, sesiune: str, cheie: str | None, text: str = OMUL, ruta="turns/treptat"):
    antete = {} if cheie is None else {ANTET: cheie}
    return await client.post(
        f"/api/practice/sessions/{sesiune}/{ruta}", json={"text": text}, headers=antete
    )


async def _replici(client, sesiune: str) -> list[dict]:
    return (await client.get(f"/api/practice/sessions/{sesiune}")).json()["turns"]


def _ale_omului(replici: list[dict], text: str = OMUL) -> list[dict]:
    return [r for r in replici if r["role"] == "participant" and r["text"] == text]


def _gata(raspuns) -> dict:
    evenimente = _evenimente(raspuns.text)
    assert evenimente[-1][0] == "gata"
    return json.loads(evenimente[-1][1])


@pytest.fixture(autouse=True)
async def _fara_note_ramase():
    from codrut.modules.practice.service import asteapta_notele

    yield
    await asteapta_notele()


@pytest.mark.asyncio
async def test_r1_r9_aceeasi_cheie_o_singura_tura(monkeypatch, caplog) -> None:
    caplog.set_level(logging.INFO, logger="codrut.modules.practice.router")
    ctx, fabrica, cheie = await _context(), _Fabrica(), _cheie()
    _aprinde(monkeypatch, True, fabrica)
    async with make_test_client(ctx["participant"]) as client:
        sesiune = await _sesiune_pornita(client, ctx)
        inainte = len(await _replici(client, sesiune))
        prima = _gata(await _trimite(client, sesiune, cheie))
        a_doua = await _trimite(client, sesiune, cheie)
        assert a_doua.status_code == 200
        assert a_doua.headers["content-type"].startswith("application/json"), "tură nouă, pe bucăți"
        corp = a_doua.json()
        assert corp["participant_turn"]["id"] == prima["participant_turn"]["id"]
        assert corp["actor_turn"]["id"] == prima["actor_turn"]["id"]
        assert corp["session_state"] == prima["session_state"]
        assert sorted(corp) == sorted(prima)
        replici = await _replici(client, sesiune)
        assert len(replici) == inainte + 2
        assert len(_ale_omului(replici)) == 1
    assert fabrica.fluxuri == 1
    redis = Redis.from_url(get_settings().redis_url, decode_responses=True)
    try:
        assert 0 < await redis.ttl(f"codrut:practice:tura:{sesiune}:{cheie}") <= 900
    finally:
        await redis.aclose()
    # r9: un singur rând în jurnal, fără text și fără cheie
    randuri = [r.getMessage() for r in caplog.records if "practice_tura" in r.getMessage()]
    assert randuri == [f"practice_tura_repetata sesiune={sesiune}"]
    assert cheie not in caplog.text and OMUL not in caplog.text


async def _doua_ture(monkeypatch, cheia_1, cheia_2, text_2: str = OMUL) -> None:
    ctx, fabrica = await _context(), _Fabrica()
    _aprinde(monkeypatch, True, fabrica)
    async with make_test_client(ctx["participant"]) as client:
        sesiune = await _sesiune_pornita(client, ctx)
        inainte = len(await _replici(client, sesiune))
        for cheie, text in ((cheia_1, OMUL), (cheia_2, text_2)):
            r = await _trimite(client, sesiune, cheie, text)
            assert r.status_code == 200
            assert r.headers["content-type"].startswith("text/event-stream")
        assert len(await _replici(client, sesiune)) == inainte + 4
    assert fabrica.fluxuri == 2


@pytest.mark.asyncio
async def test_r2_fara_antet_ca_azi(monkeypatch) -> None:
    await _doua_ture(monkeypatch, None, None)


@pytest.mark.asyncio
async def test_r3_chei_diferite_doua_ture(monkeypatch) -> None:
    await _doua_ture(monkeypatch, _cheie(), _cheie())


@pytest.mark.asyncio
async def test_r4_cheia_tine_de_sesiune(monkeypatch) -> None:
    ctx, fabrica, cheie = await _context(), _Fabrica(), _cheie()
    _aprinde(monkeypatch, True, fabrica)
    async with make_test_client(ctx["participant"]) as client:
        una = await _sesiune_pornita(client, ctx)
        prima = _gata(await _trimite(client, una, cheie))
        alta = await _sesiune_pornita(client, ctx)
        assert alta != una
        a_doua = _gata(await _trimite(client, alta, cheie))
        assert a_doua["participant_turn"]["id"] != prima["participant_turn"]["id"]
        assert len(_ale_omului(await _replici(client, alta))) == 1
    assert fabrica.fluxuri == 2


@pytest.mark.asyncio
@pytest.mark.parametrize("cheie", ["abc", "a" * 65, "a b"])
async def test_r5_cheie_nevalida_ca_azi(monkeypatch, cheie) -> None:
    await _doua_ture(monkeypatch, cheie, cheie)


class _MotorPicat(Motor):
    """Cade pe amândouă drumurile (la o eroare pe flux, serviciul încearcă și drumul întreg)."""

    async def generate(self, cerere):
        self.apeluri_generate += 1
        raise GenerationError("picat", code="vertex_http_error", http_status=500)


@pytest.mark.asyncio
async def test_r6_o_tura_picata_nu_se_tine_minte(monkeypatch) -> None:
    ctx, bun, cheie = await _context(), _Fabrica(), _cheie()
    _aprinde(monkeypatch, True, bun)
    async with make_test_client(ctx["participant"]) as client:
        sesiune = await _sesiune_pornita(client, ctx)
        _aprinde(monkeypatch, True, lambda s: _MotorPicat(s, cod_http=500))
        picata = await _trimite(client, sesiune, cheie)
        assert '"actor_turn":{' not in picata.text
        assert "vertex_http_error" in picata.text
        _aprinde(monkeypatch, True, bun)
        assert _gata(await _trimite(client, sesiune, cheie))["actor_turn"] is not None
    assert bun.fluxuri == 1


@pytest.mark.asyncio
async def test_r7_comutatorul_stins_ramane_404(monkeypatch) -> None:
    ctx, cheie = await _context(), _cheie()
    _aprinde(monkeypatch, True, _Fabrica())
    async with make_test_client(ctx["participant"]) as client:
        sesiune = await _sesiune_pornita(client, ctx)
        _gata(await _trimite(client, sesiune, cheie))
        _aprinde(monkeypatch, False)
        r = await _trimite(client, sesiune, cheie)
        assert r.status_code == 404 and r.json()["error"]["code"] == "text_treptat_oprit"


@pytest.mark.asyncio
async def test_r8_ruta_veche_ignora_antetul(monkeypatch) -> None:
    ctx, cheie = await _context(), _cheie()
    _aprinde(monkeypatch, True, _Fabrica())
    async with make_test_client(ctx["participant"]) as client:
        sesiune = await _sesiune_pornita(client, ctx)
        for _ in range(2):
            assert (await _trimite(client, sesiune, cheie, ruta="turns")).status_code == 200
        assert len(_ale_omului(await _replici(client, sesiune))) == 2


@pytest.mark.asyncio
async def test_r10_alt_om_nu_primeste_nimic(monkeypatch) -> None:
    ctx, strain, cheie = await _context(), await _context(), _cheie()
    _aprinde(monkeypatch, True, _Fabrica())
    async with make_test_client(ctx["participant"]) as client:
        sesiune = await _sesiune_pornita(client, ctx)
        prima = _gata(await _trimite(client, sesiune, cheie))
    async with make_test_client(strain["participant"]) as client:
        cu_cheia = await _trimite(client, sesiune, cheie)
        fara_cheie = await _trimite(client, sesiune, None)
    assert cu_cheia.status_code == fara_cheie.status_code >= 400
    assert cu_cheia.json()["error"]["code"] == fara_cheie.json()["error"]["code"]
    assert prima["participant_turn"]["id"] not in cu_cheia.text
    assert OMUL not in cu_cheia.text


@pytest.mark.asyncio
async def test_r11_aceeasi_cheie_alt_text_tura_noua(monkeypatch) -> None:
    cheie = _cheie()
    await _doua_ture(monkeypatch, cheie, cheie, ALT_TEXT)


@pytest.mark.asyncio
async def test_r12_redis_cazut_la_cheie_ca_azi(monkeypatch, caplog) -> None:
    from codrut.modules.practice import router as modul_ruta

    class RedisCazut:
        @staticmethod
        def from_url(*_a, **_k):
            raise ConnectionError("căzut")

    caplog.set_level(logging.INFO, logger="codrut.modules.practice.router")
    ctx, fabrica, cheie = await _context(), _Fabrica(), _cheie()
    _aprinde(monkeypatch, True, fabrica)
    async with make_test_client(ctx["participant"]) as client:
        sesiune = await _sesiune_pornita(client, ctx)
        monkeypatch.setattr(modul_ruta, "Redis", RedisCazut)
        assert _gata(await _trimite(client, sesiune, cheie))["actor_turn"] is not None
    assert fabrica.fluxuri == 1
    nefolosite = [m for m in caplog.messages if m.startswith("practice_tura_cheie_nefolosita")]
    assert nefolosite == ["practice_tura_cheie_nefolosita motiv=ConnectionError"] * 2
    assert cheie not in caplog.text
