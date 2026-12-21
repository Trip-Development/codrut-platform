"""Textul care apare treptat, partea de server — plicul 312.

Răspunsul personajului vine pe bucăți numai la jocul de rol, numai cu comutatorul aprins și numai
direct de la motorul Google; altfel totul merge ca azi. Zero apeluri la modele: Vertex se încearcă
cu `httpx.MockTransport` și o cheie falsă, serviciul și ruta cu motoare prefăcute.
"""

from __future__ import annotations

import asyncio
import dataclasses
import json
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from unittest.mock import MagicMock

import httpx
import pytest

from codrut.contracts.generation import (
    GenerationError,
    GenerationMessage,
    GenerationPurpose,
    GenerationRequest,
)
from codrut.core.config import Settings, get_settings
from codrut.modules.practice import generation_provider as gp
from codrut.modules.practice.replica_omului import fara_regie
from codrut.modules.practice.service import _fara_despartitor

RADACINA = Path(__file__).resolve().parents[2]
OMUL = "Înțeleg ce spui și vreau să găsim împreună o variantă bună pentru amândoi, azi."
RANDURI = (
    "Bine, te ascult, dar spune-mi clar ce propui pentru săptămâna asta.\n",
    "Eu am înțeles că termenul rămâne vineri și nu se mai mută deloc.\n",
    "Dacă vrei altceva, spune acum, ca să pot vorbi și cu restul echipei.\n",
)
TEXT_PERSONAJ = "".join(RANDURI)


def _setari(**altele) -> Settings:
    return Settings(_env_file=None, generation_provider="local", **altele)


# ---- Vertex, cu transport prefăcut ----


def _cerere(scop=GenerationPurpose.actor) -> GenerationRequest:
    return GenerationRequest(
        messages=(GenerationMessage(role="user", text="Salut"),),
        system_instruction="Ești personajul.",
        purpose=scop,
        max_output_tokens=256,
        temperature=0.7,
        thinking_budget=0,
    )


def _sse(*bucati: dict) -> bytes:
    return "".join(f"data: {json.dumps(b)}\r\n\r\n" for b in bucati).encode()


def _bucata(text: str, final: str | None = None, usage: dict | None = None) -> dict:
    cand: dict = {"content": {"role": "model", "parts": [{"text": text}]}}
    if final:
        cand["finishReason"] = final
    b: dict = {"candidates": [cand]}
    if usage:
        b["usageMetadata"] = usage
    return b


_CLIENT_ADEVARAT = httpx.AsyncClient
USAGE = {"promptTokenCount": 120, "candidatesTokenCount": 40, "thoughtsTokenCount": 0}


class _Client:
    """Clientul httpx peste un transport prefăcut, cu semnul închiderii."""

    def __init__(self, handler) -> None:
        self.cereri: list[httpx.Request] = []

        def h(req: httpx.Request) -> httpx.Response:
            self.cereri.append(req)
            return handler(req, len(self.cereri))

        self.inner = _CLIENT_ADEVARAT(transport=httpx.MockTransport(h))
        self.inchis = False
        real_aclose = self.inner.aclose

        async def aclose() -> None:
            self.inchis = True
            await real_aclose()

        self.inner.aclose = aclose  # type: ignore[method-assign]


def _vertex(monkeypatch, handler, **setari):
    s = _setari(vertex_project_id="proiect-proba", vertex_region="europe-west4", **setari)
    cheie = MagicMock()
    cheie.valid = True
    cheie.token = "jeton-de-test"  # noqa: S105
    c = _Client(handler)
    monkeypatch.setattr(gp.httpx, "AsyncClient", lambda **_k: c.inner)
    pauze: list[float] = []

    async def sleep(x: float) -> None:
        pauze.append(x)

    monkeypatch.setattr(gp.asyncio, "sleep", sleep)
    return gp.VertexGenerationProvider(s, cheie), c, pauze, s


