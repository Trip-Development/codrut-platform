"""Uneltele vechi nu pornesc cursa — plicul 321 (ca probe_automate, plicul 315).

u1–u4: setările fiecărei unelte au cursa oprită, oricare ar fi mediul.
u5: în sursă, setările trec numai prin `_setari()`.
u6: cu setările uneltei, `cu_cursa` întoarce motorul de azi (cu martor: mediul ar porni cursa).
u7–u8: paza pentru uneltele viitoare și pentru `probe_automate`.
Nicio unealtă nu se rulează; zero rețea, cheie FALSĂ în `tmp_path`, zero apeluri plătite.
"""

from __future__ import annotations

import ast
from importlib import import_module
from pathlib import Path

from codrut.core.config import Settings
from test_cursa_motoare import (  # noqa: F401 — fixture-ul autouse golește starea cursei
    CHEIE_FALSA,
    Fals,
    _starea_goala,
)

UNELTE = Path(__file__).resolve().parents[1] / "src" / "codrut" / "tools"
CELE_PATRU = (
    "run_dialog_probe",
    "run_dialog_probe_v4",
    "run_5turn_cost_probe",
    "numara_nume_spre_model",
)


def _unealta(nume: str, monkeypatch, **setari):
    """Modulul uneltei (numai importat), cu mediul înlocuit de unul cu cursa aprinsă."""
    mediul = Settings(
        motor2_cursa_enabled=True,
        generation_provider="vertex",
        vertex_region="europe-west4",
        **setari,
    )
    modul = import_module(f"codrut.tools.{nume}")
    monkeypatch.setattr(modul, "get_settings", lambda: mediul)
    return modul, mediul


def _fara_cursa_restul_neschimbat(nume: str, monkeypatch) -> None:
    modul, mediul = _unealta(nume, monkeypatch)
    setari = modul._setari()
    assert setari.motor2_cursa_enabled is False
    assert setari.vertex_region == "europe-west4"
    assert setari.generation_provider == "vertex"
    assert mediul.motor2_cursa_enabled is True  # copie; mediul rămâne cum era


def test_u1_run_dialog_probe(monkeypatch) -> None:
    _fara_cursa_restul_neschimbat("run_dialog_probe", monkeypatch)


def test_u2_run_dialog_probe_v4(monkeypatch) -> None:
    _fara_cursa_restul_neschimbat("run_dialog_probe_v4", monkeypatch)


def test_u3_run_5turn_cost_probe(monkeypatch) -> None:
    _fara_cursa_restul_neschimbat("run_5turn_cost_probe", monkeypatch)


def test_u4_numara_nume_spre_model(monkeypatch) -> None:
    modul, _mediul = _unealta("numara_nume_spre_model", monkeypatch)
    setari = modul._setari()
    assert setari.motor2_cursa_enabled is False
    assert setari.generation_provider == "local"


def _apeluri(nod: ast.AST, nume: str) -> list[ast.Call]:
    return [
        n
        for n in ast.walk(nod)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == nume
    ]


def test_u5_setarile_trec_numai_prin_setari() -> None:
    for nume in CELE_PATRU:
        arbore = ast.parse((UNELTE / f"{nume}.py").read_text(encoding="utf-8"))
        ale_noastre = [
            n for n in arbore.body if isinstance(n, ast.FunctionDef) and n.name == "_setari"
        ]
        assert len(ale_noastre) == 1, nume
        assert len(_apeluri(ale_noastre[0], "get_settings")) == 1, nume
        assert len(_apeluri(arbore, "get_settings")) == 1, nume
        directe = _apeluri(arbore, "Settings")
        assert len(directe) == (1 if nume == "run_dialog_probe_v4" else 0), nume
        for apel in directe:
            valori = [k.value for k in apel.keywords if k.arg == "motor2_cursa_enabled"]
            assert len(valori) == 1, nume
            assert isinstance(valori[0], ast.Constant) and valori[0].value is False, nume


def test_u6_cu_cursa_intoarce_motorul_de_azi(tmp_path, monkeypatch) -> None:
    from codrut.modules.practice.cursa_motoare import CursaMotoare, cu_cursa

    cheie = tmp_path / "cheie-anthropic"
    cheie.write_text(CHEIE_FALSA, encoding="utf-8")
    for nume in CELE_PATRU:
        modul, mediul = _unealta(
            nume,
            monkeypatch,
            anthropic_model="claude-haiku-5-5",
            anthropic_api_key_path=str(cheie),
        )
        baza = Fals("g")
        # martorul (CI-321-2): cu setările mediului, cursa chiar ar porni
        assert type(cu_cursa(baza, mediul, ("vertex",))) is CursaMotoare, nume
        assert cu_cursa(baza, modul._setari(), ("vertex",)) is baza, nume


def test_u7_inventarul_uneltelor_care_ajung_la_un_motor() -> None:
    semne = ("PracticeSessionService(", "build_generation_provider(", "cu_cursa(")
    gasite = {
        str(f.relative_to(UNELTE).with_suffix(""))
        for f in UNELTE.rglob("*.py")
        if "banca" not in f.relative_to(UNELTE).parts
        and any(semn in f.read_text(encoding="utf-8") for semn in semne)
    }
    assert gasite == {"probe_automate", *CELE_PATRU}


def test_u8_probe_automate_ramane_cum_l_a_lasat_315() -> None:
    text = (UNELTE / "probe_automate.py").read_text(encoding="utf-8")
    assert '"motor2_cursa_enabled": False' in text
