from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import func, select

from app.modules.auth.models import User
from app.modules.courses.models import Course, CourseEnrollment
from app.modules.learning_records.models import CourseLearningProgress, CourseProgressReceipt
from app.modules.learning_records.repository import LearningRecordRepository
from app.modules.learning_records.schemas import CourseProgressUpdateRequest
from app.modules.learning_records.service import LearningRecordService


@pytest.fixture
def progress_context(isolated_db):
  db = isolated_db
  user = User(username="progress_student", role="student", password_hash="unused")
  db.add(user)
  db.flush()
  course = Course(title="Progress", description="test", teacher_id=user.id, teacher_name="teacher", status="published")
  db.add(course)
  db.flush()
  db.add(CourseEnrollment(course_id=course.id, student_id=user.id, student_name=user.username))
  db.commit()
  return db, user, course


def test_retry_counts_once_and_conflicting_payload_returns_409(progress_context):
  db, user, course = progress_context
  repository = LearningRecordRepository(db)
  key = str(uuid4())
  args = (user.id, course.id, 40, 30, "scroll:40", key)
  first = repository.upsert_course_progress(*args)
  first_id = first.id
  retry = repository.upsert_course_progress(*args)
  assert retry.id == first_id and retry.study_seconds == 30
  with pytest.raises(HTTPException) as error:
    repository.upsert_course_progress(user.id, course.id, 40, 31, "scroll:40", key)
  assert error.value.status_code == 409
  assert repository.get_course_progress(user.id, course.id).study_seconds == 30
  assert db.scalar(select(func.count()).select_from(CourseProgressReceipt)) == 1


def test_reordered_updates_preserve_furthest_progress(progress_context):
  db, user, course = progress_context
  repository = LearningRecordRepository(db)
  key = str(uuid4())
  repository.upsert_course_progress(user.id, course.id, 80, 20, "scroll:80", key)
  result = repository.upsert_course_progress(user.id, course.id, 20, 10, "scroll:20", str(uuid4()))
  assert (result.progress_percent, result.study_seconds, result.last_position) == (80, 30, "scroll:80")
  # A duplicate responds with current state, not an obsolete snapshot.
  retry = repository.upsert_course_progress(user.id, course.id, 80, 20, "scroll:80", key)
  assert retry.study_seconds == 30


def test_receipt_and_progress_roll_back_together(progress_context, monkeypatch):
  db, user, course = progress_context
  repository = LearningRecordRepository(db)
  key = str(uuid4())
  real_commit = db.commit
  monkeypatch.setattr(db, "commit", Mock(side_effect=RuntimeError("simulated commit failure")))
  with pytest.raises(RuntimeError):
    repository.upsert_course_progress(user.id, course.id, 20, 10, "scroll:20", key)
  monkeypatch.setattr(db, "commit", real_commit)
  assert db.scalar(select(func.count()).select_from(CourseProgressReceipt)) == 0
  assert db.scalar(select(func.count()).select_from(CourseLearningProgress)) == 0
  assert repository.upsert_course_progress(user.id, course.id, 20, 10, "scroll:20", key).study_seconds == 10


def test_request_ids_are_scoped_to_user(progress_context):
  db, user, course = progress_context
  other = User(username="other_progress", role="student", password_hash="unused")
  db.add(other)
  db.commit()
  key = str(uuid4())
  repository = LearningRecordRepository(db)
  repository.upsert_course_progress(user.id, course.id, 20, 10, "scroll:20", key)
  assert repository.upsert_course_progress(other.id, course.id, 50, 15, "scroll:50", key).study_seconds == 15
  assert repository.get_course_progress(user.id, course.id).study_seconds == 10


def test_unpublished_course_rejects_progress_even_if_enrolled(progress_context):
  db, user, course = progress_context
  course.status = "draft"
  db.commit()
  with pytest.raises(HTTPException) as error:
    LearningRecordService(db).update_course_progress(CourseProgressUpdateRequest(
      course_id=course.id, progress_percent=30, study_seconds_delta=10, request_id=uuid4()), user)
  assert error.value.status_code == 404
  assert db.scalar(select(func.count()).select_from(CourseProgressReceipt)) == 0


def test_legacy_client_without_request_id_still_accumulates(progress_context):
  db, user, course = progress_context
  repository = LearningRecordRepository(db)
  repository.upsert_course_progress(user.id, course.id, 20, 10, "")
  assert repository.upsert_course_progress(user.id, course.id, 10, 20, "").study_seconds == 30
