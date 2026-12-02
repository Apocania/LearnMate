"""Create synthetic browser fixtures only in an empty SQLite database in test mode."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import inspect
from app.core.config import settings
from app.core.init_db import Base, engine
from app.core.database import SessionLocal
from app.modules.auth.models import User
from app.modules.courses.models import Course

if settings.app_env != "test" or engine.dialect.name != "sqlite":
  raise SystemExit("Browser fixtures require APP_ENV=test and a dedicated SQLite database")
if inspect(engine).get_table_names():
  raise SystemExit("Refusing to seed a nonempty database")
Base.metadata.create_all(engine)
with SessionLocal() as db:
  mentor = User(username="browser_fixture_teacher", role="mentor", password_hash="not-a-login-account")
  db.add(mentor)
  db.flush()
  for i in range(25):
    db.add(Course(title=f"课程 {i+1:02d} · 数据结构与实践", description="学习算法、数据库与工程实践，用每一次练习积累扎实的开发能力。",
      teacher_id=mentor.id, teacher_name="测试讲师", status="published"))
  db.add(Course(title="100% SQL 专题", description="练习关系数据库查询和索引。", teacher_id=mentor.id, teacher_name="测试讲师", status="published"))
  db.add(Course(title="不可见的测试草稿", description="private", teacher_id=mentor.id, teacher_name="测试讲师", status="draft"))
  db.commit()
print("Created 26 public courses and 1 private draft in the isolated browser fixture.")
