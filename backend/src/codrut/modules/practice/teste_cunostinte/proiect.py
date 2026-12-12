"""Testul de cunoștințe al unui proiect — plicul 279 (C2-P1). Numai citire.

Versiunea fixată pe proiect (`knowledge_test_id`, o alege trainerul în setări sau se fixează la
primul test trimis) are întâietate; altfel, versiunea activă a cursului proiectului
(`objective_catalog`). O legătură spre alt curs nu trece pe tăcute.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from codrut.core.errors import DomainError
from codrut.modules.practice.models import PracticeKnowledgeTest, PracticeProgramSettings


async def testul_proiectului(
    session: AsyncSession, project_id: uuid.UUID
) -> PracticeKnowledgeTest | None:
    setari = (await session.execute(
        select(PracticeProgramSettings).where(PracticeProgramSettings.project_id == project_id)
    )).scalar_one_or_none()
    if setari is not None and setari.knowledge_test_id is not None and not setari.objective_catalog:
        raise DomainError(
            "Proiectul are un test fixat, dar nu are curs.",
            code="knowledge_test_without_course",
        )
    if setari is None or not setari.objective_catalog:
        return None
    if setari.knowledge_test_id is not None:
        test = await session.get(PracticeKnowledgeTest, setari.knowledge_test_id)
        if test is not None and test.course_key != setari.objective_catalog:
            raise DomainError(
                "Testul fixat pe proiect e al altui curs.",
                code="knowledge_test_course_mismatch",
            )
        return test
    return (await session.execute(
        select(PracticeKnowledgeTest).where(
            PracticeKnowledgeTest.course_key == setari.objective_catalog,
            PracticeKnowledgeTest.is_active.is_(True),
        )
    )).scalar_one_or_none()
