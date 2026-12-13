"""„O replică pe zi” la persoana a doua, cu rolul numit — plicul 286, testele s1–s8.

Fișierul nou (`…-persoana-2.json`), migrarea 0082 (în loc, după (obiectiv, ordine)), ruta,
banca și contractul. Fără model. Amprentele de mai jos le scrie
.audit/cody-plic286/j0_constante_286.py din J0 (nu se tastează). Numele noi se iau în corpul
testelor, ca roșul pe bază să fie al testului.
"""

from __future__ import annotations

import ast
import hashlib
import importlib
import importlib.util
import json
from pathlib import Path
from types import ModuleType

import pytest
import sqlalchemy as sa
from sqlalchemy import select

from codrut.core.database import SessionLocal
from codrut.modules.practice.models import PracticeObjective
from test_practice_router import make_test_client
from test_replica_zilei_profesor import proiect_legat

RADACINA = Path(__file__).resolve().parents[1]
OBIECTIVE = RADACINA / "src" / "codrut" / "modules" / "practice" / "obiective"
JSON_286 = OBIECTIVE / "situatii-comunicare-asertiva-persoana-2.json"
JSON_VECHI = OBIECTIVE / "situatii-comunicare-asertiva.json"
JSON_OBIECTIVE = OBIECTIVE / "comunicare-asertiva.json"
VERSIUNI = RADACINA / "migrations" / "versions"
MIGRARE = VERSIUNI / "0082_situatii_persoana_doua.py"
MIGRARE_0073 = VERSIUNI / "0073_practice_daily_replies.py"
ORDINEA = [(n, o) for n in range(1, 13) for o in (1, 2, 3)]

