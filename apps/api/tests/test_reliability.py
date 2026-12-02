import json
from io import BytesIO
from unittest.mock import Mock
from urllib.error import URLError

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, func, select
from sqlalchemy.exc import IntegrityError

from app.core.config import settings
from app.core.database import get_db
from app.core.security import verify_password
from app.infrastructure.llm_client import LLMClient
from app.main import app
from app.modules.assistant.chat_service import AssistantChatService
from app.modules.assistant.models import AssistantMessage, AssistantSession
from app.modules.auth.models import User
from app.modules.auth.provisioning import create_mentor
from app.modules.learning_records.models import LearningEvent


@pytest.fixture
def real_client(isolated_db):
  previous = app.dependency_overrides.copy()
  app.dependency_overrides[get_db] = lambda: isolated_db
  try:
    with TestClient(app) as client:
      yield client
  finally:
    app.dependency_overrides.clear()
    app.dependency_overrides.update(previous)


@pytest.mark.parametrize("role,expected", [("student", 200), ("mentor", 403)])
def test_public_registration_cannot_grant_mentor(real_client, isolated_db, role, expected):
  response = real_client.post("/api/auth/register", json={
    "username": "New_User", "password": "example-password", "role": role,
  })
  assert response.status_code == expected
  users = list(isolated_db.scalars(select(User)))
  if role == "mentor":
    assert users == []
  else:
    assert len(users) == 1
    assert users[0].role == "student"
    assert users[0].username == "new_user"
    assert verify_password("example-password", users[0].password_hash)
    assert "password_hash" not in response.text
    assert "example-password" not in response.text


def test_provisioned_mentor_can_login_without_public_registration(real_client, isolated_db):
  user = create_mentor(isolated_db, "Teacher_One", "example-password")
  assert user.role == "mentor"
  response = real_client.post("/api/auth/login", json={"username": "Teacher_One", "password": "example-password"})
  assert response.status_code == 200
  assert response.json()["user"]["role"] == "mentor"
  assert response.json()["access_token"]


def test_provisioning_does_not_overwrite_existing_student(isolated_db):
  user = User(username="existing", role="student", password_hash="original")
  isolated_db.add(user)
  isolated_db.commit()
  with pytest.raises(ValueError, match="用户名已存在"):
    create_mentor(isolated_db, "EXISTING", "example-password")
  isolated_db.refresh(user)
  assert user.role == "student"
  assert user.password_hash == "original"


@pytest.mark.parametrize("failure", [None, "answer", "event", "commit"])
def test_answer_pair_and_learning_event_are_atomic(isolated_db, monkeypatch, failure):
  db = isolated_db
  user = User(username="transaction_user", role="student", password_hash="unused")
  db.add(user)
  db.commit()
  service = AssistantChatService(db)
  session = service.create_new_session(user)
  service._persist_answer("previous", "previous answer", user.id, None, session.id, [])

  def break_write(session, flush_context, instances):
    for item in session.new:
      if failure == "answer" and isinstance(item, AssistantMessage) and item.role == "assistant":
        item.content = None  # Exercise an actual database NOT NULL constraint.
      if failure == "event" and isinstance(item, LearningEvent):
        item.event_type = None

  event.listen(db, "before_flush", break_write)
  try:
    if failure == "commit":
      monkeypatch.setattr(db, "commit", Mock(side_effect=RuntimeError("commit failed")))
    if failure:
      with pytest.raises(RuntimeError if failure == "commit" else IntegrityError):
        service._persist_answer("new question", "new answer", user.id, None, session.id, [])
    else:
      service._persist_answer("new question", "new answer", user.id, None, session.id, [])
  finally:
    event.remove(db, "before_flush", break_write)
  messages = list(db.scalars(select(AssistantMessage).order_by(AssistantMessage.id)))
  assert [item.content for item in messages] == (
    ["previous", "previous answer"] if failure else ["previous", "previous answer", "new question", "new answer"]
  )
  assert db.scalar(select(func.count()).select_from(LearningEvent)) == (1 if failure else 2)
  assert db.scalar(select(func.count()).select_from(AssistantSession)) == 1


@pytest.fixture
def configured_model(monkeypatch):
  monkeypatch.setattr(settings, "llm_api_key", "test-only-key")
  monkeypatch.setattr(settings, "llm_base_url", "https://example.invalid/v1")
  monkeypatch.setattr(settings, "llm_model", "test-model")
  monkeypatch.setattr("app.infrastructure.llm_client.time.sleep", lambda _: None)


