"""Plicul 278-C: bărbații cu Puck, femeile fără voce de bărbat, nota cu vocea pregătită pe server.

Google e FALS peste tot (`httpx.MockTransport` care numără cererile), redis e fals (`RedisFals` din
`test_voce_ruta.py`), sunetul se păstrează în `tmp_path`. Zero apeluri adevărate. Modulul `voce` și
funcțiile noi se iau ÎN fiecare test, ca pe bază fiecare test să pice singur, cu motivul lui
(lecția CI-278A-10 c). Toate textele sunt inventate.
"""

from __future__ import annotations

import asyncio
import importlib
import logging
import time
from decimal import Decimal
from types import SimpleNamespace

import httpx
import pytest

from test_voce_ruta import (
    ADRESA,
    TEXT_ACTOR,
    TOKEN,
    GoogleFals,
    RedisFals,
    client_vocii,
    context_cu_replica,
    setari_vocii,
    url,
)

CHARON = "ro-RO-Chirp3-HD-Charon"
PUCK = "ro-RO-Chirp3-HD-Puck"
SCENA = "Situația: o discuție."
NOTA = (
    "Ai cerut limpede un termen și ai spus ce urmează, fără reproșuri.\n\n[🏆 Scor: 9/10]"
)


def _voce():
    return importlib.import_module("codrut.modules.practice.voce")


def _nume():
    from codrut.modules.practice.prompts import NUME_BARBATI, NUME_FEMEI

    return list(NUME_FEMEI), list(NUME_BARBATI)


@pytest.fixture(autouse=True)
async def _pregatirile_golite():
    """Așteaptă și golește pregătirile după fiecare test (CI-278C-7)."""
    yield
    voce = _voce()
    pregatiri = getattr(voce, "_PREGATIRI", None)
    if pregatiri:
        await asyncio.gather(*list(pregatiri), return_exceptions=True)
        pregatiri.clear()


def _google_si_redis(monkeypatch, google: GoogleFals, redis: RedisFals) -> None:
    """Pregătirea își ia singură redis-ul și clientul: le înlocuim pe ale procesului (CI-278C-7)."""
    voce = _voce()
    original = voce.ClientulVocii

    def fabrica(settings, client=None, token=None):
        return original(
            settings,
            client=client or httpx.AsyncClient(transport=httpx.MockTransport(google)),
            token=token or TOKEN,
        )

    monkeypatch.setattr(voce, "redis_al_procesului", lambda s: redis)
    monkeypatch.setattr(voce, "ClientulVocii", fabrica)


def _semn(redis: RedisFals, user_id) -> None:
    redis.valori[f"codrut:voce:asculta:{user_id}"] = "1"


async def _nota_scrisa(settings, t, nota: str, cheie_om: str | None):
    """`_scrie_nota` pe un rând „vine”, cu nota dată; întoarce cât a durat chemarea."""
    from codrut.core.database import SessionLocal
    from codrut.modules.practice.service import PracticeSessionService

    async def gata():
        return SimpleNamespace(text=nota, estimated_usd=Decimal("0"))

    async with SessionLocal() as s:
        svc = PracticeSessionService(session=s, settings=settings)
        sarcina = asyncio.create_task(gata())
        t0 = time.monotonic()
        if cheie_om is None:
            await svc._scrie_nota(
                t.id, t.id, sarcina, TEXT_ACTOR, Decimal("0"), t.session_id, time.monotonic()
            )
        else:
            await svc._scrie_nota(
                t.id,
                t.id,
                sarcina,
                TEXT_ACTOR,
                Decimal("0"),
                t.session_id,
                time.monotonic(),
                cheie_om=cheie_om,
            )
        return time.monotonic() - t0


async def _recitit(turn_id):
    from codrut.core.database import SessionLocal
    from codrut.modules.practice.models import PracticeTurn

    async with SessionLocal() as s:
        return await s.get(PracticeTurn, turn_id)


async def _rand_vine():
    return await context_cu_replica(text_evaluator=None, stare="vine", text=TEXT_ACTOR)


