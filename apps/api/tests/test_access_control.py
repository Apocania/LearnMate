"""Permission regressions with real SQLAlchemy repositories and isolated data."""
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.main import app
from app.modules.assistant.chat_service import AssistantChatService
from app.modules.assistant.models import AssistantMessage, AssistantSession, KnowledgeChunk
from app.modules.auth.dependencies import get_current_user, get_optional_current_user
from app.modules.auth.models import User
from app.modules.courses.models import Course
from app.modules.forum.models import ForumComment, ForumLike, ForumPost
from app.modules.forum.service import ForumService


@pytest.fixture
def data():
  engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
  Base.metadata.create_all(engine)
  with Session(engine, expire_on_commit=False) as db:
    users = {
      name: User(username=name, role=role, password_hash="unused")
      for name, role in [("student", "student"), ("other", "student"), ("owner", "mentor"), ("mentor", "mentor")]
    }
    db.add_all(users.values())
    db.flush()
    courses = {
      name: Course(title=name, description="test", teacher_id=users["owner"].id,
                   teacher_name="owner", status=course_status)
      for name, course_status in [("public", "published"), ("second", "published"), ("draft", "draft")]
    }
    db.add_all(courses.values())
    db.commit()
    yield SimpleNamespace(db=db, users=users, courses=courses)
  engine.dispose()


@pytest.fixture
def client(data):
  previous = app.dependency_overrides.copy()
  app.dependency_overrides[get_db] = lambda: data.db
  app.dependency_overrides[get_current_user] = lambda: data.users["student"]
  app.dependency_overrides[get_optional_current_user] = lambda: data.users["student"]
  with TestClient(app) as client:
    yield client
  app.dependency_overrides.clear()
  app.dependency_overrides.update(previous)


def row_count(data, model):
  return data.db.scalar(select(func.count()).select_from(model))


@pytest.mark.parametrize("path", ["messages", "messages/stream", "sessions", "sessions/current"])
@pytest.mark.parametrize("course", ["draft", "missing"])
def test_assistant_rejects_inaccessible_course_before_retrieval(data, client, monkeypatch, path, course):
  retrieve = Mock(side_effect=AssertionError("must not retrieve private content"))
  monkeypatch.setattr("app.modules.assistant.retrieval_service.RetrievalService.retrieve", retrieve)
  course_id = data.courses[course].id if course != "missing" else 9999
  url = f"/api/assistant/{path}"
  response = client.get(url, params={"course_id": course_id}) if path == "sessions/current" else client.post(
    url, json={"content": "test", "course_id": course_id}
  )
  assert response.status_code == 404
  assert response.headers["content-type"].startswith("application/json")
  assert row_count(data, AssistantSession) == 0
  assert row_count(data, AssistantMessage) == 0
  retrieve.assert_not_called()


@pytest.mark.parametrize("path", ["messages", "messages/stream", "sessions/current"])
@pytest.mark.parametrize("case,expected", [("foreign", 404), ("missing", 404), ("mismatch", 409), ("omitted_course", 409)])
def test_explicit_session_must_belong_to_user_and_course(data, client, monkeypatch, path, case, expected):
  service = AssistantChatService(data.db)
  user = data.users["other"] if case == "foreign" else data.users["student"]
  session = service.create_new_session(user, data.courses["public"].id)
  payload = {"content": "test", "session_id": 9999 if case == "missing" else session.id,
             "course_id": data.courses["second" if case == "mismatch" else "public"].id}
  if case == "omitted_course":
    payload.pop("course_id")
  retrieve = Mock(side_effect=AssertionError("must reject before retrieval"))
  monkeypatch.setattr("app.modules.assistant.retrieval_service.RetrievalService.retrieve", retrieve)
  url = f"/api/assistant/{path}"
  response = client.get(url, params=payload) if path == "sessions/current" else client.post(url, json=payload)
  assert response.status_code == expected
  assert response.headers["content-type"].startswith("application/json")
  assert row_count(data, AssistantSession) == 1
  assert row_count(data, AssistantMessage) == 0
  retrieve.assert_not_called()


