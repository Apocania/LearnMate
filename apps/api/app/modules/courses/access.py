"""Course visibility shared by content services and assistant history queries."""
from sqlalchemy import or_

from app.modules.auth.models import User
from app.modules.courses.models import Course


def can_view_course(course: Course | None, current_user: User | None) -> bool:
  if course is None:
    return False
  return course.status == "published" or bool(
    current_user and current_user.role == "mentor" and course.teacher_id == current_user.id
  )


def visible_course_condition(current_user: User | None):
  condition = Course.status == "published"
  if current_user and current_user.role == "mentor":
    condition = or_(condition, Course.teacher_id == current_user.id)
  return condition