def _nr_profesor(voce, settings, nota: str) -> int:
    """Locul bucății profesorului în rândul scris (istoricul citește setările procesului)."""
    bucati = voce.bucatile_replicii(None, TEXT_ACTOR, nota, "gata", settings.tts_max_litere)
    assert bucati[-1].rol == "profesor"
    return len(bucati) - 1


def _jurnal(caplog) -> str:
    return "\n".join(r.getMessage() for r in caplog.records)


# ---- v: vocile ----


def test_v1_barbatii_au_puck() -> None:
    voce = _voce()
    _, barbati = _nume()
    assert voce.VOCE_BARBAT == PUCK
    assert voce.VOCE_BARBAT != voce.VOCE_PROFESOR
    for p in barbati:
        assert voce.vocea_personajului(f"{p}: „Bună.”")[0] == PUCK, p


@pytest.mark.parametrize(
    "forma", ["{p}: „Bună.”", "{p} Pop: „Bună.”", "{p}: Bună.", "**{p}:** „Bună.”"]
)
def test_v2a_femeile_formele_bune(forma) -> None:
    voce = _voce()
    femei, _ = _nume()
    for p in femei:
        bucati = voce.bucatile_scenei(SCENA + "\n" + forma.format(p=p))
        cu_buna = [b for b in bucati if "Bună" in b.text]
        assert cu_buna, (p, bucati)
        assert all(b.voce in voce.VOCI_FEMEI for b in cu_buna), (p, bucati)
        assert all(b.voce not in (CHARON, PUCK) for b in cu_buna), (p, bucati)


FORME_STRAMBE = ["{p} (zâmbind): „Bună.”", "{P}: „Bună.”", "{p}, încet: „Bună.”"]


def _fara_voce_pe_buna(nume: list[str]) -> None:
    voce = _voce()
    for p in nume:
        for forma in FORME_STRAMBE:
            text = forma.format(p=p, P=p.upper())
            bucati = voce.bucatile_scenei(SCENA + "\n" + text)
            assert not [b for b in bucati if "Bună" in b.text], (text, bucati)
            assert bucati == [voce.Bucata("scena", CHARON, SCENA)], (text, bucati)


def test_v2b_femeile_formele_strambe_fara_voce() -> None:
    femei, _ = _nume()
    _fara_voce_pe_buna(femei)


def test_v3_barbatii_formele_strambe_fara_voce() -> None:
    _, barbati = _nume()
    _fara_voce_pe_buna(barbati)


def test_v4_pe_fata_prenumele_nerecunoscut() -> None:
    voce = _voce()
    femei, barbati = _nume()
    for p in ("Larisa", "Tudor"):
        assert p not in femei and p not in barbati
    assert voce.bucatile_scenei("Larisa: „Bună.”") == []
    assert voce.bucatile_scenei("„Bună.”") == []
    assert voce.bucatile_scenei("Tudor Crețu: „Bună.”") == []
    assert voce.bucatile_scenei("Larisa: Bună.") == [
        voce.Bucata("scena", CHARON, "Larisa: Bună.")
    ]


def test_v5_povestea_cu_prenume_ramane_scena() -> None:
    voce = _voce()
    text = "Elena intră în birou, încruntată."
    assert voce.bucatile_scenei(text) == [voce.Bucata("scena", CHARON, text)]


def test_v6_listele() -> None:
    femei, barbati = _nume()
    assert len(femei) == 10 and len(barbati) == 10
    assert set(femei) & set(barbati) == set()


# ---- p: nota cu vocea pregătită ----


