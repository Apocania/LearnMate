"""Deduplicate learning progress submissions without changing historical progress."""
from alembic import op
import sqlalchemy as sa

revision = "20261020_0003"
down_revision = "20261020_0002"
branch_labels = None
depends_on = None


def upgrade():
  op.create_table("course_progress_receipts",
    sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    sa.Column("request_id", sa.String(36), primary_key=True),
    sa.Column("course_id", sa.Integer(), sa.ForeignKey("courses.id", ondelete="CASCADE"), nullable=False),
    sa.Column("payload_hash", sa.String(64), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
  )
  op.create_index("ix_course_progress_receipts_course_id", "course_progress_receipts", ["course_id"])


def downgrade():
  op.drop_table("course_progress_receipts")
