"""roles per workspace and build activity

Revision ID: b7d2f4a91c30
Revises: 34123967677e

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = 'b7d2f4a91c30'
down_revision: Union[str, Sequence[str], None] = '34123967677e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('roles',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('name', sa.String(length=50), nullable=False),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_roles')),
    sa.UniqueConstraint('name', name=op.f('uq_roles_name'))
    )
    op.create_table('users_workspace_roles',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('workspace_id', sa.UUID(), nullable=True),
    sa.Column('role_id', sa.UUID(), nullable=False),
    sa.ForeignKeyConstraint(['role_id'], ['roles.id'], name=op.f('fk_users_workspace_roles_role_id')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_users_workspace_roles_user_id')),
    sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], name=op.f('fk_users_workspace_roles_workspace_id')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_users_workspace_roles')),
    sa.UniqueConstraint('user_id', 'workspace_id', name=op.f('uq_users_workspace_roles_user_id_workspace_id'), postgresql_nulls_not_distinct=True)
    )
    op.create_index(op.f('ix_users_workspace_roles_workspace_id'), 'users_workspace_roles', ['workspace_id'])
    op.create_index(op.f('ix_users_workspace_roles_role_id'), 'users_workspace_roles', ['role_id'])

    op.execute("""
        INSERT INTO roles (name, description) VALUES
        ('alygnr_team', 'ALYGNR team'),
        ('company_admin', 'Builds and approves the Foundation, invites people'),
        ('member', 'Can view the Foundation')
    """)
    op.execute("""
        INSERT INTO users_workspace_roles (user_id, workspace_id, role_id)
        SELECT u.id, u.workspace_id, r.id FROM users u JOIN roles r
        ON r.name = CASE u.role::text WHEN 'super_admin' THEN 'alygnr_team' ELSE u.role::text END
    """)

    op.drop_constraint(op.f('ck_users_workspace_matches_role'), 'users', type_='check')
    op.drop_index(op.f('ix_users_workspace_id'), table_name='users')
    op.drop_constraint(op.f('fk_users_workspace_id'), 'users', type_='foreignkey')
    op.drop_column('users', 'workspace_id')
    op.drop_column('users', 'role')
    op.drop_column('users', 'mfa_secret')
    op.execute('DROP TYPE user_role')
    op.drop_column('workspaces', 'enable_to_access')

    op.add_column('foundation_builds', sa.Column('last_activity_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False))


def downgrade() -> None:
    """Downgrade schema. Works only while every user has exactly one role."""
    op.drop_column('foundation_builds', 'last_activity_at')
    op.add_column('workspaces', sa.Column('enable_to_access', sa.Boolean(), server_default=sa.text('true'), nullable=False))

    op.execute("CREATE TYPE user_role AS ENUM ('super_admin', 'company_admin', 'member')")
    op.add_column('users', sa.Column('mfa_secret', sa.String(length=255), nullable=True))
    op.add_column('users', sa.Column('role', postgresql.ENUM(name='user_role', create_type=False), nullable=True))
    op.add_column('users', sa.Column('workspace_id', sa.UUID(), nullable=True))
    op.execute("""
        UPDATE users u SET workspace_id = m.workspace_id,
            role = (CASE r.name WHEN 'alygnr_team' THEN 'super_admin' ELSE r.name END)::user_role
        FROM users_workspace_roles m JOIN roles r ON r.id = m.role_id
        WHERE m.user_id = u.id
    """)
    op.alter_column('users', 'role', nullable=False)
    op.create_foreign_key(op.f('fk_users_workspace_id'), 'users', 'workspaces', ['workspace_id'], ['id'])
    op.create_index(op.f('ix_users_workspace_id'), 'users', ['workspace_id'])
    op.create_check_constraint(op.f('ck_users_workspace_matches_role'), 'users', "(role = 'super_admin') = (workspace_id IS NULL)")

    op.drop_table('users_workspace_roles')
    op.drop_table('roles')