AMPRENTA_JSON_286 = "9bf355d6fcf284e2d7e9e4db5e54fd4815d4b827b65692af2b8629ff8280ca0f"
AMPRENTA_JSON_VECHI = "aaca6c5d2e8312defc5e6f4ff41bad0ef9049bb8ed918008443f34e5c39fb325"
CAP = "0081_knowledge_test_answers"
AMPRENTE_286 = {
    (1, 1): (
        'deb3f0263f9807390f4aecfa140cda33262e5ecaefd2bc8002e5ca274fd94871',
        'șefului',
    ),
    (1, 2): (
        '2e282d1b56ee0195ff62cb7645beef535db821f373751b060945b14e638f94fd',
        'șefului',
    ),
    (1, 3): (
        'f5428f95fca9c3b144b64bbcbd19bade748e97050e3e51784e3220050ae9b5dc',
        'șefului',
    ),
    (2, 1): (
        '36ff667a299a9d2bd0c8725dc680afa06e816618a4f2c1e2934cdd62aff60c3a',
        'șefului',
    ),
    (2, 2): (
        '0822d5a62be10bf8958e07aa2530345dcdc4aa0b6f615dedba0f9537bfb98f2c',
        'șefului',
    ),
    (2, 3): (
        '1a285df1d3938601a205235ade4cd7e4a69b96219ca54dc2821c43e4c166d0bf',
        'șefului',
    ),
    (3, 1): (
        '4dce4056fbfd3078495c2a1e12c95e2517f0786985effa1a02fd26252353340d',
        'șefului',
    ),
    (3, 2): (
        '82a758e0bbec67a117cf35b1d2af6391f8b40d522f7fd4fdf8bcd0d0da9e21f9',
        'șefului',
    ),
    (3, 3): (
        '0fe24c221a9c4215f6975986eb266d7522c986fb6ac94a01d803903af801eb90',
        'șefului',
    ),
    (4, 1): (
        '510258a7cb7ab093715d699ab58ef88a6b19dda35e6f58463debe2eb385e44aa',
        'șefului',
    ),
    (4, 2): (
        '95836350b3b7bfd6c360fee4008f50c5853a0ea9b319c38d2b8e7c2d3643ccdd',
        'șefului',
    ),
    (4, 3): (
        'f1013708e257f53b6c345622d8614c539a7253c0bdd3943721114c1ef6a86b6d',
        'șefului',
    ),
    (5, 1): (
        '6f87db40731207592bcf6b338430dd5fcf88f9d14adc11ce7c3877ee34d91e90',
        'șefului',
    ),
    (5, 2): (
        '6b79a496525f62a9649d4275f8da1bb18563a6aa3c303a70e53b08e08640bc62',
        'șefului',
    ),
    (5, 3): (
        '045fe9c5d5ec0ad912c67c6f5c414187f7a0a7facedcdf2cc139a7fc9b1c0c47',
        'șefului',
    ),
    (6, 1): (
        '8c4fb60b8d88f17dc1318c900d16670f338d2027b33c22b05127705e6473e2f2',
        'colegului',
    ),
    (6, 2): (
        '78b0406986ba4e286fd062fab93dcb458c43e2bc71bc278ae0cfc2b06d7d91aa',
        'colegului',
    ),
    (6, 3): (
        '8ba1a314e1e9bde0fc33689ba0f275423d0c65e20e79e6265bcae10d156d6661',
        'colegului',
    ),
    (7, 1): (
        '1941388826a7e2446ff67540bb4890f9fe47fcb57149da6d1f60973ad673d22a',
        'colegului',
    ),
    (7, 2): (
        '4c36a5a44887ece137d5786741b10a7888f8a48ff4134ba44e02f8e23e266cfb',
        'colegului',
    ),
    (7, 3): (
        'ec7056013d7c2bc8c3bd51af9a9cf6f6c3beadc95fafe71e85bc9a94ecf09cd1',
        'colegului',
    ),
    (8, 1): (
        'a2067951287a18ade76e429173c42a16d66116a76ad17459cc6a444c12e3128d',
        'colegului',
    ),
    (8, 2): (
        '008ef001199b1b1292c268090e063341212de9d1198b73d71111b3e2753bfd80',
        'colegului',
    ),
    (8, 3): (
        '31b7dff5bd35eb787637e83341197fa5851569ddab254af90891a7dd230ea423',
        'colegului',
    ),
    (9, 1): (
        'f91a6fff300c6d30e2dfdb9a755c380e1a27ab53308664f71259bbeab9d73efc',
        'colegului de la alt departament',
    ),
    (9, 2): (
        '6cb6944d430ce742ee33daf15aa8a50f4ebda5c5d99ef4547f1ac6d575644a6e',
        'colegului de la alt departament',
    ),
    (9, 3): (
        '678a1eaeb62416c340b61b845d1436a1445ea06629fe5a0e11f799c431e4ce23',
        'colegului de la alt departament',
    ),
    (10, 1): (
        'b77bc77ba6b04fe405bdd8bb51d4ee2a647ffb6d1ed00726ee917a5ddd6271af',
        'clientului',
    ),
    (10, 2): (
        '0ab29f2d38bedf20ab310ac4bc84857b719b9a837915fe4e179d03ded4de2c47',
        'clientului',
    ),
    (10, 3): (
        '7abb7e8b2e102519d57d30f3b86522e753fbb6357019b7b132d64dda0408d1de',
        'clientului',
    ),
    (11, 1): (
        'd0e86b6c8fce0587b580e613bccd97ed7062b325b07c75ee8b9b09b55fd5cef6',
        'directorului clientului',
    ),
    (11, 2): (
        '6b9bc7a05d03b4caf0be49a37d8fa0910e00daf36ff62d6a0f5f84ddb5b1fd7b',
        'clientului',
    ),
    (11, 3): (
        '237e26b63ddc3c750055979af0719af9fab5b9c9ff79743590bd0cc361be72ff',
        'specialistului de la client',
    ),
    (12, 1): (
        '7bdf9acb2bb00d8155f65074c772ef52981e6b9da7cdf5469db84cdd99412382',
        'omului din echipa ta',
    ),
    (12, 2): (
        '0ccda08c31867718cbd58bbe316f2f72f3c76c8914ce2d5ec303684863c12c98',
        'omului din echipa ta',
    ),
    (12, 3): (
        '57f7f905e97f3b6a8cec06257d789057a1a490eaa3be0ee5741e6c914e87d37c',
        'omului din echipa ta',
    ),
}


