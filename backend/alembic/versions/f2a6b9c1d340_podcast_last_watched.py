"""Store last-watched podcast positions on the account.

Revision ID: f2a6b9c1d340
Revises: c6f28a17d345
"""
from alembic import op
import sqlalchemy as sa

revision = "f2a6b9c1d340"
down_revision = "c6f28a17d345"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("podcasts", sa.Column("last_watched", sa.Float(), nullable=True))


def downgrade():
    op.drop_column("podcasts", "last_watched")
