"""add remember me to auth sessions

Revision ID: a3c19e0b7d52
Revises: f82420c97a36

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'a3c19e0b7d52'
down_revision: Union[str, Sequence[str], None] = 'f82420c97a36'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Existing sessions keep their 7 days, new ones default to a short session."""
    op.add_column('auth_sessions', sa.Column('remember_me', sa.Boolean(), server_default=sa.text('true'), nullable=False))
    op.alter_column('auth_sessions', 'remember_me', server_default=sa.text('false'))


def downgrade() -> None:
    op.drop_column('auth_sessions', 'remember_me')
