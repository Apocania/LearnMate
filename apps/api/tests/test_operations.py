import json
import logging
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.core.database import get_db
from app.core.observability import RequestObservabilityMiddleware
from app.core.schema_check import assert_schema_current
from app.main import app
from test_migrations import migration_config


def test_readiness_queries_real_database(isolated_db):
  previous = app.dependency_overrides.copy()
  app.dependency_overrides[get_db] = lambda: isolated_db
  try:
    response = TestClient(app).get("/api/ready")
  finally:
    app.dependency_overrides.clear()
    app.dependency_overrides.update(previous)
  assert response.status_code == 200
  assert response.json() == {"status": "ready", "database": "reachable"}
  assert len(response.headers["x-request-id"]) == 32


def test_readiness_failure_is_503_without_connection_secrets():
  db = Mock()
  db.execute.side_effect = OperationalError("private query", {}, Exception("private password"))
  previous = app.dependency_overrides.copy()
  app.dependency_overrides[get_db] = lambda: db
  try:
    response = TestClient(app).get("/api/ready")
    live = TestClient(app).get("/api/health")
  finally:
    app.dependency_overrides.clear()
    app.dependency_overrides.update(previous)
  assert response.status_code == 503
  assert "private" not in response.text
  assert live.status_code == 200


def test_error_response_and_trace_are_safe(caplog):
  test_app = FastAPI()
  test_app.add_middleware(RequestObservabilityMiddleware)
  @test_app.get("/broken/{identifier}")
  def broken(identifier: str):
    raise RuntimeError("secret provider credential")
  with caplog.at_level(logging.INFO, logger="learnmate.requests"):
    response = TestClient(test_app).get("/broken/private-identifier?token=secret-query")
  assert response.status_code == 500
  assert response.json()["request_id"] == response.headers["x-request-id"]
  assert "secret" not in response.text + caplog.text
  assert "private-identifier" not in caplog.text
  record = json.loads(next(r.message for r in caplog.records if r.name == "learnmate.requests"))
  assert record["route"] == "/broken/{identifier}"
  assert record["error_type"] == "RuntimeError"


def test_schema_guard_requires_head(migration_connection):
  from alembic import command
  connection = migration_connection
  with pytest.raises(RuntimeError, match="迁移版本"):
    assert_schema_current(connection)
  command.upgrade(migration_config(connection), "head")
  assert_schema_current(connection)
