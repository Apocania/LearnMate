import asyncio
from io import BytesIO

import pytest
from fastapi import HTTPException, UploadFile
from sqlalchemy import event

from app.core.uploads import read_upload_limited
from app.modules.auth.models import User
from app.modules.courses.models import Course, CourseEnrollment
from app.modules.courses.service import CourseService


@pytest.mark.parametrize("course_count", [1, 40])
def test_course_listing_has_constant_query_count(isolated_db, course_count):
  db = isolated_db
  student = User(username="reader", role="student", password_hash="unused")
  mentor = User(username="teacher", role="mentor", password_hash="unused")
  db.add_all([student, mentor])
  db.flush()
  courses = [Course(title=f"Course {i}", description="SQL", teacher_id=mentor.id, teacher_name="teacher", status="published")
    for i in range(course_count)]
  db.add_all(courses)
  db.flush()
  db.add(CourseEnrollment(course_id=courses[0].id, student_id=student.id, student_name="reader"))
  db.commit()
  statements = []
  bind = db.get_bind()
  def record(conn, cursor, statement, parameters, context, executemany):
    if statement.lstrip().upper().startswith("SELECT"):
      statements.append(statement)
  event.listen(bind, "before_cursor_execute", record)
  try:
    result = CourseService(db).list_courses(student)
  finally:
    event.remove(bind, "before_cursor_execute", record)
  assert len(result) == course_count
  assert sum(c.enrollment_count for c in result) == 1
  assert sum(c.joined_by_me for c in result) == 1
  assert len(statements) == 2


def test_course_search_pagination_preserves_visibility(isolated_db):
  db = isolated_db
  owner = User(username="owner", role="mentor", password_hash="unused")
  other = User(username="other", role="mentor", password_hash="unused")
  db.add_all([owner, other])
  db.flush()
  for title, status, teacher in [("100% SQL", "published", owner), ("100X SQL", "published", owner),
      ("secret", "draft", owner), ("other secret", "draft", other)]:
    db.add(Course(title=title, description="lesson", teacher_id=teacher.id, teacher_name=teacher.username, status=status))
  db.commit()
  service = CourseService(db)
  page = service.page_courses(None, "100%", 1, 1)
  assert page.total == 1 and page.items[0].title == "100% SQL"
  assert service.page_courses(None, "secret", 1, 12).total == 0
  owned = service.page_courses(owner, "secret", 1, 12)
  assert owned.total == 1 and owned.items[0].title == "secret"
  last = service.page_courses(None, "", 999, 1)
  assert last.page == 2 and last.total == 2 and len(last.items) == 1
  assert service.page_courses(None, "absent", 5, 12).page == 1


@pytest.mark.parametrize("size", [0, 9, 10, 11, 1000000])
@pytest.mark.parametrize("declared", [True, False])
def test_upload_limit_checks_actual_bytes(size, declared):
  upload = UploadFile(file=BytesIO(b"x" * size), filename="test.txt", size=size if declared else None)
  if size > 10:
    with pytest.raises(HTTPException) as error:
      asyncio.run(read_upload_limited(upload, 10, "too large"))
    assert error.value.status_code == 413
    assert upload.file.tell() <= 11
  else:
    assert asyncio.run(read_upload_limited(upload, 10, "too large")) == b"x" * size