def _load(cale: Path, nume: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(nume, cale)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _json(cale: Path) -> list[dict]:
    return json.loads(cale.read_text(encoding="utf-8"))["situatii"]


def test_fisierul_nou_e_cel_din_fisa() -> None:
    brut = JSON_286.read_bytes()
    assert hashlib.sha256(brut).hexdigest() == AMPRENTA_JSON_286
    situatii = json.loads(brut)["situatii"]
    assert [(s["obiectiv_nr"], s["ordine"]) for s in situatii] == ORDINEA
    assert len(AMPRENTE_286) == 36
    for s in situatii:
        k = (s["obiectiv_nr"], s["ordine"])
        amprenta = (hashlib.sha256(s["text"].encode()).hexdigest(), s["rol_dativ"])
        assert amprenta == AMPRENTE_286[k], k
        assert s["text"][0].isupper(), k
        for ch in "şţŞŢ":
            assert ch not in s["text"] + s["rol"] + s["rol_dativ"], k


def test_fisierul_vechi_ramane() -> None:
    assert hashlib.sha256(JSON_VECHI.read_bytes()).hexdigest() == AMPRENTA_JSON_VECHI


def test_migrarea_0082_constantele() -> None:
    m = _load(MIGRARE, "migrare_0082")
    assert m.revision == "0082_situatii_persoana_doua"
    assert m.down_revision == CAP
    noi = [{k: v for k, v in s.items() if k != "rol"} for s in _json(JSON_286)]
    assert [dict(s) for s in m.SITUATII_NOI] == noi
    assert [dict(s) for s in m.SITUATII_VECHI] == _json(JSON_VECHI)
    vechi_0073 = _load(MIGRARE_0073, "migrare_0073_pentru_286").SITUATII
    assert [dict(s) for s in m.SITUATII_VECHI] == [dict(s) for s in vechi_0073]
    arbore = ast.parse(MIGRARE.read_text(encoding="utf-8"))
    for nod in ast.walk(arbore):
        if isinstance(nod, ast.Import):
            assert all(a.name.split(".")[0] != "codrut" for a in nod.names)
        if isinstance(nod, ast.ImportFrom):
            assert (nod.module or "").split(".")[0] != "codrut"


class _OpFals:
    def __init__(self) -> None:
        self.pasi: list[tuple] = []

    def add_column(self, tabel: str, coloana: sa.Column, **kw) -> None:
        self.pasi.append(("add_column", tabel, coloana))

    def drop_column(self, tabel: str, coloana: str, **kw) -> None:
        self.pasi.append(("drop_column", tabel, coloana))

    def execute(self, instr, *a, **kw) -> None:
        self.pasi.append(("execute", instr))


def test_migrarea_0082_pasii(monkeypatch) -> None:
    m = _load(MIGRARE, "migrare_0082_pasi")
    op = _OpFals()
    monkeypatch.setattr(m, "op", op)
    vechi = {(s["obiectiv_nr"], s["ordine"]): s["text"] for s in _json(JSON_VECHI)}
    noi = _json(JSON_286)

    m.upgrade()
    assert len(op.pasi) == 38
    tip, tabel, coloana = op.pasi[0]
    assert (tip, tabel, coloana.name) == ("add_column", "practice_daily_situations", "role_dative")
    assert isinstance(coloana.type, sa.Text) and coloana.nullable is True
    schimbari = [p[1] for p in op.pasi[1:37]]
    assert all("UPDATE practice_daily_situations" in str(e) for e in schimbari)
    parametri = [{k: e.compile().params[k] for k in ("nou", "rol", "nr", "ordine", "vechi")}
                 for e in schimbari]
    assert parametri == [
        {"nou": s["text"], "rol": s["rol_dativ"], "nr": s["obiectiv_nr"], "ordine": s["ordine"],
         "vechi": vechi[(s["obiectiv_nr"], s["ordine"])]} for s in noi
    ]
    assert op.pasi[37][0] == "execute" and "trebuiau 36 schimbate" in str(op.pasi[37][1])

    op.pasi.clear()
    m.downgrade()
    assert len(op.pasi) == 38
    inapoi = [p[1] for p in op.pasi[:36]]
    assert all(p[0] == "execute" for p in op.pasi[:36])
    parametri = [{k: e.compile().params[k] for k in ("nou", "nr", "ordine", "vechi")}
                 for e in inapoi]
    assert parametri == [
        {"nou": s["text"], "nr": s["obiectiv_nr"], "ordine": s["ordine"],
         "vechi": vechi[(s["obiectiv_nr"], s["ordine"])]} for s in noi
    ]
    assert all("role_dative = NULL" in str(e) for e in inapoi)
    assert op.pasi[36][0] == "execute" and "trebuiau 36 intoarse" in str(op.pasi[36][1])
    assert op.pasi[37] == ("drop_column", "practice_daily_situations", "role_dative")


@pytest.mark.asyncio
async def test_pe_baza_migrata_textele_noi_si_rolul() -> None:
    from codrut.modules.practice.models import PracticeDailySituation

    noi = {(s["obiectiv_nr"], s["ordine"]): (s["text"], s["rol_dativ"]) for s in _json(JSON_286)}
    async with SessionLocal() as session:
        randuri = (await session.execute(
            select(PracticeDailySituation, PracticeObjective)
            .join(PracticeObjective, PracticeObjective.id == PracticeDailySituation.objective_id)
            .where(PracticeDailySituation.is_active.is_(True),
                   PracticeObjective.catalog == "comunicare-asertiva")
        )).all()
        obiective = (await session.execute(
            select(PracticeObjective).where(PracticeObjective.catalog == "comunicare-asertiva")
        )).scalars().all()
    assert len(randuri) == 36
    gasit = {(o.order_index, s.order_index): (s.text, s.role_dative) for s, o in randuri}
    assert gasit == noi
    catalog = json.loads(JSON_OBIECTIVE.read_text(encoding="utf-8"))
    asteptat = {o["nr"]: o["situatie"] for o in catalog["obiective"]}
    assert {o.order_index: o.situation for o in obiective} == asteptat


@pytest.mark.asyncio
async def test_ruta_da_rolul_situatiei() -> None:
    noi = {(s["obiectiv_nr"], s["ordine"]): s for s in _json(JSON_286)}
    async with SessionLocal() as session:
        ctx = await proiect_legat(session)
        await session.commit()
    async with make_test_client(ctx["principal"]) as omul:
        r = await omul.get(f"/api/practice/projects/{ctx['project'].id}/replica-zilei")
    assert r.status_code == 200, r.text
    situatie = r.json()["situatie"]
    from codrut.modules.practice.models import PracticeDailySituation

    async with SessionLocal() as session:
        ordinea = (await session.get(PracticeDailySituation, situatie["id"])).order_index
    asteptat = noi[(situatie["obiectiv_nr"], ordinea)]
    assert situatie["rol_dativ"] == asteptat["rol_dativ"]
    assert situatie["text"] == asteptat["text"]


def test_banca_citeste_fisierul_nou() -> None:
    rz = importlib.import_module("codrut.tools.banca.replica_zilei_banca")
    assert rz.SITUATII.name == "situatii-comunicare-asertiva-persoana-2.json"
    assert rz.AMPRENTA_SITUATII == AMPRENTA_JSON_286
    texte = {(s["obiectiv_nr"], s["ordine"]): s["text"] for s in rz.citeste_situatiile()}
    assert texte == {(s["obiectiv_nr"], s["ordine"]): s["text"] for s in _json(JSON_286)}
    cazuri = json.loads((rz.CAZURI / "replica_zilei.json").read_text(encoding="utf-8"))
    assert cazuri["situatii"] == (
        "modules/practice/obiective/situatii-comunicare-asertiva-persoana-2.json")
    assert cazuri["amprenta_situatii"] == AMPRENTA_JSON_286


def test_contractul_are_rol_dativ() -> None:
    from codrut.main import create_app
    from codrut.modules.practice.schemas import PracticeDailySituationItem

    camp = PracticeDailySituationItem.model_fields["rol_dativ"]
    assert camp.default is None
    schema = create_app().openapi()["components"]["schemas"]["PracticeDailySituationItem"]
    assert "rol_dativ" in schema["properties"]
    docs = json.loads((RADACINA.parent / "docs" / "api" / "openapi.json").read_text(
        encoding="utf-8"))
    assert "rol_dativ" in docs["components"]["schemas"]["PracticeDailySituationItem"]["properties"]
