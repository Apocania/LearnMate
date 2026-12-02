from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, text

from app.core.init_db import Base


def migration_config(connection):
  config = Config()
  config.set_main_option("script_location", str(Path(__file__).resolve().parents[1] / "migrations"))
  config.attributes["connection"] = connection
  return config


def test_fresh_upgrade_downgrade_and_reupgrade(migration_connection):
  connection = migration_connection
  config = migration_config(connection)
  command.upgrade(config, "head")
  inspector = inspect(connection)
  assert set(Base.metadata.tables) <= set(inspector.get_table_names())
  for name, table in Base.metadata.tables.items():
    assert set(table.columns.keys()) == {column["name"] for column in inspector.get_columns(name)}
  assert MigrationContext.configure(connection).get_current_revision() == ScriptDirectory.from_config(config).get_current_head()
  command.downgrade(config, "base")
  assert inspect(connection).get_table_names() == ["alembic_version"]
  command.upgrade(config, "head")
  assert "users" in inspect(connection).get_table_names()


def test_incremental_upgrade_preserves_accounts(migration_connection):
  connection = migration_connection
  config = migration_config(connection)
  command.upgrade(config, "20260520_0001")
  connection.execute(text("INSERT INTO users (username,password_hash,role) VALUES (:u,:p,'student')"),
    {"u": "migration_user", "p": "unchanged-hash"})
  command.upgrade(config, "head")
  assert connection.execute(text("SELECT username,password_hash FROM users")).one() == ("migration_user", "unchanged-hash")


def test_baseline_checker_accepts_expected_schema_and_detects_missing_constraint(migration_connection):
  from scripts.check_database_baseline import check_baseline
  connection = migration_connection
  command.upgrade(migration_config(connection), "20261020_0002")
  assert check_baseline(connection)["compatible"]
  connection.exec_driver_sql("ALTER TABLE course_learning_progress ALTER COLUMN progress_percent DROP NOT NULL")
  result = check_baseline(connection)
  assert not result["compatible"]
  assert "缺少非空约束：course_learning_progress.progress_percent" in result["issues"]


def test_receipt_migration_keeps_historical_progress_on_upgrade_and_downgrade(migration_connection):
  connection = migration_connection
  config = migration_config(connection)
  command.upgrade(config, "20261020_0002")
  connection.execute(text("INSERT INTO course_learning_progress (user_id,course_id,progress_percent,study_seconds,last_position) VALUES (7,9,80,600,'scroll:80')"))
  command.upgrade(config, "head")
  assert "course_progress_receipts" in inspect(connection).get_table_names()
  command.downgrade(config, "20261020_0002")
  assert "course_progress_receipts" not in inspect(connection).get_table_names()
  assert connection.execute(text("SELECT progress_percent,study_seconds,last_position FROM course_learning_progress")).one() == (80, 600, "scroll:80")
