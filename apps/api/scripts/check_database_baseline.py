"""Read-only inspection of a legacy database. Never stamps or migrates the target.

Reference schema is built in an independent in-memory SQLite database. Compare the
portable structural requirements of revision 20261020_0002, not live account data.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

from app.core.database import engine

BASELINE_REVISION = "20261020_0002"


def unique_keys(inspector, table):
  return {tuple(item["column_names"]) for item in inspector.get_unique_constraints(table)} | {
    tuple(item["column_names"]) for item in inspector.get_indexes(table) if item.get("unique")}


def check_baseline(connection):
  target = inspect(connection)
  errors = []
  reference_engine = create_engine("sqlite://")
  try:
    with reference_engine.begin() as reference:
      config = Config()
      config.set_main_option("script_location", str(Path(__file__).resolve().parents[1] / "migrations"))
      config.attributes["connection"] = reference
      command.upgrade(config, BASELINE_REVISION)
      expected = inspect(reference)
      tables = set(target.get_table_names())
      for table in expected.get_table_names():
        if table == "alembic_version":
          continue
        if table not in tables:
          errors.append(f"缺少表：{table}")
          continue
        actual_columns = {c["name"]: c for c in target.get_columns(table)}
        for column in expected.get_columns(table):
          name = column["name"]
          actual = actual_columns.get(name)
          if actual is None:
            errors.append(f"缺少列：{table}.{name}")
            continue
          if actual["type"]._type_affinity != column["type"]._type_affinity:
            errors.append(f"字段类型不匹配：{table}.{name}")
          if not column["nullable"] and actual["nullable"]:
            errors.append(f"缺少非空约束：{table}.{name}")
        expected_pk = expected.get_pk_constraint(table)["constrained_columns"]
        if target.get_pk_constraint(table)["constrained_columns"] != expected_pk:
          errors.append(f"主键不匹配：{table}")
        for columns in unique_keys(expected, table) - unique_keys(target, table):
          errors.append(f"缺少唯一约束：{table}({','.join(columns)})")
        def fk_keys(inspector):
          return {(tuple(f["constrained_columns"]), f["referred_table"], tuple(f["referred_columns"]),
            f.get("options", {}).get("ondelete", "NO ACTION")) for f in inspector.get_foreign_keys(table)}
        if fk_keys(expected) - fk_keys(target):
          errors.append(f"缺少外键或删除规则不一致：{table}")
      return {"baseline_revision": BASELINE_REVISION, "compatible": not errors, "issues": errors,
        "scope": "仅校验表、列、基础类型、非空、主键、唯一约束与外键；不替代备份恢复演练、默认值、索引及数据语义检查",
        "target_modified": False}
  finally:
    reference_engine.dispose()


if __name__ == "__main__":
  with engine.connect() as connection:
    result = check_baseline(connection)
  print(json.dumps(result, ensure_ascii=False, indent=2))
  raise SystemExit(0 if result["compatible"] else 2)