@pytest.mark.parametrize("actor,allowed", [("student", False), ("mentor", False), ("owner", True)])
def test_draft_session_only_visible_to_owning_mentor(data, actor, allowed):
  service = AssistantChatService(data.db)
  if allowed:
    session = service.create_new_session(data.users[actor], data.courses["draft"].id)
    assert service.get_current_session(data.users[actor], session.course_id, session.id).id == session.id
  else:
    with pytest.raises(HTTPException) as error:
      service.create_new_session(data.users[actor], data.courses["draft"].id)
    assert error.value.status_code == 404


@pytest.mark.parametrize("path", ["messages", "messages/stream"])
def test_public_course_answers_use_real_retrieval_and_persist(data, client, monkeypatch, path):
  data.db.add_all([
    KnowledgeChunk(course_id=course.id, document_id=name, title=name, chunk_index=1,
                   content="gradient lesson", keywords="gradient")
    for name, course in data.courses.items()
  ])
  data.db.commit()
  prompts = []

  def chat(self, prompt):
    prompts.append(prompt)
    return "Test answer"

  def stream(self, prompt):
    prompts.append(prompt)
    yield "Test "
    yield "answer"

  monkeypatch.setattr("app.infrastructure.llm_client.LLMClient.chat", chat)
  monkeypatch.setattr("app.infrastructure.llm_client.LLMClient.stream_chat", stream)
  response = client.post(f"/api/assistant/{path}", json={"content": "gradient", "course_id": data.courses["public"].id})
  assert response.status_code == 200
  if path.endswith("stream"):
    events = [json.loads(line) for line in response.text.splitlines()]
    assert [event["type"] for event in events] == ["meta", "delta", "delta", "done"]
    assert [c["document_id"] for c in events[0]["citations"]] == ["public"]
    assert response.headers["x-accel-buffering"] == "no"
  else:
    assert [c["document_id"] for c in response.json()["citations"]] == ["public"]
  assert "gradient lesson" in prompts[0]
  messages = list(data.db.scalars(select(AssistantMessage).order_by(AssistantMessage.id)))
  assert [message.content for message in messages] == ["gradient", "Test answer"]
  assert all(message.course_id == data.courses["public"].id for message in messages)


def test_generic_chat_does_not_retrieve_other_courses_and_plan_uses_raw_query(data, monkeypatch):
  service = AssistantChatService(data.db)
  data.db.add(KnowledgeChunk(course_id=data.courses["draft"].id, document_id="secret", title="secret",
                            chunk_index=1, content="gradient", keywords="gradient"))
  data.db.commit()
  prepared = service._prepare_answer("gradient", data.users["student"], None, None, "qa")
  assert prepared["citations"] == []
  assert "secret" not in prepared["prompt"]
  retrieve = Mock(return_value=[])
  monkeypatch.setattr(service.retrieval_service, "retrieve", retrieve)
  prepared = service._prepare_answer("gradient", data.users["student"], data.courses["public"].id, None, "plan")
  retrieve.assert_called_once_with("gradient", data.courses["public"].id)
  assert "儿童学习规划师" in prepared["prompt"]


def test_history_filters_unpublished_deleted_foreign_and_mismatched_messages(data):
  service = AssistantChatService(data.db)
  user = data.users["student"]
  session = service.create_new_session(user, data.courses["public"].id)
  for content, course_id, user_id in [
    ("visible", session.course_id, user.id), ("draft", data.courses["draft"].id, user.id),
    ("deleted", 9999, user.id), ("foreign", session.course_id, data.users["other"].id),
    ("general", None, user.id),
  ]:
    service.repository.create_message(user_id, "assistant", content, session.id, course_id)
  assert [m.content for m in service.get_current_session(user, session.course_id, session.id).messages] == ["visible"]
  assert [m.content for m in service.list_recent_messages(user)] == ["visible", "general"]
  data.courses["public"].status = "draft"
  data.db.commit()
  assert [m.content for m in service.list_recent_messages(user)] == ["general"]
  with pytest.raises(HTTPException) as error:
    service.get_current_session(user, session.course_id, session.id)
  assert error.value.status_code == 404


def test_stream_failure_is_generic_and_does_not_persist_partial_answer(data, client, monkeypatch):
  def fail(self, prompt):
    yield "partial"
    raise RuntimeError("private-key-and-provider-address")

  monkeypatch.setattr("app.infrastructure.llm_client.LLMClient.stream_chat", fail)
  response = client.post("/api/assistant/messages/stream", json={"content": "hello"})
  events = [json.loads(line) for line in response.text.splitlines()]
  assert [event["type"] for event in events] == ["meta", "delta", "error"]
  assert "private-key-and-provider-address" not in response.text
  assert row_count(data, AssistantMessage) == 0


