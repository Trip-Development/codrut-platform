import os

# Modelul, spus pe fata, INAINTE de orice import de-al aplicatiei — plicul 114, pasul 2.
#
# `core/database.py` construieste setarile LA IMPORT, iar acest conftest il trage dupa el prin
# `codrut.modules.forms.models`. Deci, in ziua in care modelul devine obligatoriu (pasul 3), o
# valoare lipsa nu pica un test: omoara COLECTAREA, si nu porneste niciunul din cele 1.242.
# Aici e singurul loc din care se poate spune inainte sa fie prea tarziu.
#
# `setdefault`: cine ruleaza suita cu alt model in mediu isi pastreaza alegerea.
os.environ.setdefault("CODRUT_VERTEX_ACTOR_MODEL", "gemini-3.8-flash")
os.environ.setdefault("CODRUT_VERTEX_EVALUATOR_MODEL", "gemini-3.8-flash")
# plicul 298: suita rulează cu „O replică pe zi” aprinsă, ca proba; implicitul oprit (live) îl
# păzește test_replica_zilei_comutator_298.py::test_c0.
os.environ.setdefault("CODRUT_REPLICA_ZILEI_ENABLED", "true")

import uuid
from collections.abc import Callable

import pytest

from codrut.core.config import get_settings
from codrut.modules.forms.models import QuestionnaireDefinition


@pytest.fixture(autouse=True)
def isolate_local_auth_bypass(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("CODRUT_LOCAL_AUTH_BYPASS", raising=False)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
async def cleanup_db_engine():
    yield
    from codrut.core.database import engine

    await engine.dispose()


@pytest.fixture
def questionnaire_definition_factory() -> Callable[[str], QuestionnaireDefinition]:
    def build(key: str) -> QuestionnaireDefinition:
        version = 10_000 + int.from_bytes(uuid.uuid4().bytes[:4], "big") % 1_000_000_000
        return QuestionnaireDefinition(
            id=uuid.uuid4(),
            key=key,
            version=version,
            title=f"Synthetic {key}",
            description="Synthetic test definition.",
            schema={
                "key": key,
                "version": version,
                "title": f"Synthetic {key}",
                "audience": "participant",
                "sections": [],
            },
            feedback_policy={},
            trainer_visibility_policy={"raw_responses": "hidden"},
            content_checksum=uuid.uuid4().hex * 2,
            active=True,
        )

    return build
