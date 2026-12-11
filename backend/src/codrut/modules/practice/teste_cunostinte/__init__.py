"""Testul de cunoștințe ca date — plicul 279 (C2-P1).

Un test = întrebările unui curs, o versiune, încărcate octet cu octet dintr-un fișier JSON aprobat
de Andrei (forma în plicul 279 §2). Aici nu se reformulează și nu se „curăță” niciun text: un
fișier care nu are exact forma cerută e refuzat, iar nimic nu se scrie.

Încărcarea scrie cu `sa.table(...)` declarat aici, NU cu clasele din `models.py`, ca o migrare de
date (C2-P1b) să o poată chema fără să depindă de cum arată modelele mai târziu.
"""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from datetime import UTC, datetime
from typing import Any

import sqlalchemy as sa

# setul nou: 10 sau 20 pe curs, mesajul din 6 dec 11:11
INTREBARI_MIN = 10
INTREBARI_MAX = 20
CORECTE_MIN = 1
CORECTE_MAX = 2
LITERE = ("a", "b", "c", "d")
# plicul 281: testul aprobat pe 16 sept are 12 întrebări cu 3 variante
VARIANTE_PERMISE = (LITERE[:3], LITERE)
CHEI_SUS = ("curs", "versiune", "titlu", "aprobare", "intrebari")
CHEI_INTREBARE_OBLIGATORII = ("nr", "text", "variante", "corecte")
CHEI_INTREBARE = (*CHEI_INTREBARE_OBLIGATORII, "explicatie")
_CURS = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")


class TestInvalid(ValueError):  # noqa: N818 — numele cerut de plic
    """Fișierul testului nu are forma cerută; nu se scrie nimic."""

    __test__ = False  # nu e un test pytest


def _fara_chei_repetate(perechi: list[tuple[str, Any]]) -> dict[str, Any]:
    obiect: dict[str, Any] = {}
    for cheie, valoare in perechi:
        if cheie in obiect:
            raise TestInvalid(f"cheia „{cheie}” apare de două ori")
        obiect[cheie] = valoare
    return obiect


def _int(x: Any) -> bool:
    return type(x) is int  # `bool` și `float` nu trec


def _text(x: Any, unde: str, maxim: int | None = None) -> None:
    if not isinstance(x, str) or not x.strip():
        raise TestInvalid(f"{unde}: textul lipsește sau e gol")
    if x != x.strip():
        raise TestInvalid(f"{unde}: textul are spații la început sau la sfârșit")
    if maxim is not None and len(x) > maxim:
        raise TestInvalid(f"{unde}: textul are peste {maxim} de caractere")


def valideaza_testul(continut: bytes) -> dict[str, Any]:
    """Regulile din plicul 279 §2. Întoarce obiectul citit; ridică `TestInvalid`."""
    if continut.startswith(b"\xef\xbb\xbf"):
        raise TestInvalid("fișierul începe cu BOM")
    try:
        sir = continut.decode("utf-8", errors="strict")
    except UnicodeDecodeError as e:
        raise TestInvalid("fișierul nu e UTF-8") from e
    try:
        d = json.loads(sir, object_pairs_hook=_fara_chei_repetate)
    except json.JSONDecodeError as e:
        raise TestInvalid("fișierul nu e JSON valid") from e
    if not isinstance(d, dict):
        raise TestInvalid("fișierul trebuie să fie un obiect JSON")
    if sorted(d) != sorted(CHEI_SUS):
        raise TestInvalid(f"cheile de sus trebuie să fie exact: {', '.join(CHEI_SUS)}")
    curs = d["curs"]
    if not isinstance(curs, str) or len(curs) > 100 or not _CURS.fullmatch(curs):
        raise TestInvalid("„curs” trebuie să fie litere mici, cifre și cratime, cel mult 100")
    if not _int(d["versiune"]) or d["versiune"] < 1:
        raise TestInvalid("„versiune” trebuie să fie un număr întreg ≥ 1")
    _text(d["titlu"], "titlu", 255)
    if not isinstance(d["aprobare"], str) or not d["aprobare"]:
        raise TestInvalid("„aprobare” lipsește sau e goală")
    intrebari = d["intrebari"]
    if not isinstance(intrebari, list) or not INTREBARI_MIN <= len(intrebari) <= INTREBARI_MAX:
        raise TestInvalid(f"testul trebuie să aibă între {INTREBARI_MIN} și {INTREBARI_MAX} "
                          "întrebări")
    for i, q in enumerate(intrebari, start=1):
        if not isinstance(q, dict):
            raise TestInvalid(f"întrebarea {i} nu e un obiect")
        if any(k not in q for k in CHEI_INTREBARE_OBLIGATORII) or any(
            k not in CHEI_INTREBARE for k in q
        ):
            raise TestInvalid(f"întrebarea {i}: cheile nu sunt cele cerute")
        if not _int(q["nr"]) or q["nr"] != i:
            raise TestInvalid(f"întrebarea {i}: „nr” trebuie să fie {i}")
        _text(q["text"], f"întrebarea {i}")
        variante = q["variante"]
        if not isinstance(variante, dict) or tuple(variante) not in VARIANTE_PERMISE:
            raise TestInvalid(f"întrebarea {i}: variantele trebuie să fie a, b, c sau "
                              "a, b, c, d, în ordinea asta")
        for litera in variante:
            _text(variante[litera], f"întrebarea {i}, varianta {litera}")
        if len(set(variante.values())) != len(variante):
            raise TestInvalid(f"întrebarea {i}: două variante sunt identice")
        corecte = q["corecte"]
        if (
            not isinstance(corecte, list)
            or not CORECTE_MIN <= len(corecte) <= CORECTE_MAX
            or any(c not in variante for c in corecte)
            or len(set(corecte)) != len(corecte)
            or corecte != sorted(corecte)
        ):
            raise TestInvalid(f"întrebarea {i}: „corecte” trebuie să fie 1 sau 2 litere "
                              "distincte dintre variantele întrebării, în ordine alfabetică")
        if "explicatie" in q and q["explicatie"] is not None:
            _text(q["explicatie"], f"întrebarea {i}, explicația")
    return d


