"""Add private resume text versions."""
from alembic import op
import sqlalchemy as sa

revision = "d82e7b19c451"
down_revision = "c9af1e72a857"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table("resume_versions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("resume_text", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_resume_versions_user_id", "resume_versions", ["user_id"])

def downgrade():
    op.drop_index("ix_resume_versions_user_id", table_name="resume_versions")
    op.drop_table("resume_versions")
