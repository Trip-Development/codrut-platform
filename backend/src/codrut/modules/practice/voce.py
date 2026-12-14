"""Conversația cu voce, partea A — plicul 278-A.

Vocile Google Chirp 3 HD, la adresa UE (`eu-texttospeech.googleapis.com`), cu aceleași chei ca la
Vertex. Hotărârile lui Andrei (6 dec): profesorul și Cody vorbesc cu Charon; personajele bărbați
cu Puck (plicul 278-C, 8 dec), femeile cu Aoede și Despina, pe rând, după locul prenumelui în
lista lui (locul 1, 3, 5, 7, 9 = Aoede); un prenume care nu e în listă = fără voce. Textul de
pe ecran rămâne neatins: vocea e un strat în plus, iar serverul hotărăște ce se citește (lista
`voce` din răspunsuri).

Ce NU face: nu scrie nimic în bază, nu trimite textul nicăieri în afară de Google, nu scrie în
jurnal textul, tokenul sau cine e omul, nu reîncearcă la Google, nu păstrează sunetul mai mult de
`tts_cache_ore` (iar dosarul nu e pe volum: dispare la fiecare deploy).
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import hashlib
import logging
import os
import re
import threading
import time
import unicodedata
import uuid
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import httpx
from redis.asyncio import Redis
from redis.exceptions import RedisError

from codrut.core.config import Settings, get_settings
from codrut.modules.practice.prompts import NUME_BARBATI as BARBATI
from codrut.modules.practice.prompts import NUME_FEMEI as FEMEI

logger = logging.getLogger(__name__)

__all__ = ["BARBATI", "FEMEI"]

VOCE_PROFESOR = "ro-RO-Chirp3-HD-Charon"
VOCE_BARBAT = "ro-RO-Chirp3-HD-Puck"
VOCI_FEMEI = ("ro-RO-Chirp3-HD-Aoede", "ro-RO-Chirp3-HD-Despina")

DESPARTITOR = "\n\n***\n\n"
MAX_BUCATI_SCENA = 6
MAX_OCTETI = 4800  # o cerere Google primește cel mult 5.000 de octeți (CI-278A-9)
ORA_ROMANIEI = ZoneInfo("Europe/Bucharest")
ASCULTA_SECUNDE = 600  # plicul 278-C: „omul ascultă acum” = a cerut o bucată în ultimele 10 minute

# ---- curățarea și alegerea vocii (aceleași rezultate ca anexa 1 a plicului) ----

_SCOR = re.compile(r"\[[^\]\n]*Scor[^\]\n]*\]|\[\s*\]")
_SEMNATURA = re.compile(r"\s*—\s*Cody\s*$")
_EMOJI = re.compile("[\U0001f000-\U0001faff☀-➿️‍]")
_TITLU = re.compile(r"^#+\s*", re.M)
_CUVANT = r"[A-ZĂÂÎȘȚ][a-zăâîșț]+(?:-[A-ZĂÂÎȘȚ][a-zăâîșț]+)?"
_NUME = re.compile(r"^(" + _CUVANT + r")(?:\s+" + _CUVANT + r"){0,2}\s*:\s*")


def curata(text: str) -> str:
    """Textul afișat, fără marcajele care nu se citesc (scorul, asteriscurile, emoji, semnătura)."""
    t = unicodedata.normalize("NFC", text or "")
    t = _SCOR.sub("", t)
    t = t.replace("*", "").replace("_", "")
    t = _SEMNATURA.sub("", t)
    t = _EMOJI.sub("", t)
    t = _TITLU.sub("", t)
    t = "\n".join(re.sub(r"[ \t]+", " ", rand).strip() for rand in t.split("\n"))
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


def vocea_profesorului(text_evaluator: str) -> tuple[str | None, str]:
    t = curata(text_evaluator)
    return (VOCE_PROFESOR, t) if t else (None, "")


def vocea_personajului(text_actor: str) -> tuple[str | None, str]:
    """(vocea, textul de citit) sau (None, "") când prenumele nu e în listă."""
    t = curata(text_actor)
    m = _NUME.match(t)
    if not m:
        return None, ""
    prenume = m.group(1)
    if prenume in BARBATI:
        voce = VOCE_BARBAT
    elif prenume in FEMEI:
        voce = VOCI_FEMEI[FEMEI.index(prenume) % 2]
    else:
        return None, ""
    rest = t[m.end() :].strip()
    if len(rest) >= 2 and rest[0] in '„"' and rest[-1] in '”"':
        rest = rest[1:-1].strip()
    return (voce, rest) if rest else (None, "")


# ---- bucățile unei replici (aceleași rezultate ca anexa 2 a plicului) ----


@dataclass(frozen=True)
class Bucata:
    rol: str  # „scena” | „personaj” | „profesor”
    voce: str
    text: str


def _incape(text: str, max_litere: int) -> bool:
    return len(text) <= max_litere and len(text.encode("utf-8")) <= MAX_OCTETI


def _e_replica(rand: str) -> bool:
    return rand[:1] in ("„", '"')


def _incepe_cu_prenume_din_lista(rand: str) -> bool:
    """Plicul 278-C: primul cuvânt al rândului (litere și „-”) e un prenume din listă, oricum
    scris."""
    cuvant = ""
    for c in rand:
        if not (c.isalpha() or c == "-"):
            break
        cuvant += c
    nume = "-".join(parte.capitalize() for parte in cuvant.split("-"))
    return bool(cuvant) and (nume in FEMEI or nume in BARBATI)


def _replica_stramba(rand: str) -> bool:
    """Plicul 278-C: un prenume din listă cu „:” sau ghilimele, nerecunoscut ca personaj = fără voce
    (altfel ar fi citit ca scenă, cu Charon: o femeie ar primi voce de bărbat)."""
    return _incepe_cu_prenume_din_lista(rand) and (":" in rand or "„" in rand or '"' in rand)


def bucatile_scenei(text_actor: str | None, max_litere: int = 3000) -> list[Bucata]:
    """Scena și personajele, pe rânduri, în ordine; rândurile vecine cu aceeași voce se unesc."""
    bucati: list[list[Any]] = []
    for rand in curata(text_actor or "").split("\n"):
        rand = rand.strip()
        if not rand:
            continue
        m = _NUME.match(rand)
        if m:
            voce, citit = vocea_personajului(rand)
            rest = rand[m.end() :].strip()
            if voce:
                rol = "personaj"
            elif not rest or _e_replica(rest):
                continue  # nume din afara listei sau gol: fără voce
            elif _replica_stramba(rand):
                continue
            else:
                rol, voce, citit = "scena", VOCE_PROFESOR, rand
        elif _e_replica(rand):
            continue  # replică fără nume: nu știm cine vorbește
        elif _replica_stramba(rand):
            continue
        else:
            rol, voce, citit = "scena", VOCE_PROFESOR, rand
        if bucati and bucati[-1][0] == rol and bucati[-1][1] == voce:
            bucati[-1][2].append(citit)
        else:
            bucati.append([rol, voce, [citit]])
    gata = [Bucata(r, v, "\n".join(x)) for r, v, x in bucati]
    return [b for b in gata if _incape(b.text, max_litere)][:MAX_BUCATI_SCENA]


def bucatile_replicii(
    text: str | None,
    text_actor: str | None,
    text_evaluator: str | None,
    evaluare_stare: str | None,
    max_litere: int = 3000,
) -> list[Bucata]:
    """Toate bucățile unei replici a lui Cody: scena (cu personajele), apoi profesorul."""
    if text_actor is None and text_evaluator is None:
        parti = (text or "").split(DESPARTITOR, 1)
        scena, profesor = parti[0], (parti[1] if len(parti) > 1 else "")
    else:
        scena, profesor = text_actor or "", text_evaluator or ""
    bucati = bucatile_scenei(scena, max_litere)
    if evaluare_stare in (None, "gata"):
        voce, citit = vocea_profesorului(profesor)
        if voce and _incape(citit, max_litere):
            bucati.append(Bucata("profesor", voce, citit))
    return bucati


def bucatile_randului(turn: Any, settings: Settings) -> list[Bucata]:
    """Bucățile unui rând din `practice_turns`, fără rețea; `[]` cu vocea oprită."""
    if not settings.tts_enabled or turn.role != "actor":
        return []
    return bucatile_replicii(
        turn.text,
        turn.text_actor,
        turn.text_evaluator,
        turn.evaluare_stare,
        settings.tts_max_litere,
    )


def bucatile_textului_zilei(teacher_text: str, in_lucru: bool, settings: Settings) -> list[Bucata]:
    if not settings.tts_enabled or in_lucru:
        return []
    voce, citit = vocea_profesorului(teacher_text)
    if voce is None or not _incape(citit, settings.tts_max_litere):
        return []
    return [Bucata("profesor", voce, citit)]


def bucatile_replicii_zilei(reply: Any, in_lucru: bool, settings: Settings) -> list[Bucata]:
    """La „O replică pe zi” se citește numai răspunsul profesorului: `[]` sau o bucată."""
    return bucatile_textului_zilei(reply.teacher_text, in_lucru, settings)


def cu_vocea(rand: Any, settings: Settings | None = None):
    """`PracticeTurnResponse` cu lista `voce` (rolurile bucăților, în ordinea `nr`)."""
    from codrut.modules.practice.schemas import PracticeTurnResponse

    raspuns = PracticeTurnResponse.model_validate(rand)
    raspuns.voce = [b.rol for b in bucatile_randului(rand, settings or get_settings())]
    return raspuns


def cu_vocea_zilei(stare: dict, settings: Settings | None = None):
    """`PracticeDailyReplyResponse` cu lista `voce` la replica de azi (din textul profesorului)."""
    from codrut.modules.practice.schemas import PracticeDailyReplyResponse

    raspuns = PracticeDailyReplyResponse(**stare)
    if raspuns.azi is not None:
        raspuns.azi.voce = [
            b.rol
            for b in bucatile_textului_zilei(
                raspuns.azi.raspuns, raspuns.azi.in_lucru, settings or get_settings()
            )
        ]
    return raspuns


# ---- Google: o cerere, fără reîncercare ----


class VoceIndisponibila(Exception):
    def __init__(self, motiv: str) -> None:
        super().__init__(motiv)
        self.motiv = motiv


class LimitaAtinsa(Exception):
    pass


_LACAT_CHEI = threading.Lock()  # plicul 296: cheile se reîmprospătează o singură dată deodată


@lru_cache(maxsize=4)
def _cheile(cale: str):
    """Cheile Google, încărcate o singură dată pe proces (CI-278A-8)."""
    from google.oauth2 import service_account

    if not Path(cale).is_file():
        raise VoceIndisponibila("chei")
    return service_account.Credentials.from_service_account_file(
        cale, scopes=["https://www.googleapis.com/auth/cloud-platform"]
    )


def _token_sync(cale: str) -> str:
    from codrut.modules.practice.generation_provider import HttpxAuthRequest

    try:
        credentials = _cheile(cale)
        with _LACAT_CHEI:  # plicul 296: al doilea fir vede cheia proaspătă
            if not credentials.valid:
                credentials.refresh(HttpxAuthRequest())
    except VoceIndisponibila:
        raise
    except Exception as exc:
        raise VoceIndisponibila("chei") from exc
    if not credentials.token:
        raise VoceIndisponibila("chei")
    return credentials.token


class ClientulVocii:
    def __init__(
        self,
        settings: Settings,
        client: httpx.AsyncClient | None = None,
        token: str | None = None,
    ) -> None:
        self.settings = settings
        self._client = client
        self._token = token

    async def sintetizeaza(self, text: str, voce: str) -> bytes:
        token = self._token or await asyncio.to_thread(
            _token_sync, self.settings.vertex_credentials_path
        )
        corp = {
            "input": {"text": text},
            "voice": {"languageCode": "ro-RO", "name": voce},
            "audioConfig": {"audioEncoding": "MP3"},
        }
        client = self._client or httpx.AsyncClient()
        try:
            r = await client.post(
                f"{self.settings.tts_endpoint}/v1/text:synthesize",
                json=corp,
                headers={"Authorization": f"Bearer {token}"},
                timeout=self.settings.tts_timeout_seconds,
            )
        except httpx.TimeoutException as exc:
            raise VoceIndisponibila("timp") from exc
        except httpx.HTTPError as exc:
            raise VoceIndisponibila("retea") from exc
        finally:
            if self._client is None:
                await client.aclose()
        if r.status_code != 200:
            raise VoceIndisponibila(str(r.status_code))
        try:
            return base64.b64decode(r.json()["audioContent"])
        except Exception as exc:
            raise VoceIndisponibila("raspuns") from exc


# ---- păstrarea, limitele, lacătul ----

_REDISURI: dict[str, Redis] = {}


def redis_al_procesului(settings: Settings) -> Redis:
    """Un singur client redis pe proces (ca la `core/rate_limit.py`)."""
    if settings.redis_url not in _REDISURI:
        _REDISURI[settings.redis_url] = Redis.from_url(settings.redis_url, decode_responses=True)
    return _REDISURI[settings.redis_url]


def _zi_si_luna(acum: datetime | None = None) -> tuple[str, str]:
    acum = (acum or datetime.now(ORA_ROMANIEI)).astimezone(ORA_ROMANIEI)
    return acum.strftime("%Y-%m-%d"), acum.strftime("%Y-%m")


def _chei_litere(cheie_om: str | None) -> tuple[str, str, str]:
    zi, luna = _zi_si_luna()
    return (
        f"codrut:voce:litere:om:{cheie_om}:{zi}",
        f"codrut:voce:litere:zi:{zi}",
        f"codrut:voce:litere:luna:{luna}",
    )


async def litere_folosite(redis: Any, cheie_om: str | None = None) -> dict[str, int]:
    om, zi, luna = _chei_litere(cheie_om)
    return {
        "zi": int(await redis.get(zi) or 0),
        "luna": int(await redis.get(luna) or 0),
        "om": int(await redis.get(om) or 0) if cheie_om is not None else 0,
    }


# Plicul 278-C: lacătul se eliberează atomic — se șterge numai dacă valoarea e încă a cererii.
_ELIBEREAZA = (
    "if redis.call('get', KEYS[1]) == ARGV[1] then "
    "return redis.call('del', KEYS[1]) else return 0 end"
)


class ServiciulVocii:
    def __init__(self, settings: Settings, redis: Any, clientul: ClientulVocii) -> None:
        self.settings = settings
        self.redis = redis
        self.clientul = clientul

    def _proaspat(self, fisier: Path) -> bool:
        try:
            return time.time() - fisier.stat().st_mtime < self.settings.tts_cache_ore * 3600
        except OSError:  # plicul 278-C (CI-278C-5): și dosarul care nu e dosar
            return False

    def _curatenie(self, dosar: Path) -> None:
        prag = time.time() - self.settings.tts_cache_ore * 3600
        fisiere = []
        for f in dosar.glob("*.mp3"):
            with contextlib.suppress(FileNotFoundError):
                st = f.stat()
                if st.st_mtime < prag:
                    f.unlink(missing_ok=True)
                else:
                    fisiere.append((st.st_mtime, st.st_size, f))
        total = sum(x[1] for x in fisiere)
        maxim = self.settings.tts_cache_max_mb * 1024 * 1024
        for _, marime, f in sorted(fisiere, key=lambda x: x[0]):
            if total <= maxim:
                break
            f.unlink(missing_ok=True)
            total -= marime

    async def fisier_audio(
        self, cheie_om: str, voce: str, text: str, *, rol: str = "-", jurnal: str = "practice_voce"
    ) -> tuple[Path, bool, int]:
        """(fișierul, din păstrare?, litere plătite acum). Un rând de jurnal, fără text."""
        inceput = time.monotonic()
        rezultat, din_pastrare = "ok", False
        try:
            fisier, din_pastrare, platite = await self._fisier_audio(cheie_om, voce, text)
            return fisier, din_pastrare, platite
        except LimitaAtinsa:
            rezultat = "limita"
            raise
        except VoceIndisponibila as exc:
            rezultat = f"indisponibil:{exc.motiv}"
            raise
        finally:
            logger.info(
                "%s rol=%s voce=%s litere=%d cache=%s ms=%d rezultat=%s",
                jurnal,
                rol,
                voce.rsplit("-", 1)[-1],
                len(text),
                "da" if din_pastrare else "nu",
                int((time.monotonic() - inceput) * 1000),
                rezultat,
            )

    async def _fisier_audio(self, cheie_om: str, voce: str, text: str) -> tuple[Path, bool, int]:
        cheie = hashlib.sha256(f"{voce}\n{text}".encode()).hexdigest()
        dosar = Path(self.settings.tts_cache_dir)
        fisier = dosar / f"{cheie}.mp3"
        if self._proaspat(fisier):
            return fisier, True, 0
        om, zi, luna = _chei_litere(cheie_om)
        try:
            folosit_om = int(await self.redis.get(om) or 0)
            folosit_zi = int(await self.redis.get(zi) or 0)
        except RedisError as exc:
            raise VoceIndisponibila("redis") from exc
        if (
            folosit_om + len(text) > self.settings.tts_litere_pe_om_pe_zi
            or folosit_zi + len(text) > self.settings.tts_litere_pe_zi_total
        ):
            raise LimitaAtinsa()
        lacat = f"codrut:voce:lacat:{cheie}"
        al_meu = uuid.uuid4().hex
        try:
            luat = await self.redis.set(
                lacat, al_meu, nx=True, ex=int(self.settings.tts_timeout_seconds) + 5
            )
        except RedisError as exc:
            raise VoceIndisponibila("redis") from exc
        if not luat:
            termen = time.monotonic() + self.settings.tts_timeout_seconds
            while time.monotonic() < termen:
                await asyncio.sleep(0.2)
                try:
                    inca_tinut = await self.redis.get(lacat)
                except RedisError as exc:
                    raise VoceIndisponibila("redis") from exc
                if self._proaspat(fisier):
                    return fisier, True, 0
                if not inca_tinut:
                    # plicul 296 (278-C obs. 2): celălalt a renunțat fără fișier → spunem acum
                    raise VoceIndisponibila("ocupat")
            raise VoceIndisponibila("ocupat")
        try:
            if self._proaspat(fisier):
                return fisier, True, 0
            sunet = await self.clientul.sintetizeaza(text, voce)
            temporar = dosar / f"{cheie}.{al_meu}.tmp"
            try:
                dosar.mkdir(parents=True, exist_ok=True)
                temporar.write_bytes(sunet)
                os.replace(temporar, fisier)
            except OSError as exc:  # plicul 278-C: discul dă 503, fără fișier rămas, fără litere
                with contextlib.suppress(OSError):
                    temporar.unlink(missing_ok=True)
                raise VoceIndisponibila("disc") from exc
            try:
                for k, ex in ((om, 3 * 86400), (zi, 3 * 86400), (luna, 40 * 86400)):
                    await self.redis.incrby(k, len(text))
                    await self.redis.expire(k, ex)
            except RedisError:  # plicul 296: literele nenumărate se pot aduna din jurnal
                logger.warning("practice_voce_contoare rezultat=nescrise litere=%d", len(text))
            self._curatenie(dosar)
            return fisier, False, len(text)
        finally:
            with contextlib.suppress(RedisError):
                await self.redis.eval(_ELIBEREAZA, 1, lacat, al_meu)


# ---- plicul 278-C: vocea notei pregătită pe server, numai pentru cine ascultă acum ----

_PREGATIRI: set[asyncio.Task] = set()


def cheie_asculta(cheie_om: str) -> str:
    return f"codrut:voce:asculta:{cheie_om}"


def pregateste_vocea_notei(
    settings: Settings,
    cheie_om: str | None,
    text_evaluator: str | None,
    *,
    redis: Any = None,
    clientul: ClientulVocii | None = None,
) -> asyncio.Task | None:
    """Pornește în fundal sunetul notei profesorului; întoarce sarcina sau None.

    Nu aruncă niciodată."""
    if not settings.tts_enabled or not cheie_om:
        return None
    bucati = [
        b
        for b in bucatile_replicii(None, "", text_evaluator, "gata", settings.tts_max_litere)
        if b.rol == "profesor"
    ]
    if not bucati:
        return None
    sarcina = asyncio.create_task(
        _pregateste(
            settings,
            cheie_om,
            bucati[0],
            redis if redis is not None else redis_al_procesului(settings),
            clientul if clientul is not None else ClientulVocii(settings),
        )
    )
    _PREGATIRI.add(sarcina)
    sarcina.add_done_callback(_PREGATIRI.discard)
    return sarcina


async def _pregateste(
    settings: Settings, cheie_om: str, bucata: Bucata, redis: Any, clientul: ClientulVocii
) -> None:
    try:
        try:
            asculta = await redis.get(cheie_asculta(cheie_om))
        except RedisError:
            logger.info("practice_voce_pregatita rol=profesor rezultat=indisponibil:redis")
            return
        if not asculta:
            logger.info("practice_voce_pregatita rol=profesor rezultat=sarit")
            return
        await ServiciulVocii(settings, redis, clientul).fisier_audio(
            cheie_om, bucata.voce, bucata.text, rol="profesor", jurnal="practice_voce_pregatita"
        )
    except (LimitaAtinsa, VoceIndisponibila):
        pass  # deja în jurnal, de `fisier_audio`
    except Exception:
        logger.warning("practice_voce_pregatita rol=profesor rezultat=eroare")


async def asteapta_pregatirile() -> None:
    """Așteaptă pregătirile în lucru — pentru teste și T2 (ca `asteapta_notele`)."""
    # plicul 290: numai sarcinile nefinalizate din bucla curentă (ca la 288); altfel bucla
    # nu se oprește când rămâne o sarcină de la o buclă închisă.
    bucla = asyncio.get_running_loop()
    while True:
        for sarcina in list(_PREGATIRI):
            if sarcina.done() or sarcina.get_loop() is not bucla:
                _PREGATIRI.discard(sarcina)
        if not _PREGATIRI:
            return
        await asyncio.gather(*list(_PREGATIRI), return_exceptions=True)