@pytest.mark.parametrize("stream", [False, True])
def test_fallback_does_not_echo_provider_details(configured_model, monkeypatch, caplog, stream):
  client = LLMClient()
  secret = "provider-key-secret-and-private-address"
  method = "_stream_openai_compatible" if stream else "_chat_openai_compatible"
  monkeypatch.setattr(client, method, Mock(side_effect=RuntimeError(secret)))
  answer = "".join(client.stream_chat("question")) if stream else client.chat("question")
  assert "本地" in answer
  assert secret not in answer
  assert secret not in caplog.text


def test_partial_provider_failure_does_not_append_fallback(configured_model, monkeypatch):
  client = LLMClient()

  def broken(prompt):
    yield "first fragment"
    raise RuntimeError("private provider detail")

  monkeypatch.setattr(client, "_stream_openai_compatible", broken)
  stream = client.stream_chat("question")
  assert next(stream) == "first fragment"
  with pytest.raises(RuntimeError, match="回答中断") as error:
    next(stream)
  assert "private" not in str(error.value)


class PartialTimeout:
  def __enter__(self):
    return self

  def __exit__(self, *args):
    return False

  def __iter__(self):
    yield b'data: {"choices":[{"delta":{"content":"partial"}}]}\n'
    raise TimeoutError("private timeout detail")


def test_transport_does_not_retry_after_first_fragment(configured_model, monkeypatch):
  request = Mock(return_value=PartialTimeout())
  monkeypatch.setattr("app.infrastructure.llm_client.urlopen", request)
  stream = LLMClient().stream_chat("question")
  assert next(stream) == "partial"
  with pytest.raises(RuntimeError, match="回答中断"):
    next(stream)
  assert request.call_count == 1


def test_transport_retries_before_output(configured_model, monkeypatch):
  response = BytesIO(b'data: {"choices":[{"delta":{"content":"ok"}}]}\ndata: [DONE]\n')
  request = Mock(side_effect=[URLError("temporary"), response])
  monkeypatch.setattr("app.infrastructure.llm_client.urlopen", request)
  assert "".join(LLMClient().stream_chat("question")) == "ok"
  assert request.call_count == 2


def test_unfinished_provider_stream_is_not_saved_as_success(configured_model, monkeypatch):
  response = BytesIO(b'data: {"choices":[{"delta":{"content":"partial"}}]}\n')
  monkeypatch.setattr("app.infrastructure.llm_client.urlopen", Mock(return_value=response))
  stream = LLMClient().stream_chat("question")
  assert next(stream) == "partial"
  with pytest.raises(RuntimeError, match="回答中断"):
    next(stream)


@pytest.mark.parametrize("configured", [False, True])
def test_status_distinguishes_configuration_from_connectivity(monkeypatch, configured):
  for name in ["llm_api_key", "llm_base_url", "llm_model"]:
    monkeypatch.setattr(settings, name, "test-value" if configured else "")
  response = TestClient(app).get("/api/system/status")
  assert response.status_code == 200
  assistant = response.json()["assistant"]
  assert assistant["status"] == ("已配置" if configured else "本地兜底")
  assert "已连接" not in response.text
  if configured:
    assert "尚未验证连接" in assistant["description"]


def test_stream_persistence_survives_request_db_cleanup(isolated_db, monkeypatch):
  from sqlalchemy.orm import Session
  from app.core.security import create_access_token

  user = User(username="stream_lifecycle", role="student", password_hash="unused")
  isolated_db.add(user)
  isolated_db.commit()
  user_id = user.id
  closed = []
  previous = app.dependency_overrides.copy()

  def request_db():
    with Session(bind=isolated_db.get_bind(), join_transaction_mode="create_savepoint") as db:
      try:
        yield db
      finally:
        closed.append(True)

  def generate(self, prompt):
    assert closed, "The request dependency must have exited before generation in this FastAPI version"
    yield "complete answer"

  app.dependency_overrides[get_db] = request_db
  monkeypatch.setattr(LLMClient, "stream_chat", generate)
  try:
    response = TestClient(app).post("/api/assistant/messages/stream",
      json={"content": "hello"}, headers={"Authorization": "Bearer " + create_access_token(str(user_id), 5)})
  finally:
    app.dependency_overrides.clear()
    app.dependency_overrides.update(previous)
  assert response.status_code == 200
  assert [json.loads(line)["type"] for line in response.text.splitlines()] == ["meta", "delta", "done"]
  assert isolated_db.scalar(select(func.count()).select_from(AssistantMessage)) == 2
  assert isolated_db.scalar(select(func.count()).select_from(LearningEvent)) == 1