def _tabelele() -> tuple[sa.TableClause, sa.TableClause, sa.TableClause]:
    teste = sa.table(
        "practice_knowledge_tests",
        sa.column("id", sa.Uuid()),
        sa.column("course_key", sa.String()),
        sa.column("version", sa.Integer()),
        sa.column("title", sa.String()),
        sa.column("approval_note", sa.Text()),
        sa.column("source_sha256", sa.String()),
        sa.column("question_count", sa.Integer()),
        sa.column("is_active", sa.Boolean()),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    intrebari = sa.table(
        "practice_knowledge_questions",
        sa.column("id", sa.Uuid()),
        sa.column("test_id", sa.Uuid()),
        sa.column("order_index", sa.Integer()),
        sa.column("text", sa.Text()),
        sa.column("explanation", sa.Text()),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    variante = sa.table(
        "practice_knowledge_options",
        sa.column("id", sa.Uuid()),
        sa.column("question_id", sa.Uuid()),
        sa.column("letter", sa.String()),
        sa.column("text", sa.Text()),
        sa.column("is_correct", sa.Boolean()),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    return teste, intrebari, variante


def incarca_testul(conexiune: sa.engine.Connection, continut: bytes) -> str:
    """Validează și încarcă testul, în tranzacția primită. Întoarce „nou” sau „exista”.

    Aceiași octeți încă o dată → „exista” (nimic scris, nicio activare). Același curs și aceeași
    versiune cu alt conținut, sau o versiune nu mai mare decât maximul cursului → `TestInvalid`.
    """
    d = valideaza_testul(continut)
    sha = hashlib.sha256(continut).hexdigest()
    teste, intrebari, variante = _tabelele()
    if conexiune.execute(
        sa.select(teste.c.id).where(teste.c.source_sha256 == sha)
    ).first() is not None:
        return "exista"
    curs, versiune = d["curs"], d["versiune"]
    if conexiune.execute(
        sa.select(teste.c.id).where(teste.c.course_key == curs, teste.c.version == versiune)
    ).first() is not None:
        raise TestInvalid(f"„{curs}” versiunea {versiune} există deja, cu alt conținut")
    maxim = conexiune.execute(
        sa.select(sa.func.max(teste.c.version)).where(teste.c.course_key == curs)
    ).scalar()
    if maxim is not None and versiune <= maxim:
        raise TestInvalid(f"„{curs}”: versiunea {versiune} nu e mai mare decât {maxim}")
    acum = datetime.now(UTC)
    conexiune.execute(
        sa.update(teste).where(teste.c.course_key == curs).values(is_active=False, updated_at=acum)
    )
    test_id = uuid.uuid4()
    conexiune.execute(sa.insert(teste).values(
        id=test_id, course_key=curs, version=versiune, title=d["titlu"],
        approval_note=d["aprobare"], source_sha256=sha, question_count=len(d["intrebari"]),
        is_active=True, created_at=acum, updated_at=acum,
    ))
    for q in d["intrebari"]:
        q_id = uuid.uuid4()
        conexiune.execute(sa.insert(intrebari).values(
            id=q_id, test_id=test_id, order_index=q["nr"], text=q["text"],
            explanation=q.get("explicatie"), created_at=acum, updated_at=acum,
        ))
        conexiune.execute(sa.insert(variante), [
            {"id": uuid.uuid4(), "question_id": q_id, "letter": litera,
             "text": q["variante"][litera], "is_correct": litera in q["corecte"],
             "created_at": acum, "updated_at": acum}
            for litera in q["variante"]
        ])
    return "nou"
