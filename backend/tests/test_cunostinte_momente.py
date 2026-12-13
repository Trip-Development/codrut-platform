"""Momentele testului de cunoștințe — plicul 279 (C2-P1), funcții pure, fără bază.

Hotărârile lui Andrei din 6 dec ([chestionar-cand] 11:06 și răspunsurile de la 11:31): „înainte”
se închide la ora de început; „după” se deschide la 16:00 în ULTIMA zi a trainingului și ține încă
7 zile; „la 6 săptămâni” e o opțiune pe proiect, oprită implicit. Valorile UTC de mai jos sunt cele
din plic, măsurate de proiectant cu `zoneinfo` (Europe/Bucharest), scrise de mână aici.
"""

from __future__ import annotations

from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest


def _z(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(UTC)


def _m():
    from codrut.modules.practice.teste_cunostinte import momente

    return momente


def test_1_training_de_o_zi() -> None:
    m = _m()
    start = _z("2027-01-12T07:00:00Z")  # 12 ian 2027, 09:00 RO
    f = lambda acum: m.momentul_deschis(_z(acum), start, 1, False)  # noqa: E731
    assert m.momentul_deschis(start - timedelta(seconds=1), start, 1, False) == "inainte"
    assert f("2027-01-12T07:00:00Z") is None
    assert f("2027-01-12T13:59:59Z") is None
    assert f("2027-01-12T14:00:00Z") == "dupa"
    assert f("2027-01-19T21:59:59Z") == "dupa"
    assert f("2027-01-19T22:00:00Z") is None


def test_2_sase_saptamani_oprit_si_pornit() -> None:
    m = _m()
    start = _z("2027-01-12T07:00:00Z")
    assert m.momentul_deschis(_z("2027-02-23T10:00:00Z"), start, 1, False) is None
    assert m.momentul_deschis(_z("2027-02-22T21:59:59Z"), start, 1, True) is None
    assert m.momentul_deschis(_z("2027-02-22T22:00:00Z"), start, 1, True) == "sase_saptamani"
    assert m.momentul_deschis(_z("2027-03-01T21:59:59Z"), start, 1, True) == "sase_saptamani"
    assert m.momentul_deschis(_z("2027-03-01T22:00:00Z"), start, 1, True) is None


def _dupa_si_sase(start: str, zile: int) -> tuple[tuple, tuple]:
    m = _m()
    fs = {f.moment: f for f in m.ferestrele(_z(start), zile, True)}
    return ((fs["dupa"].de_la, fs["dupa"].pana_la),
            (fs["sase_saptamani"].de_la, fs["sase_saptamani"].pana_la))


def test_3_training_de_doua_zile() -> None:
    m = _m()
    start = _z("2027-01-12T07:00:00Z")
    assert m.momentul_deschis(_z("2027-01-12T14:00:00Z"), start, 2, False) is None
    dupa, sase = _dupa_si_sase("2027-01-12T07:00:00Z", 2)
    assert dupa == (_z("2027-01-13T14:00:00Z"), _z("2027-01-20T22:00:00Z"))
    assert sase == (_z("2027-02-23T22:00:00Z"), _z("2027-03-02T22:00:00Z"))


def test_4_ora_de_vara_si_de_iarna() -> None:
    dupa, _ = _dupa_si_sase("2027-03-26T07:00:00Z", 1)  # 26 mar 2027, 09:00 RO (iarnă, +2)
    assert dupa == (_z("2027-03-26T14:00:00Z"), _z("2027-04-02T21:00:00Z"))
    dupa, sase = _dupa_si_sase("2027-10-29T06:00:00Z", 1)  # 29 oct 2027, 09:00 RO (vară, +3)
    assert dupa == (_z("2027-10-29T13:00:00Z"), _z("2027-11-05T22:00:00Z"))
    assert sase == (_z("2027-12-09T22:00:00Z"), _z("2027-12-16T22:00:00Z"))


def test_4b_exemplele_ci_279_4() -> None:
    m = _m()
    # start după miezul nopții: data UTC (12 ian) diferă de data din România (13 ian)
    start = _z("2027-01-12T23:30:00Z")
    fs = {f.moment: f for f in m.ferestrele(start, 1, True)}
    assert (fs["inainte"].de_la, fs["inainte"].pana_la) == (None, start)
    assert (fs["dupa"].de_la, fs["dupa"].pana_la) == (
        _z("2027-01-13T14:00:00Z"), _z("2027-01-20T22:00:00Z"))
    assert (fs["sase_saptamani"].de_la, fs["sase_saptamani"].pana_la) == (
        _z("2027-02-23T22:00:00Z"), _z("2027-03-02T22:00:00Z"))
    # chiar în zilele schimbării orei din 2027
    dupa, sase = _dupa_si_sase("2027-03-28T06:00:00Z", 1)
    assert dupa == (_z("2027-03-28T13:00:00Z"), _z("2027-04-04T21:00:00Z"))
    assert sase == (_z("2027-05-08T21:00:00Z"), _z("2027-05-15T21:00:00Z"))
    dupa, sase = _dupa_si_sase("2027-10-31T07:00:00Z", 1)
    assert dupa == (_z("2027-10-31T14:00:00Z"), _z("2027-11-07T22:00:00Z"))
    assert sase == (_z("2027-12-11T22:00:00Z"), _z("2027-12-18T22:00:00Z"))


def test_5_training_care_incepe_la_17() -> None:
    m = _m()
    start = _z("2027-01-12T15:00:00Z")  # 17:00 RO
    fs = {f.moment: f for f in m.ferestrele(start, 1, False)}
    assert fs["dupa"].de_la == start
    assert m.momentul_deschis(start, start, 1, False) == "dupa"


def test_6_niciodata_doua_momente_deodata() -> None:
    m = _m()
    for zile in (1, 2, 5):
        for ora in ("07:00", "15:00"):  # 09:00 și 17:00 RO
            for sase in (False, True):
                start = _z(f"2027-01-12T{ora}:00Z")
                acum = start - timedelta(days=1)
                while acum < start + timedelta(days=70):
                    assert len(m.momentele_deschise(acum, start, zile, sase)) <= 1, (
                        zile, ora, sase, acum)
                    acum += timedelta(minutes=15)


def test_7_valori_lipsa_si_gresite() -> None:
    m = _m()
    acum = _z("2027-01-12T10:00:00Z")
    assert m.ferestrele(None, 1, True) == []
    assert m.momentul_deschis(acum, None, 1, True) is None
    with pytest.raises(ValueError):
        m.ferestrele(datetime(2027, 1, 12, 9, 0), 1, False)  # fără fus
    for zile in (0, 6):
        with pytest.raises(ValueError):
            m.ferestrele(_z("2027-01-12T07:00:00Z"), zile, False)
    with pytest.raises(ValueError):
        m.momentul_deschis(datetime(2027, 1, 12, 9, 0), _z("2027-01-12T07:00:00Z"), 1, False)


def test_8_constantele() -> None:
    m = _m()
    assert m.ORA_DUPA == time(16, 0)
    assert m.ZILE_DUPA == 7
    assert m.ZIUA_SASE_SAPTAMANI == 42
    assert m.ZILE_SASE_SAPTAMANI == 7
    assert m.FUS == ZoneInfo("Europe/Bucharest")