@pytest.mark.asyncio
async def test_p1_nota_pregatita_cap_coada(tmp_path, monkeypatch) -> None:
    voce = _voce()
    ctx, t = await _rand_vine()
    google, redis = GoogleFals(intarziere=0.5), RedisFals()
    _google_si_redis(monkeypatch, google, redis)
    _semn(redis, ctx["principal"].user_id)
    s = setari_vocii(tmp_path)
    durata = await _nota_scrisa(s, t, NOTA, str(ctx["principal"].user_id))
    assert durata < 0.4
    assert any(not x.done() for x in voce._PREGATIRI)
    rand = await _recitit(t.id)
    assert rand.evaluare_stare == "gata" and rand.text_evaluator == NOTA
    await voce.asteapta_pregatirile()
    assert len(google.cereri) == 1 and str(google.cereri[0].url) == ADRESA
    corp = google.corpuri()[0]
    assert corp["voice"]["name"] == CHARON
    assert corp["input"]["text"] == voce.curata(NOTA)
    nr = _nr_profesor(voce, s, NOTA)
    async with client_vocii(ctx["principal"], s, redis=redis, google=google) as c:
        r = await c.get(url(t, nr))
        assert r.status_code == 200 and r.headers["content-type"] == "audio/mpeg"
    assert len(google.cereri) == 1


@pytest.mark.asyncio
async def test_p2_numai_cine_asculta(tmp_path, monkeypatch, caplog) -> None:
    caplog.set_level(logging.INFO)
    voce = _voce()
    ctx, t = await _rand_vine()
    google, redis = GoogleFals(), RedisFals()
    _google_si_redis(monkeypatch, google, redis)
    s = setari_vocii(tmp_path)
    # fără semn: nimic la Google, un rând „sarit”
    await _nota_scrisa(s, t, NOTA, str(ctx["principal"].user_id))
    await voce.asteapta_pregatirile()
    assert google.cereri == []
    assert "practice_voce_pregatita rol=profesor rezultat=sarit" in _jurnal(caplog)
    # nota goală (devine „lipsa”), cu omul: nicio pregătire
    _, t2 = await _rand_vine()
    _semn(redis, ctx["principal"].user_id)
    await _nota_scrisa(s, t2, "", str(ctx["principal"].user_id))
    assert (await _recitit(t2.id)).evaluare_stare == "lipsa"
    assert len(voce._PREGATIRI) == 0
    await voce.asteapta_pregatirile()
    assert google.cereri == []
    # vocea oprită: None, fără redis, fără jurnal
    caplog.clear()
    oprita = setari_vocii(tmp_path, tts_enabled=False)
    assert voce.pregateste_vocea_notei(oprita, "om", NOTA, redis=redis) is None
    assert google.cereri == []
    assert "practice_voce_pregatita" not in _jurnal(caplog)


@pytest.mark.asyncio
@pytest.mark.parametrize("cum", ["500", "timp"])
async def test_p3_google_cade_la_pregatire(tmp_path, monkeypatch, caplog, cum) -> None:
    caplog.set_level(logging.INFO)
    voce = _voce()
    ctx, t = await _rand_vine()
    google = (
        GoogleFals(cod=500) if cum == "500" else GoogleFals(exceptie=httpx.ReadTimeout("timp"))
    )
    redis = RedisFals()
    _google_si_redis(monkeypatch, google, redis)
    _semn(redis, ctx["principal"].user_id)
    s = setari_vocii(tmp_path)
    await _nota_scrisa(s, t, NOTA, str(ctx["principal"].user_id))
    await voce.asteapta_pregatirile()
    assert (await _recitit(t.id)).evaluare_stare == "gata"
    assert len(google.cereri) == 1
    dosar = tmp_path / "tts"
    assert not (dosar.exists() and list(dosar.glob("*.mp3")))
    assert await voce.litere_folosite(redis, str(ctx["principal"].user_id)) == {
        "zi": 0,
        "luna": 0,
        "om": 0,
    }
    assert "practice_voce_pregatita rol=profesor voce=Charon" in _jurnal(caplog)
    assert f"rezultat=indisponibil:{cum}" in _jurnal(caplog)
    google.cod, google.exceptie = 200, None
    nr = _nr_profesor(voce, s, NOTA)
    async with client_vocii(ctx["principal"], s, redis=redis, google=google) as c:
        assert (await c.get(url(t, nr))).status_code == 200
    assert len(google.cereri) == 2