def create_post(data, course=None, status="active", attachments=None):
  post = ForumPost(title="post", content="content", author_id=data.users["student"].id,
                   author_name="student", course_id=data.courses[course].id if course else None,
                   status=status, attachments=json.dumps(attachments if attachments is not None else [
                     {"stored_name": "stored.txt", "original_name": "notes.txt", "content_type": "text/plain",
                      "storage_provider": "minio", "object_key": "forum-attachments/stored.txt"}
                   ]))
  data.db.add(post)
  data.db.commit()
  return post


@pytest.mark.parametrize("course,status,actor,allowed", [
  (None, "active", None, True), ("public", "active", "student", True),
  ("public", "hidden", None, False), ("public", "hidden", "student", False),
  ("public", "hidden", "mentor", True), ("draft", "active", "student", False),
  ("draft", "active", "mentor", False), ("draft", "active", "owner", True),
  ("draft", "hidden", "owner", True),
])
def test_attachment_obeys_post_and_course_visibility(data, course, status, actor, allowed):
  create_post(data, course, status)
  service = ForumService(data.db)
  service.storage = Mock()
  service.storage.read_object.return_value = b"content"
  user = data.users[actor] if actor else None
  if allowed:
    assert service.get_attachment("stored.txt", user) == (b"content", "text/plain", "notes.txt")
    service.storage.read_object.assert_called_once_with("forum-attachments/stored.txt", "minio")
  else:
    with pytest.raises(HTTPException) as error:
      service.get_attachment("stored.txt", user)
    assert error.value.status_code == 404
    service.storage.read_object.assert_not_called()


def test_deleted_post_revokes_attachment_even_if_object_remains(data, client, monkeypatch):
  post = create_post(data)
  storage = Mock()
  storage.read_object.return_value = b"retained object"
  monkeypatch.setattr("app.modules.forum.service.ObjectStorageClient", lambda: storage)
  assert client.get("/api/forum/attachments/stored.txt/download").status_code == 200
  storage.read_object.reset_mock()
  ForumService(data.db).delete_post(post.id, data.users["mentor"])
  assert client.get("/api/forum/attachments/stored.txt/download").status_code == 404
  storage.read_object.assert_not_called()


def test_attachment_requires_exact_metadata_match(data):
  create_post(data, attachments=[{"stored_name": "prefix-stored.txt", "original_name": "stored.txt"}])
  post = create_post(data, attachments=[])
  post.attachments = '{"stored.txt": invalid json'
  data.db.commit()
  service = ForumService(data.db)
  service.storage = Mock()
  with pytest.raises(HTTPException) as error:
    service.get_attachment("stored.txt")
  assert error.value.status_code == 404
  service.storage.read_object.assert_not_called()


def test_legacy_file_requires_live_post_metadata(data, monkeypatch, tmp_path):
  monkeypatch.setattr("app.modules.forum.service.LEGACY_FORUM_ATTACHMENT_DIR", tmp_path)
  (tmp_path / "stored.txt").write_bytes(b"legacy")
  service = ForumService(data.db)
  service.storage = Mock()
  with pytest.raises(HTTPException) as error:
    service.get_attachment("stored.txt")
  assert error.value.status_code == 404
  create_post(data, attachments=[{"stored_name": "stored.txt", "original_name": "notes.txt", "content_type": "text/plain"}])
  assert service.get_attachment("stored.txt") == (b"legacy", "text/plain", "notes.txt")
  service.storage.read_object.assert_not_called()


@pytest.mark.parametrize("operation", ["read_comments", "comment", "like"])
def test_hidden_post_rejects_student_interactions(data, client, operation):
  post = create_post(data, status="hidden")
  url = f"/api/forum/posts/{post.id}"
  if operation == "read_comments":
    response = client.get(url + "/comments")
  elif operation == "comment":
    response = client.post(url + "/comments", json={"content": "hello"})
  else:
    response = client.post(url + "/like")
  assert response.status_code == 404
  assert row_count(data, ForumComment) == 0
  assert row_count(data, ForumLike) == 0
