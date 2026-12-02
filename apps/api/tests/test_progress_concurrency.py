"""Cross-connection tests require committed DDL in a dedicated disposable schema.

Only the random learnmate_concurrency_* schema is created/dropped. Public is never
on the application connections' search path, and no business rows are modified.
"""
import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from app.core.init_db import Base
from app.modules.auth.models import User
from app.modules.courses.models import Course
from app.modules.learning_records.models import CourseLearningProgress, CourseProgressReceipt
from app.modules.learning_records.repository import LearningRecordRepository


@pytest.fixture
def concurrent_progress_db():
  url = os.environ.get("LEARNMATE_TEST_DATABASE_URL")
  if not url:
    pytest.skip("Set LEARNMATE_TEST_DATABASE_URL for real PostgreSQL concurrency checks")
  schema = "learnmate_concurrency_" + uuid4().hex
  admin = create_engine(url, connect_args={"connect_timeout": 5}, hide_parameters=True)
  if admin.dialect.name != "postgresql":
    admin.dispose()
    pytest.fail("Concurrency validation requires PostgreSQL")
  engine = create_engine(url, hide_parameters=True, connect_args={"connect_timeout": 5,
    "options": f"-c search_path={schema} -c statement_timeout=10000 -c lock_timeout=5000"})
  created = False
  try:
    with admin.begin() as connection:
      connection.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
    created = True
    with engine.begin() as connection:
      assert connection.exec_driver_sql("SELECT current_schema()").scalar_one() == schema
      Base.metadata.create_all(connection)
    sessions = sessionmaker(engine, expire_on_commit=False)
    with sessions() as db:
      user = User(username="concurrency_fixture", role="student", password_hash="unused")
      db.add(user)
      db.flush()
      course = Course(title="concurrency fixture", description="test only", teacher_id=user.id,
        teacher_name="test", status="published")
      db.add(course)
      db.commit()
      user_id, course_id = user.id, course.id
    yield sessions, user_id, course_id
  finally:
    engine.dispose()
    if created:
      assert schema.startswith("learnmate_concurrency_") and len(schema) == len("learnmate_concurrency_") + 32
      with admin.begin() as connection:
        connection.exec_driver_sql("SET LOCAL lock_timeout = '5s'")
        connection.exec_driver_sql(f'DROP SCHEMA "{schema}" CASCADE')
    admin.dispose()


@pytest.mark.parametrize("existing", [False, True])
@pytest.mark.parametrize("duplicate", [False, True])
def test_simultaneous_updates_do_not_lose_or_duplicate_time(concurrent_progress_db, existing, duplicate):
  sessions, user_id, course_id = concurrent_progress_db
  if existing:
    with sessions() as db:
      LearningRecordRepository(db).upsert_course_progress(user_id, course_id, 80, 10, "scroll:80")
  key = str(uuid4())
  barrier = Barrier(6)
  def submit(index):
    with sessions() as db:
      barrier.wait(timeout=10)
      result = LearningRecordRepository(db).upsert_course_progress(user_id, course_id, 40, 3, "scroll:40",
        key if duplicate else str(uuid4()))
      return result.id
  with ThreadPoolExecutor(max_workers=6) as pool:
    futures = [pool.submit(submit, index) for index in range(6)]
    ids = [future.result(timeout=20) for future in futures]
  assert len(set(ids)) == 1
  with sessions() as db:
    progress = db.scalar(select(CourseLearningProgress))
    assert progress.study_seconds == (10 if existing else 0) + (3 if duplicate else 18)
    assert progress.progress_percent == (80 if existing else 40)
    assert db.scalar(select(func.count()).select_from(CourseProgressReceipt)) == (1 if duplicate else 6)
