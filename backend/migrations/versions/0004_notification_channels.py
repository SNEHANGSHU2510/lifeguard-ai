"""Keep independent delivery records and store private Telegram account connections."""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "notifications", sa.Column("channel", sa.String(20), nullable=False, server_default="whatsapp")
    )
    op.create_table(
        "telegram_connections",
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("bot_id", sa.String(32), nullable=False),
        sa.Column("chat_id", sa.String(64)),
        sa.Column("link_hash", sa.String(64), unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True)),
        sa.Column("checked_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("bot_id", "chat_id"),
    )
    if op.get_bind().dialect.name == "postgresql":
        op.execute('ALTER TABLE "telegram_connections" ENABLE ROW LEVEL SECURITY')
        op.execute('REVOKE ALL ON TABLE "telegram_connections" FROM anon, authenticated')


def downgrade():
    op.drop_table("telegram_connections")
    # Old code only understands WhatsApp notifications; remove Telegram history on downgrade.
    op.execute("DELETE FROM notifications WHERE channel = 'telegram'")
    op.drop_column("notifications", "channel")
