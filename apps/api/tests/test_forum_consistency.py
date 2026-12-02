from unittest.mock import Mock

import pytest
from sqlalchemy import event, func, select

from app.modules.auth.models import User
from app.modules.courses.models import Course
from app.modules.forum.models import ForumComment, ForumLike, ForumPost
from app.modules.forum.repository import ForumRepository
from app.modules.forum.service import ForumService


@pytest.mark.parametrize("count", [1, 30])
def test_forum_listing_queries_are_bounded_and_counts_not_multiplied(isolated_db, count):
  db = isolated_db
  user = User(username="forum_reader", role="student", password_hash="unused")
  db.add(user)
  db.flush()
  course = Course(title="Forum course", description="test", teacher_id=user.id, teacher_name="teacher", status="published")
  db.add(course)
  db.flush()
  posts = [ForumPost(title=f"post {i}", content="test", author_id=user.id, author_name=user.username,
    course_id=course.id) for i in range(count)]
  db.add_all(posts)
  db.flush()
  for i in range(3):
    db.add(ForumComment(post_id=posts[0].id, author_id=user.id, author_name=user.username, content=f"comment {i}"))
  db.add(ForumLike(post_id=posts[0].id, user_id=user.id))
  db.add(ForumLike(post_id=posts[0].id, user_id=user.id+100))
  db.commit()
  queries = []
  def record(conn, cursor, statement, parameters, context, executemany):
    if statement.lstrip().upper().startswith("SELECT"):
      queries.append(statement)
  event.listen(db.get_bind(), "before_cursor_execute", record)
  try:
    page = ForumService(db).list_posts(user, page_size=50)
  finally:
    event.remove(db.get_bind(), "before_cursor_execute", record)
  assert page.total == count
  assert sum(p.like_count for p in page.items) == 2
  assert sum(p.comment_count for p in page.items) == 3
  assert sum(p.liked_by_me for p in page.items) == 1
  assert len(queries) == 6


def test_literal_wildcards_do_not_match_every_post(isolated_db):
  db = isolated_db
  db.add_all([ForumPost(title=title, content="test", author_id=1, author_name="reader")
    for title in ["100%", "100X", "with_under", "withXunder"]])
  db.commit()
  assert [p.title for p in ForumService(db).list_posts(keyword="100%").items] == ["100%"]
  assert [p.title for p in ForumService(db).list_posts(keyword="with_").items] == ["with_under"]


def test_delete_failure_preserves_post_comments_and_likes(isolated_db, monkeypatch):
  db = isolated_db
  post = ForumPost(title="rollback", content="test", author_id=1, author_name="reader")
  db.add(post)
  db.flush()
  db.add(ForumComment(post_id=post.id, author_id=1, author_name="reader", content="kept"))
  db.add(ForumLike(post_id=post.id, user_id=1))
  db.commit()
  original_commit = db.commit
  monkeypatch.setattr(db, "commit", Mock(side_effect=RuntimeError("commit failed")))
  with pytest.raises(RuntimeError):
    ForumRepository(db).delete_post(post)
  monkeypatch.setattr(db, "commit", original_commit)
  for model in [ForumPost, ForumComment, ForumLike]:
    assert db.scalar(select(func.count()).select_from(model)) == 1
  ForumRepository(db).delete_post(post)
  for model in [ForumPost, ForumComment, ForumLike]:
    assert db.scalar(select(func.count()).select_from(model)) == 0