@pytest.mark.asyncio
async def test_1_vertex_flux_reusit(monkeypatch) -> None:
    corp = _sse(_bucata("Bună, "), _bucata("ce mai "), _bucata("faci?", "STOP", USAGE))
    furnizor, c, _p, s = _vertex(monkeypatch, lambda req, n: httpx.Response(200, content=corp))
    primite: list[str] = []
    rezultat = await furnizor.generate_stream(_cerere(), primite.append)
    assert primite == ["Bună, ", "ce mai ", "faci?"]
    assert rezultat.text == "Bună, ce mai faci?"
    assert rezultat.usage.prompt_tokens == 120 and rezultat.usage.output_tokens == 40
    assert rezultat.estimated_usd == gp.estimate_cost(rezultat.usage, s, model=rezultat.model)
    assert str(c.cereri[0].url).endswith(":streamGenerateContent?alt=sse")
    assert furnizor._build_url("m").endswith(":generateContent")
    assert c.inchis


@pytest.mark.asyncio
async def test_2_reincercari_numai_inainte_de_primul_octet(monkeypatch) -> None:
    corp = _sse(_bucata("Gata.", "STOP", USAGE))
    coduri = {1: 429, 2: 503}
    furnizor, c, pauze, _s = _vertex(
        monkeypatch, lambda req, n: httpx.Response(coduri.get(n, 200), content=corp)
    )
    assert (await furnizor.generate_stream(_cerere(), lambda _d: None)).text == "Gata."
    assert len(c.cereri) == 3 and pauze == [2.0, 5.0] and c.inchis

    furnizor, c, _p, _s = _vertex(monkeypatch, lambda req, n: httpx.Response(429))
    with pytest.raises(GenerationError) as e:
        await furnizor.generate_stream(_cerere(), lambda _d: None)
    assert e.value.code == "vertex_rate_limited" and len(c.cereri) == 3 and c.inchis

    def retea(req, n):
        raise httpx.ConnectError("nu")

    furnizor, c, _p, _s = _vertex(monkeypatch, retea)
    with pytest.raises(GenerationError) as e:
        await furnizor.generate_stream(_cerere(), lambda _d: None)
    assert e.value.code == "vertex_network_error" and c.inchis


