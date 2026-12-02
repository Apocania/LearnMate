from typing import Literal

from pydantic import BaseModel, Field, field_validator


class AssistantMessageRequest(BaseModel):
  content: str = Field(min_length=1, max_length=8000)

  @field_validator("content")
  @classmethod
  def reject_blank(cls, value: str) -> str:
    if not value.strip():
      raise ValueError("请输入问题内容")
    return value
  course_id: int | None = None
  session_id: int | None = None
  mode: Literal["qa", "plan"] = "qa"


class AssistantCitation(BaseModel):
  document_id: str
  title: str
  chunk_index: int
  snippet: str = ""
  source_url: str | None = None


class AssistantMessageResponse(BaseModel):
  session_id: int | None = None
  answer: str
  citations: list[AssistantCitation]


class AssistantHistoryMessage(BaseModel):
  id: int
  role: str
  content: str
  citations: list[AssistantCitation] = []


class AssistantSessionResponse(BaseModel):
  id: int
  course_id: int | None = None
  title: str
  messages: list[AssistantHistoryMessage] = []


class AssistantSessionCreateRequest(BaseModel):
  course_id: int | None = None
  title: str = Field(default="新的伴学对话", min_length=1, max_length=120)
