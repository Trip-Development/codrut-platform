"""Comutatorul „O replică pe zi” — plicul 298.

`replica_zilei_enabled` e oprit implicit (live): chiar cu un curs ales pe program, omul nu vede
situația zilei, nu poate trimite replica și nu primește notificarea ei. Testul de cunoștințe și
obiectivele nu citesc setarea. Pe probă o aprinde `infra/test/compose.test.yaml`.

Zero apeluri la modele: profesorul e fals; nicio notificare nu iese din proces. Texte inventate.
"""

from __future__ import annotations

from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, func, select

import cunostinte_fixturi as F
from codrut.api.dependencies import current_principal
from codrut.core.config import Settings, get_settings
from codrut.core.database import SessionLocal
from codrut.main import create_app
from codrut.modules.practice.models import PracticeDailyReminder, PracticeDailyReply
from test_cunostinte_proiect import _incarca
from test_notificare_zilnica_api import adrese, setari
from test_notificare_zilnica_api import client as client_notificare
from test_notificare_zilnica_api import url as url_notificare
from test_notificare_zilnica_trimitere import IARNA, Serviciu, om_cu_notificare, randul, ruleaza
from test_replica_zilei_profesor import ProfesorFals, proiect_legat, rezervarile

VARIABILA = "CODRUT_REPLICA_ZILEI_ENABLED"
RADACINA = Path(__file__).resolve().parents[2]


@contextmanager
def _comutatorul(monkeypatch, valoare: str):
    """Setarea, pusă pe față în mediu cât ține blocul; memoria setărilor golită de ambele părți."""
    with monkeypatch.context() as m:
        m.setenv(VARIABILA, valoare)
        get_settings.cache_clear()
        try:
            yield
        finally:
            get_settings.cache_clear()
    get_settings.cache_clear()


async def _programul() -> dict:
    """Un program cu cursul ales și ora de început pusă, omul cu acordul dat."""
    async with SessionLocal() as s:
        ctx = await proiect_legat(s)
        ctx["program_settings"].training_starts_at = datetime.now(UTC) - timedelta(hours=1)
        await s.commit()
    return ctx


def _client(ctx) -> AsyncClient:
    """Aplicația cu setările ADEVĂRATE din mediu; numai omul e pus de test."""
    app = create_app()
    app.dependency_overrides[current_principal] = lambda: ctx["principal"]
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


def _url(ctx, ce: str = "replica-zilei") -> str:
    return f"/api/practice/projects/{ctx['project'].id}/{ce}"


def _profesor_imitat(monkeypatch) -> ProfesorFals:
    from codrut.modules.practice import router as ruta

    profesor = ProfesorFals("Ai spus clar ce poți. [🏆 Scor: 8/10]")
    monkeypatch.setattr(ruta, "build_generation_provider", lambda _settings: profesor)
    return profesor


async def _asteapta() -> None:
    from codrut.modules.practice.replica_zilei import asteapta_raspunsurile

    await asteapta_raspunsurile()


def test_c0_implicit_oprita(monkeypatch) -> None:
    monkeypatch.delenv(VARIABILA, raising=False)
    assert Settings(generation_provider="local").replica_zilei_enabled is False


@pytest.mark.asyncio
async def test_c1_oprita_omul_nu_vede_situatia_chiar_cu_cursul_ales(monkeypatch) -> None:
    ctx = await _programul()
    with _comutatorul(monkeypatch, "false"):
        async with _client(ctx) as c:
            r = await c.get(_url(ctx))
    assert r.status_code == 200, r.text
    corp = r.json()
    assert corp["situatie"] is None
    assert corp["motiv"] == "fara_obiective"
    assert corp["azi"] is None
    assert corp["din_obiectivul_meu"] is False and corp["serie"] == 0


@pytest.mark.asyncio
async def test_c2_oprita_trimiterea_e_refuzata_fara_profesor_si_fara_bani(monkeypatch) -> None:
    ctx = await _programul()
    profesor = _profesor_imitat(monkeypatch)
    with _comutatorul(monkeypatch, "true"):  # id-ul unei situații adevărate din catalog
        async with _client(ctx) as c:
            situatie = (await c.get(_url(ctx))).json()["situatie"]["id"]
    with _comutatorul(monkeypatch, "false"):
        async with _client(ctx) as c:
            r = await c.post(_url(ctx), json={"situation_id": situatie, "replica": "Spun deschis."})
        await _asteapta()
    async with SessionLocal() as s:
        replici = (
            await s.execute(
                select(func.count(PracticeDailyReply.id)).where(
                    PracticeDailyReply.participant_profile_id == ctx["profile"].id
                )
            )
        ).scalar_one()
        bani = await rezervarile(s, ctx["program_settings"].id)
    print(f"c2: status {r.status_code}, profesorul chemat de {len(profesor.cereri)} ori")
    assert r.status_code == 400, f"{r.status_code}; profesorul chemat: {len(profesor.cereri)}"
    assert r.json()["error"]["code"] == "replica_zilei_indisponibila"
    assert profesor.cereri == []
    assert replici == 0
    assert bani == []


