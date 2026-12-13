"""Când e deschis testul de cunoștințe — plicul 279 (C2-P1). Funcții pure, fără bază.

Hotărârile lui Andrei din 6 dec ([chestionar-cand] 11:06; răspunsurile de la 11:31):
- „înainte” se închide la ora de început a trainingului;
- „după” se deschide la 16:00 (ora României) în ULTIMA zi a trainingului și ține încă 7 zile;
- „la 6 săptămâni” — opțiune pe proiect, oprită implicit — ține 7 zile din a 42-a zi de după
  ultima zi.
Toate orele se socotesc în ora României și se dau în UTC; o fereastră e `[de_la, pana_la)`.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

FUS = ZoneInfo("Europe/Bucharest")
ORA_DUPA = time(16, 0)
ZILE_DUPA = 7
ZIUA_SASE_SAPTAMANI = 42
ZILE_SASE_SAPTAMANI = 7
ZILE_MIN, ZILE_MAX = 1, 5

INAINTE = "inainte"
DUPA = "dupa"
SASE_SAPTAMANI = "sase_saptamani"


@dataclass(frozen=True)
class Fereastra:
    moment: str
    de_la: datetime | None  # None = fără margine de jos
    pana_la: datetime


def _cu_fus(x: datetime, nume: str) -> datetime:
    if x.tzinfo is None or x.utcoffset() is None:
        raise ValueError(f"{nume} trebuie să aibă fus orar")
    return x.astimezone(UTC)


def _local(zi: date, ora: time) -> datetime:
    return datetime.combine(zi, ora, FUS).astimezone(UTC)


def ferestrele(
    training_starts_at: datetime | None, training_days: int, sase_saptamani: bool
) -> list[Fereastra]:
    if training_starts_at is None:
        return []
    start = _cu_fus(training_starts_at, "ora de început")
    if not ZILE_MIN <= training_days <= ZILE_MAX:
        raise ValueError(f"trainingul ține între {ZILE_MIN} și {ZILE_MAX} zile")
    ultima_zi = start.astimezone(FUS).date() + timedelta(days=training_days - 1)
    rez = [
        Fereastra(INAINTE, None, start),
        Fereastra(
            DUPA,
            max(_local(ultima_zi, ORA_DUPA), start),
            _local(ultima_zi + timedelta(days=ZILE_DUPA + 1), time(0, 0)),
        ),
    ]
    if sase_saptamani:
        prima = ultima_zi + timedelta(days=ZIUA_SASE_SAPTAMANI)
        rez.append(Fereastra(
            SASE_SAPTAMANI,
            _local(prima, time(0, 0)),
            _local(prima + timedelta(days=ZILE_SASE_SAPTAMANI), time(0, 0)),
        ))
    return rez


def momentele_deschise(
    acum: datetime,
    training_starts_at: datetime | None,
    training_days: int,
    sase_saptamani: bool,
) -> list[str]:
    acum = _cu_fus(acum, "acum")
    return [
        f.moment
        for f in ferestrele(training_starts_at, training_days, sase_saptamani)
        if (f.de_la is None or f.de_la <= acum) and acum < f.pana_la
    ]


def momentul_deschis(
    acum: datetime,
    training_starts_at: datetime | None,
    training_days: int,
    sase_saptamani: bool,
) -> str | None:
    deschise = momentele_deschise(acum, training_starts_at, training_days, sase_saptamani)
    return deschise[0] if deschise else None