@pytest.mark.asyncio
async def test_3_flux_intrerupt_stricat_sau_oprit(monkeypatch) -> None:
    cazuri = (
        (_sse(_bucata("Bună, "), _bucata("ce")), "vertex_stream_intrerupt"),
        (_sse(_bucata("Bună", "SAFETY", USAGE)), "vertex_finish_reason_error"),
        (b"data: {stricat\r\n\r\n", "vertex_stream_intrerupt"),
        (b"data: {}\r\n\r\n", "vertex_no_candidates"),
    )
    for corp, cod in cazuri:
        furnizor, c, pauze, _s = _vertex(
            monkeypatch, lambda req, n, b=corp: httpx.Response(200, content=b)
        )
        with pytest.raises(GenerationError) as e:
            await furnizor.generate_stream(_cerere(), lambda _d: None)
        assert e.value.code == cod
        assert len(c.cereri) == 1 and pauze == [] and c.inchis

    # CI-312-4: un flux care depășește limita → întrerupt, clientul închis
    class Lent(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield _sse(_bucata("Bună, "))
            await asyncio.Event().wait()

    furnizor, c, _p, _s = _vertex(monkeypatch, lambda req, n: httpx.Response(200, stream=Lent()))
    monkeypatch.setattr(furnizor.settings, "vertex_timeout_seconds", 5)
    real_timeout = asyncio.timeout
    monkeypatch.setattr(gp.asyncio, "timeout", lambda _s: real_timeout(0.2))
    with pytest.raises(GenerationError) as e:
        await furnizor.generate_stream(_cerere(), lambda _d: None)
    assert e.value.code == "vertex_stream_intrerupt" and c.inchis

    # CI-312-5: un cod ≠ 200/429/503 înainte de primul octet → vertex_http_error, fără reîncercare
    furnizor, c, _p, _s = _vertex(monkeypatch, lambda req, n: httpx.Response(400))
    with pytest.raises(GenerationError) as e:
        await furnizor.generate_stream(_cerere(), lambda _d: None)
    assert e.value.code == "vertex_http_error" and len(c.cereri) == 1


# ---- filtrul ----


def _prin_filtru(bucati):
    from codrut.modules.practice.text_treptat import BucatiSigure

    f = BucatiSigure()
    return "".join(f.adauga(b) for b in bucati), f


def test_4_filtrul_bucatilor() -> None:
    from codrut.modules.practice.text_treptat import BucatiSigure

    # (a) regia nu iese
    iesit, _ = _prin_filtru(["*Revine în rol:*\n", RANDURI[0]])
    assert "Revine" not in iesit and iesit == RANDURI[0]
    # (b) nimic după ***
    iesit, f = _prin_filtru(
        [RANDURI[0], "\n***\n", "Nota: 7/10, foarte bine argumentat de data asta.\n"]
    )
    assert "Nota" not in iesit and f.oprit
    # (c) un rând început iese abia peste 40 de caractere
    f = BucatiSigure()
    assert f.adauga("x" * 30) == ""
    assert f.adauga("y" * 11) == "x" * 30 + "y" * 11
    assert f.adauga(" și restul") == " și restul"
    # (d) ce iese e începutul textului final, pe 6 exemple fixe
    exemple = [
        TEXT_PERSONAJ,
        "*Revine în rol:*\n" + TEXT_PERSONAJ,
        RANDURI[0] + "***\n" + "Nota profesorului, care nu trebuie să apară deloc pe ecran.\n",
        "Scurt.\n" + RANDURI[1],
        RANDURI[2] + "*Iese din rol:*\n" + RANDURI[0],
        TEXT_PERSONAJ + "Un rând final fără sfârșit de rând, dar destul de lung ca să iasă",
    ]
    for text in exemple:
        bucati = [text[i : i + 7] for i in range(0, len(text), 7)]
        iesit, _ = _prin_filtru(bucati)
        final = _fara_despartitor(fara_regie(text.split("\n***\n")[0] if "***" in text else text))
        assert final.startswith(_fara_despartitor(fara_regie(iesit))), text


# ---- serviciul ----


class Motor:
    """Motor prefăcut: actorul răspunde cu cele trei rânduri lungi (CI-312-3)."""

    def __init__(self, settings, *, pica_dupa: int | None = None, cod_http: int | None = None):
        self._local = gp.LocalGenerationProvider(settings)
        self.pica_dupa = pica_dupa
        self.cod_http = cod_http
        self.apeluri_flux = 0
        self.apeluri_generate = 0

    async def _rezultat(self, cerere):
        r = await self._local.generate(cerere)
        if cerere.purpose == GenerationPurpose.actor:
            r = dataclasses.replace(r, text=TEXT_PERSONAJ)
        return r

    async def generate(self, cerere):
        self.apeluri_generate += 1
        return await self._rezultat(cerere)

    async def generate_stream(self, cerere, la_delta):
        self.apeluri_flux += 1
        if self.cod_http is not None:
            raise GenerationError("refuzat", code="vertex_http_error", http_status=self.cod_http)
        for i, rand in enumerate(RANDURI):
            if self.pica_dupa is not None and i == self.pica_dupa:
                raise GenerationError("rupt", code="vertex_stream_intrerupt")
            await la_delta(rand)
        return await self._rezultat(cerere)


class FaraFlux:
    """Un înveliș fără `generate_stream`, ca `CursaMotoare`."""

    def __init__(self, motor) -> None:
        self._m = motor

    async def generate(self, cerere):
        return await self._m.generate(cerere)


@asynccontextmanager
async def _sedinta(motor_fabrica, kind=None, **setari):
    from redis.asyncio import Redis

    from codrut.core.database import SessionLocal
    from codrut.modules.practice.models import SessionKind
    from codrut.modules.practice.service import PracticeSessionService, asteapta_notele
    from test_practice_session_flow import create_test_context

    settings = _setari(**setari)
    motor = motor_fabrica(settings)
    async with SessionLocal() as s:
        ctx = await create_test_context(s)
        ctx["program_settings"].quiz_enabled = True
        await s.flush()
        redis = Redis.from_url(settings.redis_url, decode_responses=True)
        svc = PracticeSessionService(
            session=s, redis=redis, generation_provider=motor, settings=settings
        )
        sed, _ = await svc.start_session(
            principal=ctx["principal"],
            project_id=ctx["project"].id,
            kind=kind or SessionKind.roleplay,
        )
        await svc.add_participant_turn(
            principal=ctx["principal"], session_id=sed.id, text="Da, hai."
        )
        try:
            yield {"svc": svc, "ctx": ctx, "sed": sed, "motor": motor}
        finally:
            await asteapta_notele()
            await s.rollback()
            await redis.aclose()


async def _replica(d, text=OMUL, la_bucata=None):
    return await d["svc"].add_participant_turn(
        principal=d["ctx"]["principal"], session_id=d["sed"].id, text=text, la_bucata=la_bucata
    )


def _colector():
    primite: list[str] = []

    async def la_bucata(t: str) -> None:
        primite.append(t)

    return primite, la_bucata


def _forma(t) -> tuple:
    return (t.text, t.text_actor, t.cost_usd, t.ordinal)


@pytest.mark.asyncio
async def test_5_serviciul(caplog) -> None:
    from codrut.modules.practice.models import SessionKind

    caplog.set_level(logging.INFO, logger="codrut.modules.practice.service")
    # (a) oprit → fluxul nu e chemat
    async with _sedinta(Motor, practice_text_treptat_enabled=False) as d:
        primite, la_bucata = _colector()
        a = await _replica(d, la_bucata=la_bucata)
        assert d["motor"].apeluri_flux == 0 and primite == []
    # (b) aprins → bucăți, aceeași replică salvată
    async with _sedinta(Motor, practice_text_treptat_enabled=True) as d:
        primite, la_bucata = _colector()
        b = await _replica(d, la_bucata=la_bucata)
        assert len(primite) >= 2 and d["motor"].apeluri_flux == 1
        assert _forma(b) == _forma(a)
    # (c) furnizor fără flux → 0 bucăți, același rezultat
    async with _sedinta(lambda s: FaraFlux(Motor(s)), practice_text_treptat_enabled=True) as d:
        primite, la_bucata = _colector()
        c = await _replica(d, la_bucata=la_bucata)
        assert primite == [] and _forma(c) == _forma(a)
    # (d) /feedback la două apeluri → 0 bucăți
    async with _sedinta(Motor, practice_text_treptat_enabled=True, practice_two_calls=True) as d:
        primite, la_bucata = _colector()
        await _replica(d, text="/feedback cum m-am descurcat până acum?", la_bucata=la_bucata)
        assert primite == [] and d["motor"].apeluri_flux == 0
    # (g) /feedback la un singur apel → 0 bucăți
    async with _sedinta(Motor, practice_text_treptat_enabled=True) as d:
        primite, la_bucata = _colector()
        await _replica(d, text="/feedback cum m-am descurcat până acum?", la_bucata=la_bucata)
        assert primite == [] and d["motor"].apeluri_flux == 0
    # (f) sesiune `knowledge` → 0 bucăți
    async with _sedinta(Motor, kind=SessionKind.knowledge, practice_text_treptat_enabled=True) as d:
        primite, la_bucata = _colector()
        await _replica(d, la_bucata=la_bucata)
        assert primite == [] and d["motor"].apeluri_flux == 0
    # (h) flux refuzat cu 400 → 0 bucăți, `generate` o dată, aceeași replică
    async with _sedinta(lambda s: Motor(s, cod_http=400), practice_text_treptat_enabled=True) as d:
        primite, la_bucata = _colector()
        inainte = d["motor"].apeluri_generate
        h = await _replica(d, la_bucata=la_bucata)
        assert primite == [] and d["motor"].apeluri_generate - inainte == 1
        assert _forma(h) == _forma(a)
    assert "rezultat=fara_flux:http" in caplog.text
    # (e) pică după prima bucată → excepția trece, rezervarea eliberată, replica omului rămâne
    async with _sedinta(lambda s: Motor(s, pica_dupa=1), practice_text_treptat_enabled=True) as d:
        from sqlalchemy import func, select

        from codrut.core.database import SessionLocal
        from codrut.modules.practice.models import PracticeBudgetReservation, PracticeTurn

        primite, la_bucata = _colector()
        with pytest.raises(GenerationError):
            await _replica(d, la_bucata=la_bucata)
        assert len(primite) == 1
        async with SessionLocal() as s:
            rez = (
                await s.execute(
                    select(PracticeBudgetReservation)
                    .where(PracticeBudgetReservation.session_id == d["sed"].id)
                    .order_by(PracticeBudgetReservation.created_at.desc())
                    .limit(1)
                )
            ).scalar_one()
            assert str(getattr(rez.state, "value", rez.state)) == "released"
            n = (
                await s.execute(
                    select(func.count())
                    .select_from(PracticeTurn)
                    .where(PracticeTurn.session_id == d["sed"].id, PracticeTurn.text == OMUL)
                )
            ).scalar_one()
            assert n == 1


# ---- ruta ----


def _aprinde(monkeypatch, aprins: bool, motor=None) -> None:
    from codrut.modules.practice import service as modul_serviciu

    monkeypatch.setenv("CODRUT_PRACTICE_TEXT_TREPTAT_ENABLED", "true" if aprins else "false")
    get_settings.cache_clear()
    if motor is not None:
        monkeypatch.setattr(modul_serviciu, "build_generation_provider", lambda s: motor(s))


async def _sesiune_pornita(client, ctx) -> str:
    r = await client.post(
        "/api/practice/sessions", json={"project_id": str(ctx["project"].id), "kind": "roleplay"}
    )
    assert r.status_code == 201, r.text
    sesiune = r.json()["id"]
    t = await client.post(f"/api/practice/sessions/{sesiune}/turns", json={"text": "Da, hai."})
    assert t.status_code == 200, t.text
    return sesiune


def _evenimente(corp: str) -> list[tuple[str, str]]:
    out = []
    for bloc in corp.strip().split("\n\n"):
        linii = dict(rand.split(": ", 1) for rand in bloc.splitlines())
        out.append((linii["event"], linii["data"]))
    return out


async def _context():
    from codrut.core.database import SessionLocal
    from test_practice_router import setup_practice_context

    async with SessionLocal() as s:
        return await setup_practice_context(s)


@pytest.mark.asyncio
async def test_6_ruta(monkeypatch, caplog) -> None:
    from codrut.modules.practice.service import asteapta_notele
    from test_practice_router import make_test_client

    caplog.set_level(logging.INFO, logger="codrut.modules.practice.service")
    ctx = await _context()
    # (a) oprit → 404, nimic salvat
    _aprinde(monkeypatch, False)
    async with make_test_client(ctx["participant"]) as client:
        sesiune = await _sesiune_pornita(client, ctx)
        inainte = (await client.get(f"/api/practice/sessions/{sesiune}")).json()
        r = await client.post(
            f"/api/practice/sessions/{sesiune}/turns/treptat", json={"text": OMUL}
        )
        assert r.status_code == 404 and r.json()["error"]["code"] == "text_treptat_oprit"
        dupa = (await client.get(f"/api/practice/sessions/{sesiune}")).json()
        assert dupa == inainte
    # (b) aprins → SSE: bucăți, apoi exact un `gata`, cu cheile rutei vechi
    _aprinde(monkeypatch, True, Motor)
    async with make_test_client(ctx["participant"]) as client:
        sesiune = await _sesiune_pornita(client, ctx)
        vechi = await client.post(f"/api/practice/sessions/{sesiune}/turns", json={"text": OMUL})
        r = await client.post(
            f"/api/practice/sessions/{sesiune}/turns/treptat", json={"text": OMUL}
        )
        assert r.headers["content-type"].startswith("text/event-stream")
        ev = _evenimente(r.text)
        assert sum(1 for n, _ in ev if n == "bucata") >= 1
        assert [n for n, _ in ev if n != "bucata"] == ["gata"] and ev[-1][0] == "gata"
        assert sorted(json.loads(ev[-1][1])) == sorted(vechi.json())
    # (c) furnizor fără flux → JSON, ca ruta veche
    _aprinde(monkeypatch, True, lambda s: FaraFlux(Motor(s)))
    async with make_test_client(ctx["participant"]) as client:
        sesiune = await _sesiune_pornita(client, ctx)
        r = await client.post(
            f"/api/practice/sessions/{sesiune}/turns/treptat", json={"text": OMUL}
        )
        assert r.status_code == 200 and r.headers["content-type"].startswith("application/json")
        assert sorted(r.json()) == sorted(vechi.json())
    # (d) eroare după prima bucată → exact un `eroare`, numai cu codul
    _aprinde(monkeypatch, True, lambda s: Motor(s, pica_dupa=1))
    async with make_test_client(ctx["participant"]) as client:
        sesiune = await _sesiune_pornita(client, ctx)
        r = await client.post(
            f"/api/practice/sessions/{sesiune}/turns/treptat", json={"text": OMUL}
        )
        ev = _evenimente(r.text)
        assert [n for n, _ in ev if n != "bucata"] == ["eroare"]
        assert json.loads(ev[-1][1]) == {"error": {"code": "vertex_stream_intrerupt"}}
    await asteapta_notele()
    # t9: nici textul omului, nici al personajului în jurnal
    for semn in (OMUL, RANDURI[0].strip(), RANDURI[1].strip()):
        assert semn not in caplog.text
    assert caplog.text.count("practice_text_treptat ") >= 3


@pytest.mark.asyncio
async def test_6e_fara_tampon_pe_drum(monkeypatch) -> None:
    """Aplicația întreagă, chemată direct ca ASGI: fiecare bucată pleacă singură."""
    from codrut.api.dependencies import current_principal
    from codrut.main import create_app

    ctx = await _context()
    _aprinde(monkeypatch, True, Motor)
    app = create_app()

    async def principal():
        return ctx["participant"]

    app.dependency_overrides[current_principal] = principal
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as c:
        sesiune = await _sesiune_pornita(c, ctx)

    corp = json.dumps({"text": OMUL}).encode()
    primit = [False]

    async def receive():
        if not primit[0]:
            primit[0] = True
            return {"type": "http.request", "body": corp, "more_body": False}
        await asyncio.Event().wait()

    mesaje: list[dict] = []

    async def send(m):
        mesaje.append(m)

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": f"/api/practice/sessions/{sesiune}/turns/treptat",
        "raw_path": f"/api/practice/sessions/{sesiune}/turns/treptat".encode(),
        "query_string": b"",
        "root_path": "",
        "server": ("test", 80),
        "client": ("127.0.0.1", 1),
        "headers": [
            (b"host", b"test"),
            (b"content-type", b"application/json"),
            (b"content-length", str(len(corp)).encode()),
        ],
    }
    await app(scope, receive, send)
    corpuri = [m for m in mesaje if m["type"] == "http.response.body"]
    cu_continuare = [m for m in corpuri[:-1] if m.get("more_body") and m.get("body")]
    assert len(cu_continuare) >= 3, [len(m.get("body", b"")) for m in corpuri]


