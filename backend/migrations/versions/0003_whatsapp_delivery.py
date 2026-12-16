"""Persist WhatsApp delivery diagnostics and polling timestamps."""
from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("notifications", sa.Column("error_code", sa.String(20), nullable=True))
    op.add_column("notifications", sa.Column("status_checked_at", sa.DateTime(timezone=True), nullable=True))


def downgrade():
    op.drop_column("notifications", "status_checked_at")
    op.drop_column("notifications", "error_code")
