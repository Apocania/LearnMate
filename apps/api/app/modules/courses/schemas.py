from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class CourseCreate(BaseModel):
  model_config = {"str_strip_whitespace": True}
  title: str = Field(min_length=1, max_length=120)
  description: str = Field(min_length=1, max_length=10000)
  status: Literal["published", "draft"] = "published"


class NonNullUpdate(BaseModel):
  model_config = {"str_strip_whitespace": True}

  @model_validator(mode="after")
  def reject_explicit_nulls(self):
    if any(getattr(self, field) is None for field in self.model_fields_set):
      raise ValueError("修改字段不能为 null；不修改的字段请省略")
    return self


class CourseUpdate(NonNullUpdate):
  title: str | None = Field(default=None, min_length=1, max_length=120)
  description: str | None = Field(default=None, min_length=1, max_length=10000)
  status: Literal["published", "draft"] | None = None


class CourseResponse(BaseModel):
  id: int
  title: str
  description: str
  teacher_id: int
  teacher_name: str
  status: str
  enrollment_count: int = 0
  joined_by_me: bool = False

  model_config = {"from_attributes": True}


class CoursePage(BaseModel):
  items: list[CourseResponse]
  total: int
  page: int
  page_size: int


class CourseChapterCreate(BaseModel):
  model_config = {"str_strip_whitespace": True}
  title: str = Field(min_length=1, max_length=120)
  description: str = Field(default="", max_length=10000)
  sort_order: int = Field(default=1, ge=1, le=100000)


class CourseChapterUpdate(NonNullUpdate):
  title: str | None = Field(default=None, min_length=1, max_length=120)
  description: str | None = Field(default=None, max_length=10000)
  sort_order: int | None = Field(default=None, ge=1, le=100000)


class CourseChapterResponse(BaseModel):
  id: int
  course_id: int
  title: str
  description: str
  sort_order: int

  model_config = {"from_attributes": True}


class CourseEnrollmentResponse(BaseModel):
  id: int
  course_id: int
  student_id: int
  student_name: str
  created_at: datetime

  model_config = {"from_attributes": True}