@pytest.mark.asyncio
async def test_7_campul_text_treptat(monkeypatch) -> None:
    from test_practice_router import make_test_client

    ctx = await _context()
    for aprins in (False, True):
        _aprinde(monkeypatch, aprins)
        async with make_test_client(ctx["participant"]) as client:
            r = await client.post(
                "/api/practice/sessions",
                json={"project_id": str(ctx["project"].id), "kind": "roleplay"},
            )
            assert r.json()["text_treptat"] is aprins
            t = await client.post(
                f"/api/practice/sessions/{r.json()['id']}/turns", json={"text": "Da, hai."}
            )
            assert t.status_code == 200, t.text
            n = await client.get(
                f"/api/practice/projects/{ctx['project'].id}/conversatia-neincheiata"
            )
            assert n.json()["session"]["text_treptat"] is aprins
            await client.post(f"/api/practice/sessions/{r.json()['id']}/end", json={})
    # CI-312-2: false la `knowledge`, cu comutatorul aprins
    _aprinde(monkeypatch, True)
    from codrut.core.database import SessionLocal
    from codrut.modules.practice.models import PracticeProgramSettings

    async with SessionLocal() as s:
        ps = await s.get(PracticeProgramSettings, ctx["program_settings"].id)
        ps.quiz_enabled = True
        await s.commit()
    async with make_test_client(ctx["participant"]) as client:
        r = await client.post(
            "/api/practice/sessions",
            json={"project_id": str(ctx["project"].id), "kind": "knowledge"},
        )
        assert r.status_code == 201, r.text
        assert r.json()["text_treptat"] is False


