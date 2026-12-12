"""Conversația cu voce, partea A — plicul 278-A: rutele vocii și lista `voce` din răspunsuri.

Google e FALS peste tot (`httpx.MockTransport` care numără cererile), redis e fals (în memorie),
sunetul se păstrează în `tmp_path`. Niciun test nu construiește cheile adevărate. Texte inventate.
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import os
import time
import uuid
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from codrut.api.dependencies import current_principal, db_session
from codrut.core.config import Settings, get_settings
from codrut.core.database import SessionLocal
from codrut.main import create_app
from codrut.modules.practice.models import (
    PracticeDailyReply,
    PracticeSession,
    PracticeTurn,
    SessionKind,
    SessionState,
    TurnRole,
)
from test_replica_zilei_profesor import ACUM, al_doilea_om, proiect_legat, trimite

ADRESA = "https://eu-texttospeech.googleapis.com/v1/text:synthesize"
SCENA = (
    "Situația: ești șeful echipei, iar Elena a întârziat cu raportul.\n"
    "Obiectivul tău: să ceri un termen clar, fără reproșuri."
)
REPLICA = "Știu, știu… am avut mult de lucru săptămâna asta."
TEXT_ACTOR = SCENA + "\n\nElena: „" + REPLICA + "”"
TEXT_EVALUATOR = "Ai cerut clar un termen.\n\n[🏆 Scor: 9/10]"
OCTETI = b"ID3-fals"
TOKEN = "token-fals-278"  # noqa: S105 — inventat, nu e o cheie


class RedisFals:
    """Numai ce folosește vocea: get, set (nx, ex), incrby, expire, delete."""

    def __init__(self, cade: bool = False) -> None:
        self.valori: dict[str, str] = {}
        self.cade = cade

    def _poate(self) -> None:
        if self.cade:
            from redis.exceptions import ConnectionError as RedisConnectionError

            raise RedisConnectionError("redis fals căzut")

    async def get(self, cheie):
        self._poate()
        return self.valori.get(cheie)

    async def set(self, cheie, valoare, *, nx=False, ex=None):
        self._poate()
        if nx and cheie in self.valori:
            return None
        self.valori[cheie] = str(valoare)
        return True

    async def incrby(self, cheie, n):
        self._poate()
        self.valori[cheie] = str(int(self.valori.get(cheie, "0")) + int(n))
        return int(self.valori[cheie])

    async def expire(self, cheie, secunde):
        self._poate()
        return True

    async def delete(self, *chei):
        self._poate()
        for c in chei:
            self.valori.pop(c, None)
        return len(chei)

    async def eval(self, script, numkeys, *chei_si_argumente):
        self._poate()
        self.evaluari = getattr(self, "evaluari", 0) + 1
        cheie, valoare = chei_si_argumente[0], chei_si_argumente[1]
        if self.valori.get(cheie) == str(valoare):
            self.valori.pop(cheie, None)
            return 1
        return 0


class GoogleFals:
    def __init__(self, cod: int = 200, exceptie: Exception | None = None, intarziere: float = 0.0):
        self.cereri: list[httpx.Request] = []
        self.cod = cod
        self.exceptie = exceptie
        self.intarziere = intarziere

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        self.cereri.append(request)
        if self.intarziere:
            await asyncio.sleep(self.intarziere)
        if self.exceptie is not None:
            raise self.exceptie
        if self.cod != 200:
            return httpx.Response(self.cod, json={"error": {"message": "secret de nespus"}})
        return httpx.Response(200, json={"audioContent": base64.b64encode(OCTETI).decode()})

    def corpuri(self) -> list[dict]:
        return [json.loads(r.content) for r in self.cereri]


def setari_vocii(tmp_path, **kw) -> Settings:
    baza = dict(
        generation_provider="local",
        tts_enabled=True,
        tts_cache_dir=str(tmp_path / "tts"),
        replica_zilei_raspuns_in_fundal=False,
    )
    baza.update(kw)
    return Settings(**baza)


@pytest.fixture
def aprinde(monkeypatch):
    """Rutele vechi citesc `get_settings()` direct (CI-278AC-3): vocea se aprinde din mediu."""

    def _aprinde(da: bool = True) -> None:
        monkeypatch.setenv("CODRUT_TTS_ENABLED", "true" if da else "false")
        get_settings.cache_clear()

    return _aprinde


def client_vocii(principal, settings, *, redis=None, google=None):
    from codrut.modules.practice import voce, voce_router

    app = create_app()

    async def baza():
        async with SessionLocal() as s:
            yield s

    app.dependency_overrides[db_session] = baza
    if principal is not None:
        app.dependency_overrides[current_principal] = lambda: principal
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[voce_router.redis_vocii] = lambda: (
        redis if redis is not None else RedisFals()
    )
    if google is not None:
        app.dependency_overrides[voce_router.clientul_vocii] = lambda: voce.ClientulVocii(
            settings, client=httpx.AsyncClient(transport=httpx.MockTransport(google)), token=TOKEN
        )
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def sesiune_cu_replica(
    session,
    ctx,
    *,
    profil=None,
    text_actor=TEXT_ACTOR,
    text_evaluator=TEXT_EVALUATOR,
    stare="gata",
    text=None,
) -> PracticeTurn:
    s = PracticeSession(
        program_settings_id=ctx["program_settings"].id,
        participant_profile_id=(profil or ctx["profile"]).id,
        pack_id=ctx["pack"].id,
        kind=SessionKind.roleplay,
        state=SessionState.open,
        started_at=datetime.now(UTC),
    )
    session.add(s)
    await session.flush()
    t = PracticeTurn(
        session_id=s.id,
        ordinal=1,
        role=TurnRole.actor,
        text=text if text is not None else f"{text_actor}\n\n***\n\n{text_evaluator or ''}",
        text_actor=text_actor,
        text_evaluator=text_evaluator,
        evaluare_stare=stare,
        expires_at=datetime.now(UTC) + timedelta(days=30),
    )
    session.add(t)
    await session.flush()
    return t


async def context_cu_replica(**kw) -> tuple[dict, PracticeTurn]:
    async with SessionLocal() as session:
        ctx = await proiect_legat(session)
        t = await sesiune_cu_replica(session, ctx, **kw)
        await session.commit()
    return ctx, t


async def replica_zilei(ctx, principal=None, profil=None, acum=ACUM) -> PracticeDailyReply:
    async with SessionLocal() as session:
        await trimite(session, ctx, principal=principal, acum=acum)
        rand = (
            await session.execute(
                select(PracticeDailyReply).where(
                    PracticeDailyReply.participant_profile_id == (profil or ctx["profile"]).id
                )
            )
        ).scalar_one()
        await session.commit()
    return rand


def url(t, nr, sursa="replica") -> str:
    return f"/api/practice/voce/{sursa}/{t if isinstance(t, (str, uuid.UUID)) else t.id}/{nr}"


@pytest.mark.asyncio
async def test_r1_fara_cont_401() -> None:
    app = create_app()

    async def fara_baza():
        yield None

    app.dependency_overrides[db_session] = fara_baza
    google = GoogleFals()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        assert (await c.get(url(uuid.uuid4(), 0))).status_code == 401
        assert (await c.get("/api/practice/voce")).status_code == 401
    assert google.cereri == []


@pytest.mark.asyncio
async def test_r2_a_altcuiva_404(tmp_path) -> None:
    async with SessionLocal() as session:
        ctx = await proiect_legat(session)
        profil2, om2 = await al_doilea_om(session, ctx)
        t2 = await sesiune_cu_replica(session, ctx, profil=profil2)
        await session.commit()
    rz2 = await replica_zilei(ctx, principal=om2, profil=profil2)
    google = GoogleFals()
    async with client_vocii(ctx["principal"], setari_vocii(tmp_path), google=google) as c:
        assert (await c.get(url(t2, 0))).status_code == 404
        assert (await c.get(url(rz2.id, 0, "replica-zilei"))).status_code == 404
        assert (await c.get(url(uuid.uuid4(), 0))).status_code == 404
    assert google.cereri == []


@pytest.mark.asyncio
async def test_r3_vocea_oprita(tmp_path, aprinde) -> None:
    aprinde(False)
    ctx, t = await context_cu_replica()
    google = GoogleFals()
    s = setari_vocii(tmp_path, tts_enabled=False)
    async with client_vocii(ctx["principal"], s, google=google) as c:
        assert (await c.get(url(t, 0))).status_code == 404
        assert (await c.get("/api/practice/voce")).json() == {"activa": False}
        istoric = (await c.get(f"/api/practice/sessions/{t.session_id}")).json()
        assert istoric["turns"][0]["voce"] == []
    assert google.cereri == []


@pytest.mark.asyncio
async def test_r4_cap_coada_cele_trei_bucati(tmp_path) -> None:
    from codrut.modules.practice.voce import curata

    ctx, t = await context_cu_replica()
    google = GoogleFals()
    async with client_vocii(ctx["principal"], setari_vocii(tmp_path), google=google) as c:
        for nr in range(3):
            r = await c.get(url(t, nr) + ("?text=altceva" if nr == 1 else ""))
            assert r.status_code == 200, nr
            assert r.headers["content-type"] == "audio/mpeg"
            assert r.content == OCTETI
        assert (await c.get(url(t, 3))).status_code == 404
    assert [str(r.url) for r in google.cereri] == [ADRESA] * 3
    corpuri = google.corpuri()
    assert [(x["voice"]["name"], x["input"]["text"]) for x in corpuri] == [
        ("ro-RO-Chirp3-HD-Charon", SCENA),
        ("ro-RO-Chirp3-HD-Aoede", REPLICA),
        ("ro-RO-Chirp3-HD-Charon", curata(TEXT_EVALUATOR)),
    ]
    assert curata(TEXT_EVALUATOR) == "Ai cerut clar un termen."
    for x in corpuri:
        assert x == {
            "input": {"text": x["input"]["text"]},
            "voice": {"languageCode": "ro-RO", "name": x["voice"]["name"]},
            "audioConfig": {"audioEncoding": "MP3"},
        }
    assert all(r.headers["authorization"] == f"Bearer {TOKEN}" for r in google.cereri)


@pytest.mark.asyncio
async def test_r5_nume_din_afara_listei(tmp_path, aprinde) -> None:
    aprinde()
    ctx, t = await context_cu_replica(
        text_actor="Tudor Crețu: „Nu știu.”",
        text_evaluator=None,
        stare=None,
        text="Tudor Crețu: „Nu știu.”",
    )
    async with SessionLocal() as session:
        t2 = await sesiune_cu_replica(
            session, ctx, text_actor="Elena Marin: „Bine.”", text_evaluator=None, stare=None
        )
        await session.commit()
    rz = await replica_zilei(ctx)
    google = GoogleFals()
    async with client_vocii(ctx["principal"], setari_vocii(tmp_path), google=google) as c:
        istoric = (await c.get(f"/api/practice/sessions/{t.session_id}")).json()
        assert istoric["turns"][0]["voce"] == []
        assert (await c.get(url(t, 0))).status_code == 404
        assert (await c.get(url(rz.id, 1, "replica-zilei"))).status_code == 404
        assert google.cereri == []
        assert (await c.get(url(t2, 0))).status_code == 200
    assert google.corpuri()[0]["voice"]["name"] == "ro-RO-Chirp3-HD-Aoede"


@pytest.mark.asyncio
@pytest.mark.parametrize("stare", ["vine", "lipsa"])
async def test_r6_nota_care_nu_e_gata(tmp_path, aprinde, stare) -> None:
    aprinde()
    ctx, t = await context_cu_replica(stare=stare)
    google = GoogleFals()
    async with client_vocii(ctx["principal"], setari_vocii(tmp_path), google=google) as c:
        istoric = (await c.get(f"/api/practice/sessions/{t.session_id}")).json()
        assert istoric["turns"][0]["voce"] == ["scena", "personaj"]
        assert (await c.get(url(t, 2))).status_code == 404
    assert google.cereri == []


@pytest.mark.asyncio
async def test_r6b_replica_zilei_in_lucru(tmp_path, aprinde) -> None:
    aprinde()
    ctx, _ = await context_cu_replica()
    rz = await replica_zilei(ctx)
    async with SessionLocal() as session:
        rand = await session.get(PracticeDailyReply, rz.id)
        rand.teacher_text = ""  # răspunsul profesorului e încă în lucru (plicul 267)
        await session.commit()
    google = GoogleFals()
    async with client_vocii(ctx["principal"], setari_vocii(tmp_path), google=google) as c:
        assert (await c.get(url(rz.id, 0, "replica-zilei"))).status_code == 404
    assert google.cereri == []


@pytest.mark.asyncio
async def test_r7_pastrarea_range_si_cererile_deodata(tmp_path) -> None:
    from codrut.modules.practice import voce

    ctx, t = await context_cu_replica()
    google = GoogleFals(intarziere=0.2)
    redis = RedisFals()
    s = setari_vocii(tmp_path)
    async with client_vocii(ctx["principal"], s, redis=redis, google=google) as c:
        a, b = await asyncio.gather(c.get(url(t, 2)), c.get(url(t, 2)))
        assert (a.status_code, b.status_code) == (200, 200)
        assert len(google.cereri) == 1
        litere = await voce.litere_folosite(redis)
        r = await c.get(url(t, 2))
        assert r.status_code == 200 and len(google.cereri) == 1
        assert await voce.litere_folosite(redis) == litere
        r = await c.get(url(t, 2), headers={"Range": "bytes=0-1"})
        assert r.status_code == 206 and r.headers["content-range"].startswith("bytes 0-1/")
        assert r.content == OCTETI[:2]
    async with SessionLocal() as session:
        rand = await session.get(PracticeTurn, t.id)
        rand.text_evaluator = "Altă notă, schimbată."
        await session.commit()
    async with client_vocii(ctx["principal"], s, redis=redis, google=google) as c:
        assert (await c.get(url(t, 2))).status_code == 200
    assert len(google.cereri) == 2


@pytest.mark.asyncio
async def test_r8_limitele(tmp_path) -> None:
    ctx, t = await context_cu_replica()
    google = GoogleFals()
    nota = "Ai cerut clar un termen."
    # pe om: încape o singură notă pe zi
    s = setari_vocii(tmp_path, tts_litere_pe_om_pe_zi=len(nota) + 5)
    async with client_vocii(ctx["principal"], s, google=google) as c:
        assert (await c.get(url(t, 2))).status_code == 200
        assert (await c.get(url(t, 0))).status_code == 429
        assert len(google.cereri) == 1
        # sunetul deja păstrat trece și peste limită
        assert (await c.get(url(t, 2))).status_code == 200
        assert len(google.cereri) == 1
    # pe tot serverul
    s2 = setari_vocii(tmp_path / "doi", tts_litere_pe_zi_total=10)
    async with client_vocii(ctx["principal"], s2, google=google) as c:
        assert (await c.get(url(t, 2))).status_code == 429
    assert len(google.cereri) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "google",
    [GoogleFals(cod=500), GoogleFals(exceptie=httpx.ReadTimeout("timp"))],
    ids=["500", "timp"],
)
async def test_r9_google_cade(tmp_path, google) -> None:
    from codrut.modules.practice import voce

    google.cereri.clear()
    ctx, t = await context_cu_replica()
    redis = RedisFals()
    s = setari_vocii(tmp_path)
    async with client_vocii(ctx["principal"], s, redis=redis, google=google) as c:
        assert (await c.get(url(t, 2))).status_code == 503
    assert len(google.cereri) == 1
    assert not list((tmp_path / "tts").glob("*.mp3")) if (tmp_path / "tts").exists() else True
    assert await voce.litere_folosite(redis) == {"zi": 0, "luna": 0, "om": 0}


@pytest.mark.asyncio
async def test_r10_jurnalul_si_cheia(tmp_path, caplog) -> None:
    ctx, t = await context_cu_replica()
    google = GoogleFals()
    caplog.set_level(logging.DEBUG)
    async with client_vocii(ctx["principal"], setari_vocii(tmp_path), google=google) as c:
        raspunsuri = [await c.get(url(t, nr)) for nr in range(3)]
    jurnal = caplog.text
    assert "practice_voce" in jurnal
    for bucata in (SCENA, REPLICA, "Ai cerut clar un termen."):
        for i in range(0, max(1, len(bucata) - 20), 7):
            assert bucata[i : i + 20] not in jurnal
    assert "Bearer" not in jurnal and TOKEN not in jurnal
    assert str(ctx["principal"].user_id) not in jurnal and ctx["principal"].email not in jurnal
    for r in raspunsuri:
        assert all(TOKEN not in v for v in r.headers.values())


@pytest.mark.asyncio
async def test_r11_curatenia_discului(tmp_path) -> None:
    ctx, t = await context_cu_replica()
    s = setari_vocii(tmp_path, tts_cache_ore=1, tts_cache_max_mb=10)
    dosar = tmp_path / "tts"
    dosar.mkdir()
    vechi = dosar / ("a" * 64 + ".mp3")
    vechi.write_bytes(b"vechi")
    doua_ore = time.time() - 2 * 3600
    os.utime(vechi, (doua_ore, doua_ore))
    mari = []
    for i in range(3):
        f = dosar / (f"{i}" * 64 + ".mp3")
        f.write_bytes(b"\0" * (4 * 1024 * 1024))
        acum = time.time() - 600 + i * 60
        os.utime(f, (acum, acum))
        mari.append(f)
    google = GoogleFals()
    async with client_vocii(ctx["principal"], s, google=google) as c:
        assert (await c.get(url(t, 2))).status_code == 200
    assert not vechi.exists()
    # 12 MB > 10 MB: pleacă întâi cel mai vechi
    assert not mari[0].exists() and mari[1].exists() and mari[2].exists()


@pytest.mark.asyncio
async def test_r12_text_prea_lung(tmp_path) -> None:
    ctx, t = await context_cu_replica()
    google = GoogleFals()
    async with client_vocii(
        ctx["principal"], setari_vocii(tmp_path, tts_max_litere=100), google=google
    ) as c:
        async with SessionLocal() as session:
            rand = await session.get(PracticeTurn, t.id)
            rand.text_evaluator = "a" * 101
            await session.commit()
        assert (await c.get(url(t, 2))).status_code == 404
    assert google.cereri == []


@pytest.mark.asyncio
async def test_r12b_prea_multi_octeti(tmp_path) -> None:
    ctx, t = await context_cu_replica(text_evaluator="ș" * 2990)
    google = GoogleFals()
    async with client_vocii(ctx["principal"], setari_vocii(tmp_path), google=google) as c:
        assert (await c.get(url(t, 2))).status_code == 404
    assert google.cereri == []


@pytest.mark.asyncio
async def test_r13_lista_voce_in_raspunsuri(tmp_path, aprinde) -> None:
    aprinde()
    ctx, t = await context_cu_replica()
    async with SessionLocal() as session:
        prima = await sesiune_cu_replica(
            session,
            ctx,
            text_actor=None,
            text_evaluator=None,
            stare=None,
            text="Bună! Sunt Cody, partenerul tău de exersare. Începem?",
        )
        await session.commit()
    rz = await replica_zilei(ctx, acum=datetime.now(UTC))  # ruta citește ziua de azi
    async with client_vocii(ctx["principal"], setari_vocii(tmp_path)) as c:
        istoric = (await c.get(f"/api/practice/sessions/{t.session_id}")).json()
        assert istoric["turns"][0]["voce"] == ["scena", "personaj", "profesor"]
        istoric = (await c.get(f"/api/practice/sessions/{prima.session_id}")).json()
        assert istoric["turns"][0]["voce"] == ["scena"]
        neincheiata = await c.get(
            f"/api/practice/projects/{ctx['project'].id}/conversatia-neincheiata"
        )
        if neincheiata.status_code == 200 and neincheiata.json():
            assert all("voce" in x for x in neincheiata.json()["turns"])
        zi = (await c.get(f"/api/practice/projects/{ctx['project'].id}/replica-zilei")).json()
        assert zi["azi"]["id"] == str(rz.id)
        assert zi["azi"]["voce"] == ["profesor"]


def test_r13b_fiecare_loc_cheama_ajutorul() -> None:
    """Toate locurile din router care construiesc replici trec prin `cu_vocea` (K0 c)."""
    import inspect

    from codrut.modules.practice import router

    sursa = inspect.getsource(router)
    assert sursa.count("PracticeTurnResponse.model_validate(") == 0
    assert sursa.count("PracticeDailyReplyResponse(**stare)") == 0
    assert sursa.count("cu_vocea(") >= 5 and sursa.count("cu_vocea_zilei(") == 2


@pytest.mark.asyncio
async def test_r14_fara_chei_503(tmp_path) -> None:
    ctx, t = await context_cu_replica()
    s = setari_vocii(tmp_path, vertex_credentials_path=str(tmp_path / "nu-exista.json"))
    async with client_vocii(ctx["principal"], s) as c:
        assert (await c.get(url(t, 2))).status_code == 503


@pytest.mark.asyncio
async def test_r15_lista_creste_numai_la_coada(tmp_path, aprinde) -> None:
    aprinde()
    ctx, t = await context_cu_replica(stare="vine", text_evaluator=None)
    google = GoogleFals()
    s = setari_vocii(tmp_path)
    async with client_vocii(ctx["principal"], s, google=google) as c:
        istoric = (await c.get(f"/api/practice/sessions/{t.session_id}")).json()
        assert istoric["turns"][0]["voce"] == ["scena", "personaj"]
        for nr in (0, 1):
            assert (await c.get(url(t, nr))).status_code == 200
    inainte = [x["input"]["text"] for x in google.corpuri()]
    async with SessionLocal() as session:
        rand = await session.get(PracticeTurn, t.id)
        rand.text_evaluator, rand.evaluare_stare = TEXT_EVALUATOR, "gata"
        await session.commit()
    s2 = setari_vocii(tmp_path / "doi")
    async with client_vocii(ctx["principal"], s2, google=google) as c:
        istoric = (await c.get(f"/api/practice/sessions/{t.session_id}")).json()
        assert istoric["turns"][0]["voce"] == ["scena", "personaj", "profesor"]
        for nr in (0, 1):
            assert (await c.get(url(t, nr))).status_code == 200
    assert [x["input"]["text"] for x in google.corpuri()][2:] == inainte


@pytest.mark.asyncio
async def test_r16_starea_vocii(tmp_path) -> None:
    ctx, _ = await context_cu_replica()
    google = GoogleFals()
    async with client_vocii(ctx["principal"], setari_vocii(tmp_path), google=google) as c:
        r = await c.get("/api/practice/voce")
        assert r.status_code == 200 and r.json() == {"activa": True}
    assert google.cereri == []


@pytest.mark.asyncio
async def test_r17_redis_cade_503(tmp_path) -> None:
    ctx, t = await context_cu_replica()
    google = GoogleFals()
    async with client_vocii(
        ctx["principal"], setari_vocii(tmp_path), redis=RedisFals(cade=True), google=google
    ) as c:
        assert (await c.get(url(t, 2))).status_code == 503
    assert google.cereri == []


@pytest.mark.asyncio
async def test_p3_forma_de_azi_cu_vocea_oprita(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("CODRUT_TTS_ENABLED", raising=False)
    get_settings.cache_clear()
    ctx, t = await context_cu_replica()
    app = create_app()

    async def baza():
        async with SessionLocal() as s:
            yield s

    app.dependency_overrides[db_session] = baza
    app.dependency_overrides[current_principal] = lambda: ctx["principal"]
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        r = (await c.get(f"/api/practice/sessions/{t.session_id}")).json()
    rand = r["turns"][0]
    for camp, valoare in (
        ("id", str(t.id)),
        ("session_id", str(t.session_id)),
        ("ordinal", 1),
        ("role", "actor"),
        ("text", t.text),
        ("evaluare_vine", False),
    ):
        assert rand[camp] == valoare, camp
    assert "created_at" in rand
