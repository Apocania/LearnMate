import hashlib
import json

from fastapi import HTTPException
from sqlalchemy import case, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.modules.learning_records.models import CourseLearningProgress, CourseProgressReceipt, LearningEvent


class LearningRecordRepository:
  def __init__(self, db: Session) -> None:
    self.db = db

  def create_event(
    self,
    user_id: int,
    event_type: str,
    course_id: int | None = None,
    event_payload: str = "{}",
  ) -> LearningEvent:
    event = self.add_event(user_id, event_type, course_id, event_payload)
    self.db.commit()
    self.db.refresh(event)
    return event

  def add_event(
    self,
    user_id: int,
    event_type: str,
    course_id: int | None = None,
    event_payload: str = "{}",
  ) -> LearningEvent:
    event = LearningEvent(user_id=user_id, course_id=course_id, event_type=event_type, event_payload=event_payload)
    self.db.add(event)
    self.db.flush()
    return event

  def list_events(self, user_id: int, limit: int = 30) -> list[LearningEvent]:
    return list(
      self.db.scalars(
        select(LearningEvent)
        .where(LearningEvent.user_id == user_id)
        .order_by(LearningEvent.created_at.desc(), LearningEvent.id.desc())
        .limit(limit)
      ).all()
    )

  def count_events(self, user_id: int, event_type: str | None = None) -> int:
    statement = select(func.count()).select_from(LearningEvent).where(LearningEvent.user_id == user_id)
    if event_type is not None:
      statement = statement.where(LearningEvent.event_type == event_type)
    return self.db.scalar(statement) or 0

  def get_course_progress(self, user_id: int, course_id: int) -> CourseLearningProgress | None:
    return self.db.scalar(
      select(CourseLearningProgress).where(
        CourseLearningProgress.user_id == user_id,
        CourseLearningProgress.course_id == course_id,
      )
    )

  def upsert_course_progress(
    self,
    user_id: int,
    course_id: int,
    progress_percent: int,
    study_seconds_delta: int,
    last_position: str,
    request_id: str | None = None,
  ) -> CourseLearningProgress:
    dialect = self.db.get_bind().dialect.name
    if dialect not in {"postgresql", "sqlite"}:
      raise RuntimeError("Learning progress requires PostgreSQL or SQLite")
    insert = pg_insert if dialect == "postgresql" else sqlite_insert
    try:
      if request_id is not None:
        fingerprint = hashlib.sha256(json.dumps([course_id, progress_percent, study_seconds_delta, last_position],
          separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()
        receipt = insert(CourseProgressReceipt).values(user_id=user_id, request_id=request_id,
          course_id=course_id, payload_hash=fingerprint).on_conflict_do_nothing(
            index_elements=[CourseProgressReceipt.user_id, CourseProgressReceipt.request_id]
          ).returning(CourseProgressReceipt.request_id)
        inserted = self.db.execute(receipt).scalar_one_or_none()
        if inserted is None:
          original_hash = self.db.scalar(select(CourseProgressReceipt.payload_hash).where(
            CourseProgressReceipt.user_id == user_id, CourseProgressReceipt.request_id == request_id))
          if original_hash != fingerprint:
            raise HTTPException(status_code=409, detail="同一上报编号不能用于不同的学习进度")
          progress = self.db.scalar(select(CourseLearningProgress).where(
            CourseLearningProgress.user_id == user_id, CourseLearningProgress.course_id == course_id
          ).execution_options(populate_existing=True))
          if progress is None:
            raise HTTPException(status_code=409, detail="学习进度状态不一致，请刷新后重试")
          self.db.commit()
          return progress

      table = CourseLearningProgress
      statement = insert(table).values(user_id=user_id, course_id=course_id,
        progress_percent=progress_percent, study_seconds=study_seconds_delta, last_position=last_position)
      incoming = statement.excluded
      statement = statement.on_conflict_do_update(index_elements=[table.user_id, table.course_id], set_={
        "study_seconds": table.study_seconds + incoming.study_seconds,
        "progress_percent": case((incoming.progress_percent > table.progress_percent, incoming.progress_percent),
          else_=table.progress_percent),
        "last_position": case(((incoming.progress_percent >= table.progress_percent) & (incoming.last_position != ""),
          incoming.last_position), else_=table.last_position),
        "updated_at": func.now(),
      }).returning(table)
      progress = self.db.scalars(statement.execution_options(populate_existing=True)).one()
      self.db.commit()
      self.db.refresh(progress)
      return progress
    except Exception:
      self.db.rollback()
      raise
