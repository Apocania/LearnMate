import asyncio
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from app.core.config import settings
from app.modules.assistant.schemas import AssistantMessageRequest
from app.modules.courses.schemas import CourseCreate, CourseUpdate, CourseChapterCreate, CourseChapterUpdate


@pytest.mark.parametrize("payload", [
  {"title": " ", "description": "valid"},
  {"title": "a" * 121, "description": "valid"},
  {"title": "valid", "description": "valid", "status": "arbitrary"},
  {"title": "valid", "description": "x" * 10001},
])
def test_course_creation_rejects_invalid_content(payload):
  with pytest.raises(ValidationError):
    CourseCreate(**payload)


@pytest.mark.parametrize("model,payload", [(CourseUpdate, {"title": None}), (CourseUpdate, {"status": None}),
  (CourseChapterUpdate, {"description": None}), (CourseChapterCreate, {"title": "Chapter", "sort_order": 0})])
def test_partial_updates_reject_null_and_invalid_positions(model, payload):
  with pytest.raises(ValidationError):
    model(**payload)
  assert CourseUpdate().model_dump(exclude_unset=True) == {}
  assert CourseChapterUpdate(description="").model_dump(exclude_unset=True) == {"description": ""}


@pytest.mark.parametrize("payload", [{"content": " "}, {"content": "x" * 8001}, {"content": "valid", "mode": "unknown"}])
def test_assistant_requests_have_bounds(payload):
  with pytest.raises(ValidationError):
    AssistantMessageRequest(**payload)


def test_production_startup_checks_schema_without_auto_ddl(monkeypatch):
  from app.main import app, lifespan
  check = Mock()
  initialize = Mock(side_effect=AssertionError("must not create or alter production tables"))
  monkeypatch.setattr(settings, "app_env", "production")
  monkeypatch.setattr("app.main.assert_schema_current", check)
  monkeypatch.setattr("app.main.init_db", initialize)
  async def start():
    async with lifespan(app):
      pass
  asyncio.run(start())
  check.assert_called_once()
  initialize.assert_not_called()
