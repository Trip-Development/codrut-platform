"""Plicul 296: vocea gata de live — o singură reîmprospătare a cheilor, 503 imediat când
pregătirea a renunțat, literele nenumărate în jurnal.

Google e FALS (`httpx.MockTransport` care numără cererile), redis e fals (`RedisFals` din
`test_voce_ruta.py`), sunetul se păstrează în `tmp_path`. Zero apeluri adevărate. Testele i2–i5
cheamă direct serviciul, ca `test_l1` din `test_voce_278c.py` (CI-296-2). Toate textele sunt
inventate.
"""

from __future__ import annotations

import asyncio
import hashlib
import importlib
import logging
import threading
import time

import httpx
import pytest

from test_voce_ruta import TOKEN, GoogleFals, RedisFals, setari_vocii

CHARON = "ro-RO-Chirp3-HD-Charon"
OM = "om-296"
TEXT = "Ai cerut limpede un termen pentru raport și ai spus ce urmează, fără reproșuri."
LACAT = "codrut:voce:lacat:"


def _voce():
    return importlib.import_module("codrut.modules.practice.voce")


def _serviciul(s, redis, google):
    voce = _voce()
    clientul = voce.ClientulVocii(
        s, client=httpx.AsyncClient(transport=httpx.MockTransport(google)), token=TOKEN
    )
    return voce.ServiciulVocii(s, redis, clientul)


def _cheie(text: str = TEXT, voce: str = CHARON) -> str:
    return hashlib.sha256(f"{voce}\n{text}".encode()).hexdigest()


# ---- i1: cheile se reîmprospătează o singură dată, chiar cu două fire deodată ----


class _CheiFalse:
    def __init__(self) -> None:
        self.valid = False
        self.token: str | None = None
        self.reimprospatari = 0
        self._numarator = threading.Lock()

    def refresh(self, request) -> None:
        with self._numarator:
            self.reimprospatari += 1
        time.sleep(0.2)
        self.token = "token-inventat-296"  # noqa: S105 — inventat, nu e o cheie
        self.valid = True


def test_i1_o_singura_reimprospatare(monkeypatch) -> None:
    voce = _voce()
    chei = _CheiFalse()
    monkeypatch.setattr(voce, "_cheile", lambda cale: chei)
    rezultate: list[str] = []
    bariera = threading.Barrier(2)

    def fir() -> None:
        bariera.wait()
        rezultate.append(voce._token_sync("/cale/inventata.json"))

    fire = [threading.Thread(target=fir) for _ in range(2)]
    for f in fire:
        f.start()
    for f in fire:
        f.join(timeout=5)
    assert chei.reimprospatari == 1, f"refresh chemat de {chei.reimprospatari} ori"
    assert rezultate == ["token-inventat-296", "token-inventat-296"]


# ---- i2: pregătirea a renunțat fără fișier → 503 imediat, nu după tot timpul ----


async def test_i2_renuntarea_se_vede_imediat(tmp_path) -> None:
    voce = _voce()
    s = setari_vocii(tmp_path, tts_timeout_seconds=5)
    redis, google = RedisFals(), GoogleFals()
    redis.valori[LACAT + _cheie()] = "al-altcuiva"

    async def renunta() -> None:
        await asyncio.sleep(0.5)
        redis.valori.pop(LACAT + _cheie(), None)

    sarcina = asyncio.create_task(renunta())
    inceput = time.monotonic()
    with pytest.raises(voce.VoceIndisponibila) as eroare:
        await _serviciul(s, redis, google).fisier_audio(OM, CHARON, TEXT)
    durata = time.monotonic() - inceput
    await sarcina
    print(f"i2 durata={durata:.2f}s motiv={eroare.value.motiv}")
    assert eroare.value.motiv == "ocupat"
    assert durata < 2, f"503 abia după {durata:.2f} s"
    assert google.cereri == []
    assert await voce.litere_folosite(redis, OM) == {"zi": 0, "luna": 0, "om": 0}


# ---- i3 (pază): celălalt scrie fișierul, apoi eliberează → 200 din păstrare ----


async def test_i3_fisierul_aparut_e_luat(tmp_path) -> None:
    s = setari_vocii(tmp_path, tts_timeout_seconds=5)
    redis, google = RedisFals(), GoogleFals()
    redis.valori[LACAT + _cheie()] = "al-altcuiva"
    dosar = tmp_path / "tts"
    dosar.mkdir(parents=True, exist_ok=True)

    async def termina() -> None:
        await asyncio.sleep(0.5)
        (dosar / f"{_cheie()}.mp3").write_bytes(b"ID3-fals-296")
        redis.valori.pop(LACAT + _cheie(), None)

    sarcina = asyncio.create_task(termina())
    inceput = time.monotonic()
    fisier, din_pastrare, platite = await _serviciul(s, redis, google).fisier_audio(
        OM, CHARON, TEXT
    )
    durata = time.monotonic() - inceput
    await sarcina
    print(f"i3 durata={durata:.2f}s")
    assert fisier.read_bytes() == b"ID3-fals-296"
    assert (din_pastrare, platite) == (True, 0)
    assert google.cereri == []


# ---- i4: redis cade numai la numărare → sunetul pleacă, literele se văd în jurnal ----


class _RedisCadeLaNumarare(RedisFals):
    async def incrby(self, cheie, n):
        from redis.exceptions import ConnectionError as RedisConnectionError

        raise RedisConnectionError("redis fals căzut la numărare")


async def test_i4_literele_nenumarate_in_jurnal(tmp_path, caplog) -> None:
    caplog.set_level(logging.INFO, logger="codrut.modules.practice.voce")
    s = setari_vocii(tmp_path)
    redis, google = _RedisCadeLaNumarare(), GoogleFals()
    fisier, din_pastrare, platite = await _serviciul(s, redis, google).fisier_audio(
        OM, CHARON, TEXT
    )
    assert fisier.read_bytes() == b"ID3-fals"
    assert (din_pastrare, platite) == (False, len(TEXT))
    asteptat = f"practice_voce_contoare rezultat=nescrise litere={len(TEXT)}"
    avertismente = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert avertismente.count(asteptat) == 1, avertismente
    jurnal = caplog.text
    for i in range(0, len(TEXT) - 19, 20):
        assert TEXT[i : i + 20] not in jurnal
    assert TOKEN not in jurnal


# ---- i5 (pază): redis cade la citirea lacătului în așteptare → tot 503 ----


class _RedisCadeLaLacat(RedisFals):
    async def get(self, cheie):
        if cheie.startswith(LACAT):
            from redis.exceptions import ConnectionError as RedisConnectionError

            raise RedisConnectionError("redis fals căzut la lacăt")
        return await super().get(cheie)


async def test_i5_redis_cazut_in_asteptare(tmp_path) -> None:
    voce = _voce()
    s = setari_vocii(tmp_path, tts_timeout_seconds=5)
    redis, google = _RedisCadeLaLacat(), GoogleFals()
    redis.valori[LACAT + _cheie()] = "al-altcuiva"
    inceput = time.monotonic()
    with pytest.raises(voce.VoceIndisponibila) as eroare:
        await _serviciul(s, redis, google).fisier_audio(OM, CHARON, TEXT)
    durata = time.monotonic() - inceput
    print(f"i5 durata={durata:.2f}s motiv={eroare.value.motiv}")
    assert google.cereri == []