def test_8_comutatorul_aprins_numai_pe_proba_in_testbackend() -> None:
    # Plicul 313: aprins o singură dată, în `testbackend` din `compose.test.yaml`.
    rand = 'CODRUT_PRACTICE_TEXT_TREPTAT_ENABLED: "true"'
    text = (RADACINA / "infra/test/compose.test.yaml").read_text(encoding="utf-8")
    assert text.count("CODRUT_PRACTICE_TEXT_TREPTAT_ENABLED") == 1
    assert text.count(rand) == 1
    serviciu = None
    for linie in text.splitlines():
        if linie.startswith("  ") and not linie.startswith("   ") and linie.rstrip().endswith(":"):
            serviciu = linie.strip().rstrip(":")
        if rand in linie:
            break
    assert serviciu == "testbackend"
    # Plicul 322: pe live aprins în compose.prod.yaml (backend și worker); paza ei e
    # test_comutatoarele_live_322.py.
    for cale in ("compose.yaml", "compose.dev.yaml"):
        f = RADACINA / cale
        if f.exists():
            assert "CODRUT_PRACTICE_TEXT_TREPTAT_ENABLED" not in f.read_text(encoding="utf-8"), cale


@pytest.mark.asyncio
async def test_9_jurnalul_fara_texte(caplog) -> None:
    caplog.set_level(logging.INFO, logger="codrut.modules.practice.service")
    async with _sedinta(Motor, practice_text_treptat_enabled=True) as d:
        primite, la_bucata = _colector()
        caplog.clear()
        await _replica(d, la_bucata=la_bucata)
        assert len(primite) >= 2
    assert caplog.text.count("practice_text_treptat ") == 1
    for semn in (OMUL, RANDURI[0].strip(), "Bine, te ascult"):
        assert semn not in caplog.text


@pytest.mark.asyncio
async def test_10_ruta_veche_ramane_json(monkeypatch) -> None:
    from test_practice_router import make_test_client

    ctx = await _context()
    _aprinde(monkeypatch, True, Motor)
    async with make_test_client(ctx["participant"]) as client:
        sesiune = await _sesiune_pornita(client, ctx)
        r = await client.post(f"/api/practice/sessions/{sesiune}/turns", json={"text": OMUL})
        assert r.status_code == 200 and r.headers["content-type"].startswith("application/json")
        assert set(r.json()) >= {"participant_turn", "actor_turn", "session_state"}


def test_11_local_flux_identic_cu_generate() -> None:
    s = _setari()

    async def ruleaza():
        primite: list[str] = []
        f = gp.LocalGenerationProvider(s)
        r1 = await f.generate(_cerere())
        r2 = await f.generate_stream(_cerere(), primite.append)
        return r1, r2, primite

    r1, r2, primite = asyncio.run(ruleaza())
    assert r1 == r2 and "".join(primite) == r1.text and len(primite) == 3
