from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from app.modules.courses.models import Course, CourseChapter, CourseEnrollment


class CourseRepository:
  def __init__(self, db: Session) -> None:
    self.db = db

  def list_courses(self, current_user_id: int | None = None, include_drafts: bool = False) -> list[Course]:
    statement = select(Course)
    if not include_drafts:
      statement = statement.where(Course.status == "published")
    elif current_user_id is not None:
      statement = statement.where((Course.status == "published") | (Course.teacher_id == current_user_id))
    statement = statement.order_by(Course.id.desc())
    return list(self.db.scalars(statement).all())

  def enrollment_summaries(self, course_ids: list[int], student_id: int | None) -> dict[int, tuple[int, bool]]:
    if not course_ids:
      return {}
    joined = func.max(case((CourseEnrollment.student_id == student_id, 1), else_=0))
    rows = self.db.execute(select(CourseEnrollment.course_id, func.count(), joined)
      .where(CourseEnrollment.course_id.in_(course_ids)).group_by(CourseEnrollment.course_id))
    return {course_id: (count, bool(enrolled)) for course_id, count, enrolled in rows}

  def page_courses(self, current_user_id: int | None, include_drafts: bool, keyword: str,
                   page: int, page_size: int) -> tuple[list[Course], int, int]:
    visibility = Course.status == "published"
    if include_drafts and current_user_id is not None:
      visibility = or_(visibility, Course.teacher_id == current_user_id)
    conditions = [visibility]
    if keyword:
      conditions.append(or_(*(column.icontains(keyword, autoescape=True)
        for column in (Course.title, Course.description, Course.teacher_name))))
    total = self.db.scalar(select(func.count()).select_from(Course).where(*conditions)) or 0
    page = min(page, max(1, (total + page_size - 1) // page_size))
    rows = self.db.scalars(select(Course).where(*conditions).order_by(Course.id.desc())
      .offset((page - 1) * page_size).limit(page_size)).all()
    return list(rows), total, page

  def get_course(self, course_id: int) -> Course | None:
    return self.db.get(Course, course_id)

  def create_course(self, title: str, description: str, teacher_id: int, teacher_name: str, status: str) -> Course:
    course = Course(
      title=title,
      description=description,
      teacher_id=teacher_id,
      teacher_name=teacher_name,
      status=status,
    )
    self.db.add(course)
    self.db.commit()
    self.db.refresh(course)
    return course

  def update_course(self, course: Course, values: dict[str, str]) -> Course:
    for key, value in values.items():
      setattr(course, key, value)
    self.db.commit()
    self.db.refresh(course)
    return course

  def delete_course(self, course: Course) -> None:
    self.db.delete(course)
    self.db.commit()

  def get_enrollment(self, course_id: int, student_id: int) -> CourseEnrollment | None:
    return self.db.scalar(
      select(CourseEnrollment).where(
        CourseEnrollment.course_id == course_id,
        CourseEnrollment.student_id == student_id,
      )
    )

  def enroll_course(self, course: Course, student_id: int, student_name: str) -> CourseEnrollment:
    enrollment = CourseEnrollment(course_id=course.id, student_id=student_id, student_name=student_name)
    self.db.add(enrollment)
    self.db.commit()
    self.db.refresh(enrollment)
    return enrollment

  def leave_course(self, enrollment: CourseEnrollment) -> None:
    self.db.delete(enrollment)
    self.db.commit()

  def count_enrollments(self, course_id: int) -> int:
    return self.db.scalar(
      select(func.count()).select_from(CourseEnrollment).where(CourseEnrollment.course_id == course_id)
    ) or 0

  def list_enrollments(self, course_id: int) -> list[CourseEnrollment]:
    return list(
      self.db.scalars(
        select(CourseEnrollment)
        .where(CourseEnrollment.course_id == course_id)
        .order_by(CourseEnrollment.created_at.desc(), CourseEnrollment.id.desc())
      ).all()
    )

  def get_enrollment_by_id(self, enrollment_id: int) -> CourseEnrollment | None:
    return self.db.get(CourseEnrollment, enrollment_id)

  def list_chapters(self, course_id: int) -> list[CourseChapter]:
    return list(
      self.db.scalars(
        select(CourseChapter)
        .where(CourseChapter.course_id == course_id)
        .order_by(CourseChapter.sort_order.asc(), CourseChapter.id.asc())
      ).all()
    )

  def get_chapter(self, chapter_id: int) -> CourseChapter | None:
    return self.db.get(CourseChapter, chapter_id)

  def create_chapter(self, course_id: int, title: str, description: str, sort_order: int) -> CourseChapter:
    chapter = CourseChapter(course_id=course_id, title=title, description=description, sort_order=sort_order)
    self.db.add(chapter)
    self.db.commit()
    self.db.refresh(chapter)
    return chapter

  def update_chapter(self, chapter: CourseChapter, values: dict[str, str | int]) -> CourseChapter:
    for key, value in values.items():
      setattr(chapter, key, value)
    self.db.commit()
    self.db.refresh(chapter)
    return chapter

  def delete_chapter(self, chapter: CourseChapter) -> None:
    self.db.delete(chapter)
    self.db.commit()
