from pathlib import Path

from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory

from app.core.database import engine


def assert_schema_current(connection=None) -> None:
  config = Config()
  config.set_main_option("script_location", str(Path(__file__).resolve().parents[2] / "migrations"))
  expected = ScriptDirectory.from_config(config).get_current_head()
  if connection is None:
    with engine.connect() as active:
      assert_schema_current(active)
    return
  current = MigrationContext.configure(connection).get_current_revision()
  if current != expected:
    raise RuntimeError("数据库迁移版本不匹配；请先检查备份与旧库基线，再执行 alembic upgrade head。")
