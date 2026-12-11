"""add locked_until to users

Revision ID: 2f5b68bb693a
Revises: b7d2f4a91c30
Create Date: 2026-12-11 15:07:59.763311

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '2f5b68bb693a'
down_revision: Union[str, Sequence[str], None] = 'b7d2f4a91c30'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('users', sa.Column('locked_until', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('users', 'locked_until')