@pytest.mark.asyncio
async def test_p4_limitele(tmp_path, monkeypatch, caplog) -> None:
    caplog.set_level(logging.INFO)
    voce = _voce()
    ctx, t = await _rand_vine()
    google, redis = GoogleFals(), RedisFals()
    _google_si_redis(monkeypatch, google, redis)
    _semn(redis, ctx["principal"].user_id)
    s = setari_vocii(tmp_path, tts_litere_pe_om_pe_zi=10)
    await _nota_scrisa(s, t, NOTA, str(ctx["principal"].user_id))
    await voce.asteapta_pregatirile()
    assert google.cereri == []
    assert "practice_voce_pregatita rol=profesor" in _jurnal(caplog)
    assert "rezultat=limita" in _jurnal(caplog)
    rand = await _recitit(t.id)
    assert rand.evaluare_stare == "gata" and rand.text_evaluator == NOTA


@pytest.mark.asyncio
async def test_p5_paza_fara_nota_fara_pregatire(tmp_path, monkeypatch) -> None:
    voce = _voce()
    ctx, t = await _rand_vine()
    google, redis = GoogleFals(), RedisFals()
    _google_si_redis(monkeypatch, google, redis)
    _semn(redis, ctx["principal"].user_id)
    s = setari_vocii(tmp_path)
    await _nota_scrisa(s, t, "", None)
    assert (await _recitit(t.id)).evaluare_stare == "lipsa"
    _, t2 = await _rand_vine()
    await _nota_scrisa(s, t2, NOTA, None)
    assert (await _recitit(t2.id)).evaluare_stare == "gata"
    assert len(getattr(voce, "_PREGATIRI", set())) == 0
    await asyncio.sleep(0.05)
    assert google.cereri == []


@pytest.mark.asyncio
async def test_p6_aceleasi_contoare(tmp_path, monkeypatch) -> None:
    voce = _voce()
    ctx, t = await _rand_vine()
    google, redis = GoogleFals(), RedisFals()
    _google_si_redis(monkeypatch, google, redis)
    _semn(redis, ctx["principal"].user_id)
    s = setari_vocii(tmp_path)
    await _nota_scrisa(s, t, NOTA, str(ctx["principal"].user_id))
    await voce.asteapta_pregatirile()
    zi, _ = voce._zi_si_luna()
    cheie = f"codrut:voce:litere:om:{ctx['principal'].user_id}:{zi}"
    assert int(redis.valori.get(cheie, "0")) == len(voce.curata(NOTA))


class RedisSemnStricat(RedisFals):
    async def set(self, cheie, valoare, *, nx=False, ex=None):
        if cheie.startswith("codrut:voce:asculta:"):
            from redis.exceptions import ConnectionError as RedisConnectionError

            raise RedisConnectionError("semnul nu se poate scrie")
        return await super().set(cheie, valoare, nx=nx, ex=ex)


@pytest.mark.asyncio
async def test_p7_ruta_pune_semnul(tmp_path) -> None:
    ctx, t = await context_cu_replica()
    google, redis = GoogleFals(), RedisFals()
    s = setari_vocii(tmp_path)
    async with client_vocii(ctx["principal"], s, redis=redis, google=google) as c:
        assert (await c.get(url(t, 0))).status_code == 200
    assert redis.valori.get(f"codrut:voce:asculta:{ctx['principal'].user_id}") == "1"
    stricat = RedisSemnStricat()
    async with client_vocii(ctx["principal"], s, redis=stricat, google=google) as c:
        assert (await c.get(url(t, 1))).status_code == 200


