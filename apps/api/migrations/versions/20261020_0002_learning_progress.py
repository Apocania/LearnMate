"""Track learning progress in the versioned schema (previously startup DDL only)."""
from alembic import op
import sqlalchemy as sa

revision = "20261020_0002"
down_revision = "20260520_0001"
branch_labels = None
depends_on = None


def upgrade():
  op.create_table("course_learning_progress",
    sa.Column("id", sa.Integer(), primary_key=True),
    sa.Column("user_id", sa.Integer(), nullable=False),
    sa.Column("course_id", sa.Integer(), nullable=False),
    sa.Column("progress_percent", sa.Integer(), nullable=False, server_default="0"),
    sa.Column("study_seconds", sa.Integer(), nullable=False, server_default="0"),
    sa.Column("last_position", sa.String(), nullable=False, server_default=""),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    sa.UniqueConstraint("user_id", "course_id", name="uq_course_learning_progress_user_course"),
  )
  for column in ("id", "user_id", "course_id"):
    op.create_index("ix_course_learning_progress_" + column, "course_learning_progress", [column])


def downgrade():
  op.drop_table("course_learning_progress")
