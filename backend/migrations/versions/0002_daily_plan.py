"""Persist AI daily plans separately from notification preferences."""

from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("daily_plan", sa.JSON, nullable=False, server_default="{}"))


def downgrade():
    op.drop_column("users", "daily_plan")