@pytest.mark.asyncio
async def test_p8_locul_din_serviciu(tmp_path, monkeypatch) -> None:
    from test_nota_in_fundal import _nota, _replica, _sedinta, doarme

    voce = _voce()
    from codrut.modules.practice.service import asteapta_notele

    google, redis = GoogleFals(), RedisFals()
    _google_si_redis(monkeypatch, google, redis)
    async with _sedinta(
        doarme(0.1), tts_enabled=True, tts_cache_dir=str(tmp_path / "tts")
    ) as d:
        _semn(redis, d["ctx"]["principal"].user_id)
        await _replica(d)
        await asteapta_notele()
        await voce.asteapta_pregatirile()
        assert len(google.cereri) == 1
        corp = google.corpuri()[0]
        assert corp["voice"]["name"] == CHARON
        assert corp["input"]["text"] == voce.curata(_nota())
        zi, _ = voce._zi_si_luna()
        om = f"codrut:voce:litere:om:{d['ctx']['principal'].user_id}:{zi}"
        assert int(redis.valori.get(om, "0")) == len(voce.curata(_nota()))


@pytest.mark.asyncio
async def test_p9_jurnalul_fara_text(tmp_path, monkeypatch, caplog) -> None:
    caplog.set_level(logging.INFO)
    voce = _voce()
    ctx, t = await _rand_vine()
    google, redis = GoogleFals(), RedisFals()
    _google_si_redis(monkeypatch, google, redis)
    _semn(redis, ctx["principal"].user_id)
    s = setari_vocii(tmp_path)
    await _nota_scrisa(s, t, NOTA, str(ctx["principal"].user_id))
    await voce.asteapta_pregatirile()
    _, t2 = await _rand_vine()
    google.cod = 500
    await _nota_scrisa(setari_vocii(tmp_path / "doi"), t2, NOTA, str(ctx["principal"].user_id))
    await voce.asteapta_pregatirile()
    jurnal = _jurnal(caplog)
    assert jurnal.count("practice_voce_pregatita rol=profesor") == 2
    curat = voce.curata(NOTA)
    assert curat not in jurnal
    for i in range(0, len(curat) - 20, 5):
        assert curat[i : i + 20] not in jurnal
    assert "Bearer" not in jurnal and TOKEN not in jurnal
    assert str(ctx["principal"].user_id) not in jurnal


# ---- l: lacătul și discul ----


@pytest.mark.asyncio
async def test_l1_lacatul_atomic(tmp_path) -> None:
    voce = _voce()
    s = setari_vocii(tmp_path)
    redis = RedisFals()
    google = GoogleFals()
    clientul = voce.ClientulVocii(
        s, client=httpx.AsyncClient(transport=httpx.MockTransport(google)), token=TOKEN
    )
    await voce.ServiciulVocii(s, redis, clientul).fisier_audio("om-l1", CHARON, "Text unu.")
    assert getattr(redis, "evaluari", 0) == 1
    assert not [k for k in redis.valori if k.startswith("codrut:voce:lacat:")]

    async def schimba_lacatul(request):
        for k in list(redis.valori):
            if k.startswith("codrut:voce:lacat:"):
                redis.valori[k] = "al-altcuiva"
        return await google(request)

    clientul2 = voce.ClientulVocii(
        s, client=httpx.AsyncClient(transport=httpx.MockTransport(schimba_lacatul)), token=TOKEN
    )
    await voce.ServiciulVocii(s, redis, clientul2).fisier_audio("om-l1", CHARON, "Text doi.")
    lacate = {k: v for k, v in redis.valori.items() if k.startswith("codrut:voce:lacat:")}
    assert list(lacate.values()) == ["al-altcuiva"]


@pytest.mark.asyncio
async def test_l2_discul_da_503(tmp_path) -> None:
    voce = _voce()
    ctx, t = await context_cu_replica()
    fisier = tmp_path / "nu-e-dosar"
    fisier.write_text("x")
    google, redis = GoogleFals(), RedisFals()
    s = setari_vocii(tmp_path, tts_cache_dir=str(fisier))
    async with client_vocii(ctx["principal"], s, redis=redis, google=google) as c:
        assert (await c.get(url(t, 2))).status_code == 503
    assert not list(tmp_path.rglob("*.tmp"))
    assert await voce.litere_folosite(redis, str(ctx["principal"].user_id)) == {
        "zi": 0,
        "luna": 0,
        "om": 0,
    }