@pytest.mark.asyncio
async def test_c3_oprita_notificarea_nu_se_ofera_si_nu_se_trimite(monkeypatch) -> None:
    async with SessionLocal() as s:
        await s.execute(delete(PracticeDailyReminder))
        await s.commit()
    try:
        ctx = await _programul()
        _, rand = await om_cu_notificare(10)
        serviciu = Serviciu()
        with _comutatorul(monkeypatch, "false"):
            settings = setari()  # cu cheile notificării, citibile
            async with client_notificare(ctx["principal"], settings) as c:
                info = (await c.get(url_notificare(ctx))).json()
                abonare = await c.put(
                    url_notificare(ctx), json={"endpoint": adrese()["google"], "ora": 9}
                )
            numere = await ruleaza(serviciu, IARNA, settings)
        ramas = await randul(rand.id)
        gasit = {
            "disponibila": info["disponibila"],
            "fara_cheie": info["cheie_publica"] is None,
            "abonare": abonare.status_code,
            "cod": abonare.json().get("error", {}).get("code"),
            "numere": numere,
            "cereri": len(serviciu.cereri),
            "marcata": ramas.ultima_zi_trimisa,
        }
    finally:
        async with SessionLocal() as s:
            await s.execute(delete(PracticeDailyReminder))
            await s.commit()
    assert gasit == {
        "disponibila": False,
        "fara_cheie": True,
        "abonare": 503,
        "cod": "notificare_indisponibila",
        "numere": {"de_anuntat": 0, "trimise": 0, "sterse": 0, "respinse": 0},
        "cereri": 0,
        "marcata": None,
    }


@pytest.mark.asyncio
async def test_c4_aprinsa_replica_si_notificarea_merg_ca_azi(monkeypatch) -> None:
    ctx = await _programul()
    profesor = _profesor_imitat(monkeypatch)
    with _comutatorul(monkeypatch, "true"):
        async with _client(ctx) as c:
            stare = (await c.get(_url(ctx))).json()
            assert stare["situatie"] is not None and stare["motiv"] is None
            r = await c.post(
                _url(ctx),
                json={
                    "situation_id": stare["situatie"]["id"],
                    "replica": "Spun deschis.",
                },
            )
            assert r.status_code == 200, r.text
            await _asteapta()
            azi = (await c.get(_url(ctx))).json()["azi"]
        async with client_notificare(ctx["principal"], setari()) as c:
            info = (await c.get(url_notificare(ctx))).json()
    assert azi["raspuns"] == "Ai spus clar ce poți. [🏆 Scor: 8/10]" and azi["nota"] == 8.0
    assert len(profesor.cereri) == 1
    assert info["disponibila"] is True and info["cheie_publica"]


@pytest.mark.asyncio
async def test_c5_oprita_obiectivele_si_testul_de_cunostinte_raman(monkeypatch) -> None:
    from codrut.modules.practice.teste_cunostinte.proiect import testul_proiectului

    ctx = await _programul()
    with _comutatorul(monkeypatch, "false"):
        async with _client(ctx) as c:
            r = await c.get(_url(ctx, "obiective"))
        assert r.status_code == 200, r.text
        assert len(r.json()["obiective"]) == 12
        async with SessionLocal() as s:
            try:
                curs = F.cheie_noua()
                alt = await proiect_legat(s, catalog=curs)
                await _incarca(s, F.octeti(F.test_inventat(curs=curs, versiune=1)))
                t = await testul_proiectului(s, alt["project"].id)
                assert (t.course_key, t.version) == (curs, 1)
            finally:
                await s.rollback()


def _blocuri_de_serviciu(text: str) -> dict[str, str]:
    blocuri: dict[str, list[str]] = {}
    curent = None
    for rand in text.splitlines():
        if rand.startswith("  ") and not rand.startswith("   ") and rand.rstrip().endswith(":"):
            curent = rand.strip()[:-1]
            blocuri[curent] = []
        elif curent is not None:
            blocuri[curent].append(rand)
    return {k: "\n".join(v) for k, v in blocuri.items()}


def test_c6_aprinsa_numai_pe_proba_si_citita_numai_in_trei_locuri() -> None:
    text = (RADACINA / "infra/test/compose.test.yaml").read_text(encoding="utf-8")
    rand = f'{VARIABILA}: "true"'
    assert text.count(rand) == 2
    unde = {k: v.count(rand) for k, v in _blocuri_de_serviciu(text).items() if rand in v}
    assert unde == {"testbackend": 1, "testworker": 1}
    live = [RADACINA / n for n in ("compose.yaml", "compose.prod.yaml", "compose.dev.yaml")]
    live += [p for p in (RADACINA / ".github").rglob("*") if p.is_file()]
    for p in live:
        assert "REPLICA_ZILEI_ENABLED" not in p.read_text(encoding="utf-8"), p
    src = RADACINA / "backend" / "src"
    cititori = sorted(
        str(p.relative_to(src / "codrut"))
        for p in src.rglob("*.py")
        if "replica_zilei_enabled" in p.read_text(encoding="utf-8")
    )
    assert cititori == [
        "core/config.py",
        "modules/practice/notificare_zilnica.py",
        "modules/practice/replica_zilei.py",
    ]
