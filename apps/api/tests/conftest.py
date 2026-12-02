"""Optional PostgreSQL tests use a temporary schema inside a rolled-back transaction."""
import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.init_db import Base


@pytest.fixture(params=["sqlite", "postgresql"])
def isolated_db(request):
  if request.param == "sqlite":
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    try:
      with Session(engine, expire_on_commit=False) as db:
        yield db
    finally:
      engine.dispose()
    return

  url = os.environ.get("LEARNMATE_TEST_DATABASE_URL")
  if not url:
    pytest.skip("Set LEARNMATE_TEST_DATABASE_URL to enable isolated PostgreSQL checks")
  engine = create_engine(url, connect_args={"connect_timeout": 5}, hide_parameters=True)
  if engine.dialect.name != "postgresql":
    engine.dispose()
    pytest.fail("LEARNMATE_TEST_DATABASE_URL must use PostgreSQL")
  schema = "learnmate_test_" + uuid4().hex
  try:
    with engine.connect() as connection:
      transaction = connection.begin()
      try:
        connection.exec_driver_sql("SET LOCAL statement_timeout = '10s'")
        connection.exec_driver_sql("SET LOCAL lock_timeout = '3s'")
        connection.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
        # Exclude public: no model query can fall back to business tables.
        connection.exec_driver_sql(f'SET LOCAL search_path TO "{schema}"')
        assert connection.exec_driver_sql("SELECT current_schema()").scalar_one() == schema
        Base.metadata.create_all(connection)
        with Session(bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False) as db:
          yield db
      finally:
        transaction.rollback()  # Rolls back tables, rows, sequences and the schema itself.
  finally:
    engine.dispose()


@pytest.fixture
def migration_connection():
  """Real PostgreSQL migration exercises; public is never on the search path."""
  url = os.environ.get("LEARNMATE_TEST_DATABASE_URL")
  if not url:
    pytest.skip("Set LEARNMATE_TEST_DATABASE_URL to run PostgreSQL migrations")
  engine = create_engine(url, connect_args={"connect_timeout": 5}, hide_parameters=True)
  if engine.dialect.name != "postgresql":
    engine.dispose()
    pytest.fail("Migration validation requires PostgreSQL")
  schema = "learnmate_test_" + uuid4().hex
  try:
    with engine.connect() as connection:
      transaction = connection.begin()
      try:
        connection.exec_driver_sql("SET LOCAL statement_timeout = '10s'")
        connection.exec_driver_sql("SET LOCAL lock_timeout = '3s'")
        connection.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
        connection.exec_driver_sql(f'SET LOCAL search_path TO "{schema}"')
        assert connection.exec_driver_sql("SELECT current_schema()").scalar_one() == schema
        yield connection
      finally:
        transaction.rollback()
  finally:
    engine.dispose()
