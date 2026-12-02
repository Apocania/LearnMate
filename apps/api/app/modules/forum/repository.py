from datetime import datetime, timezone
import json

from sqlalchemy import case, delete, func, select
from sqlalchemy.orm import Session

from app.modules.auth.models import User
from app.modules.courses.models import Course
from app.modules.forum.models import ForumComment, ForumLike, ForumPost


class ForumRepository:
  def __init__(self, db: Session) -> None:
    self.db = db

  def list_posts(
    self,
    course_id: int | None = None,
    keyword: str | None = None,
    status: str | None = "active",
    current_user: User | None = None,
    offset: int = 0,
    limit: int = 20,
  ) -> list[ForumPost]:
    statement = self._build_post_query(course_id, keyword, status, current_user)
    return list(self.db.scalars(statement.order_by(ForumPost.id.desc()).offset(offset).limit(limit)).all())

  def count_posts(
    self,
    course_id: int | None = None,
    keyword: str | None = None,
    status: str | None = "active",
    current_user: User | None = None,
  ) -> int:
    query = self._build_post_query(course_id, keyword, status, current_user).subquery()
    return self.db.scalar(select(func.count()).select_from(query)) or 0

  def _build_post_query(
    self,
    course_id: int | None,
    keyword: str | None,
    status: str | None,
    current_user: User | None,
  ):
    statement = select(ForumPost)
    if current_user and current_user.role == "mentor":
      statement = statement.outerjoin(Course, Course.id == ForumPost.course_id).where(
        (ForumPost.course_id.is_(None)) | (Course.status == "published") | (Course.teacher_id == current_user.id)
      )
    else:
      statement = statement.outerjoin(Course, Course.id == ForumPost.course_id).where(
        (ForumPost.course_id.is_(None)) | (Course.status == "published")
      )
    if course_id is not None:
      statement = statement.where(ForumPost.course_id == course_id)
    if status and status != "all":
      statement = statement.where(ForumPost.status == status)
    normalized_keyword = (keyword or "").strip()
    if normalized_keyword:
      statement = statement.where(ForumPost.title.icontains(normalized_keyword, autoescape=True)
        | ForumPost.content.icontains(normalized_keyword, autoescape=True))
    return statement

  def post_summaries(self, post_ids: list[int], user_id: int | None) -> dict[int, tuple[int, int, bool]]:
    if not post_ids:
      return {}
    likes = self.db.execute(select(ForumLike.post_id, func.count(),
      func.max(case((ForumLike.user_id == user_id, 1), else_=0)))
      .where(ForumLike.post_id.in_(post_ids)).group_by(ForumLike.post_id))
    like_counts = {post_id: (count, bool(liked)) for post_id, count, liked in likes}
    comment_counts = dict(self.db.execute(select(ForumComment.post_id, func.count())
      .where(ForumComment.post_id.in_(post_ids)).group_by(ForumComment.post_id)).all())
    return {post_id: (like_counts.get(post_id, (0, False))[0], comment_counts.get(post_id, 0),
      like_counts.get(post_id, (0, False))[1]) for post_id in post_ids}

  def get_post(self, post_id: int) -> ForumPost | None:
    return self.db.get(ForumPost, post_id)

  def find_post_by_attachment(self, stored_name: str) -> ForumPost | None:
    candidates = self.db.scalars(select(ForumPost).where(ForumPost.attachments.contains(stored_name)))
    for post in candidates:
      try:
        attachments = json.loads(post.attachments or "[]")
      except json.JSONDecodeError:
        continue
      if isinstance(attachments, list) and any(
        isinstance(item, dict) and item.get("stored_name") == stored_name for item in attachments
      ):
        return post
    return None

  def get_comment(self, comment_id: int) -> ForumComment | None:
    return self.db.get(ForumComment, comment_id)

  def get_user_avatar_urls(self, user_ids: set[int]) -> dict[int, str | None]:
    if not user_ids:
      return {}
    rows = self.db.execute(select(User.id, User.avatar_url).where(User.id.in_(user_ids))).all()
    return {user_id: avatar_url for user_id, avatar_url in rows}

  def get_course_titles(self, course_ids: set[int]) -> dict[int, str]:
    if not course_ids:
      return {}
    rows = self.db.execute(select(Course.id, Course.title).where(Course.id.in_(course_ids))).all()
    return {course_id: title for course_id, title in rows}

  def get_course(self, course_id: int) -> Course | None:
    return self.db.get(Course, course_id)

  def create_post(
    self,
    title: str,
    content: str,
    author_id: int,
    author_name: str,
    course_id: int | None,
    attachments: str = "[]",
  ) -> ForumPost:
    post = ForumPost(
      title=title,
      content=content,
      attachments=attachments,
      author_id=author_id,
      author_name=author_name,
      course_id=course_id,
    )
    self.db.add(post)
    self.db.commit()
    self.db.refresh(post)
    return post

  def list_comments(self, post_id: int) -> list[ForumComment]:
    return list(self.db.scalars(select(ForumComment).where(ForumComment.post_id == post_id).order_by(ForumComment.id.asc())).all())

  def create_comment(self, post_id: int, author_id: int, author_name: str, content: str) -> ForumComment:
    comment = ForumComment(post_id=post_id, author_id=author_id, author_name=author_name, content=content)
    self.db.add(comment)
    self.db.commit()
    self.db.refresh(comment)
    return comment

  def get_like(self, post_id: int, user_id: int) -> ForumLike | None:
    return self.db.scalar(select(ForumLike).where(ForumLike.post_id == post_id, ForumLike.user_id == user_id))

  def toggle_like(self, post_id: int, user_id: int) -> bool:
    like = self.get_like(post_id, user_id)
    if like:
      self.db.delete(like)
      self.db.commit()
      return False

    self.db.add(ForumLike(post_id=post_id, user_id=user_id))
    self.db.commit()
    return True

  def delete_comment(self, comment: ForumComment) -> None:
    self.db.delete(comment)
    self.db.commit()

  def count_likes(self, post_id: int) -> int:
    return self.db.scalar(select(func.count()).select_from(ForumLike).where(ForumLike.post_id == post_id)) or 0

  def count_comments(self, post_id: int) -> int:
    return self.db.scalar(select(func.count()).select_from(ForumComment).where(ForumComment.post_id == post_id)) or 0

  def delete_post_related(self, post_id: int) -> None:
    self.db.execute(delete(ForumLike).where(ForumLike.post_id == post_id))
    self.db.execute(delete(ForumComment).where(ForumComment.post_id == post_id))

  def delete_post(self, post: ForumPost) -> None:
    try:
      self.delete_post_related(post.id)
      self.db.delete(post)
      self.db.commit()
    except Exception:
      self.db.rollback()
      raise

  def update_post_status(self, post: ForumPost, next_status: str, reviewer_id: int) -> ForumPost:
    post.status = next_status
    post.reviewed_by = reviewer_id
    post.reviewed_at = datetime.now(timezone.utc)
    self.db.add(post)
    self.db.commit()
    self.db.refresh(post)
    return post
