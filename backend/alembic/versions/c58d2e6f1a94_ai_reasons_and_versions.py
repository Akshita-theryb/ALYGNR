"""ai reasons, foundation versions and soft delete

Revision ID: c58d2e6f1a94
Revises: a3c19e0b7d52

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = 'c58d2e6f1a94'
down_revision: Union[str, Sequence[str], None] = 'a3c19e0b7d52'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TIMESTAMP = sa.DateTime(timezone=True)
job_status = postgresql.ENUM('running', 'failed', name='job_status', create_type=False)
business_type = postgresql.ENUM('b2b', 'b2c', name='business_type', create_type=False)


def _now_column(name: str) -> sa.Column:
    return sa.Column(name, TIMESTAMP, server_default=sa.text('now()'), nullable=False)


def upgrade() -> None:
    """Upgrade schema."""
    for table in ('users', 'workspaces'):
        op.add_column(table, _now_column('updated_at'))
    for table in ('users', 'workspaces', 'roles'):
        op.add_column(table, sa.Column('deleted_at', TIMESTAMP, nullable=True))

    op.add_column('foundations', _now_column('updated_at'))
    op.drop_column('foundations', 'business_type_reason')
    op.drop_column('foundations', 'business_type')
    op.alter_column('foundations', 'version_no', server_default=sa.text('0'))
    op.execute("UPDATE foundations SET version_no = 0 WHERE status <> 'approved'")

    op.add_column('business_lines', sa.Column('business_type_reason', sa.Text(), nullable=True))
    op.alter_column(
        'business_lines', 'evidence',
        type_=postgresql.JSONB(), existing_type=sa.Text(), postgresql_using='to_jsonb(evidence)',
    )

    op.add_column('foundation_sections', sa.Column('verdict_reason', sa.Text(), nullable=True))
    op.add_column('foundation_sections', sa.Column('fix_reason', sa.Text(), nullable=True))
    op.add_column('foundation_sections', _now_column('created_at'))

    op.add_column('foundation_items', sa.Column('reason', sa.Text(), nullable=True))
    op.add_column('foundation_items', sa.Column('restored_from_version', sa.Integer(), nullable=True))
    op.add_column('foundation_item_sources', sa.Column('location', sa.Text(), nullable=True))
    op.add_column('guided_questions', sa.Column('reason', sa.Text(), nullable=True))

    op.execute("ALTER TYPE stop_reason ADD VALUE IF NOT EXISTS 'max_rounds'")
    job_status.create(op.get_bind())
    op.add_column('foundation_builds', sa.Column('job_status', job_status, nullable=True))
    op.add_column('foundation_builds', sa.Column('job_error', sa.Text(), nullable=True))

    op.create_table('foundation_versions',
    sa.Column('foundation_id', sa.UUID(), nullable=False),
    sa.Column('version_no', sa.Integer(), nullable=False),
    sa.Column('content', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('score', sa.SmallInteger(), nullable=True),
    sa.Column('change_summary', sa.Text(), nullable=True),
    sa.Column('approved_by', sa.UUID(), nullable=False),
    sa.Column('approved_at', TIMESTAMP, server_default=sa.text('now()'), nullable=False),
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.CheckConstraint('score BETWEEN 0 AND 100', name=op.f('ck_foundation_versions_score_range')),
    sa.ForeignKeyConstraint(['approved_by'], ['users.id'], name=op.f('fk_foundation_versions_approved_by')),
    sa.ForeignKeyConstraint(['foundation_id'], ['foundations.id'], name=op.f('fk_foundation_versions_foundation_id')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_foundation_versions')),
    sa.UniqueConstraint('foundation_id', 'version_no', name=op.f('uq_foundation_versions_foundation_id_version_no'))
    )


def downgrade() -> None:
    """Downgrade schema. The two foundations columns come back empty."""
    op.drop_table('foundation_versions')

    op.drop_column('foundation_builds', 'job_error')
    op.drop_column('foundation_builds', 'job_status')
    job_status.drop(op.get_bind())
    op.execute("ALTER TYPE stop_reason RENAME TO stop_reason_old")
    op.execute("CREATE TYPE stop_reason AS ENUM ('complete', 'skipping', 'stopped')")
    op.execute(
        "ALTER TABLE foundation_builds ALTER COLUMN stop_reason TYPE stop_reason USING "
        "(CASE WHEN stop_reason::text = 'max_rounds' THEN 'complete' "
        "ELSE stop_reason::text END)::stop_reason"
    )
    op.execute("DROP TYPE stop_reason_old")

    op.drop_column('guided_questions', 'reason')
    op.drop_column('foundation_item_sources', 'location')
    op.drop_column('foundation_items', 'restored_from_version')
    op.drop_column('foundation_items', 'reason')

    op.drop_column('foundation_sections', 'created_at')
    op.drop_column('foundation_sections', 'fix_reason')
    op.drop_column('foundation_sections', 'verdict_reason')

    op.alter_column(
        'business_lines', 'evidence',
        type_=sa.Text(), existing_type=postgresql.JSONB(),
        postgresql_using="CASE WHEN jsonb_typeof(evidence) = 'string' THEN evidence #>> '{}' ELSE evidence::text END",
    )
    op.drop_column('business_lines', 'business_type_reason')

    op.alter_column('foundations', 'version_no', server_default=sa.text('1'))
    op.execute("UPDATE foundations SET version_no = 1 WHERE version_no = 0")
    op.add_column('foundations', sa.Column('business_type', business_type, nullable=True))
    op.add_column('foundations', sa.Column('business_type_reason', sa.Text(), nullable=True))
    op.drop_column('foundations', 'updated_at')

    for table in ('users', 'workspaces', 'roles'):
        op.drop_column(table, 'deleted_at')
    for table in ('users', 'workspaces'):
        op.drop_column(table, 'updated_at')
