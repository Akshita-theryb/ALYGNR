"""initial schema

Revision ID: 34123967677e
Revises: 
Create Date: 2026-12-11 14:12:29.175560

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '34123967677e'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("CREATE EXTENSION IF NOT EXISTS citext")
    op.create_table('workspaces',
    sa.Column('name', sa.String(length=255), nullable=False),
    sa.Column('enable_to_access', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_workspaces'))
    )
    op.create_table('users',
    sa.Column('workspace_id', sa.UUID(), nullable=True),
    sa.Column('role', sa.Enum('super_admin', 'company_admin', 'member', name='user_role'), nullable=False),
    sa.Column('full_name', sa.String(length=255), nullable=False),
    sa.Column('email_id', postgresql.CITEXT(), nullable=False),
    sa.Column('password_hash', sa.String(length=255), nullable=False),
    sa.Column('mfa_secret', sa.String(length=255), nullable=True),
    sa.Column('mfa_enabled_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('fail_count', sa.Integer(), server_default='0', nullable=False),
    sa.Column('last_login_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("(role = 'super_admin') = (workspace_id IS NULL)", name=op.f('ck_users_workspace_matches_role')),
    sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], name=op.f('fk_users_workspace_id')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_users')),
    sa.UniqueConstraint('email_id', name=op.f('uq_users_email_id'))
    )
    op.create_index(op.f('ix_users_workspace_id'), 'users', ['workspace_id'], unique=False)
    op.create_table('chat_sessions',
    sa.Column('workspace_id', sa.UUID(), nullable=False),
    sa.Column('module', sa.Enum('foundation_builder', name='chat_module'), nullable=False),
    sa.Column('started_by', sa.UUID(), nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('ended_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.ForeignKeyConstraint(['started_by'], ['users.id'], name=op.f('fk_chat_sessions_started_by')),
    sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], name=op.f('fk_chat_sessions_workspace_id')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_chat_sessions'))
    )
    op.create_index(op.f('ix_chat_sessions_workspace_id'), 'chat_sessions', ['workspace_id'], unique=False)
    op.create_table('foundations',
    sa.Column('workspace_id', sa.UUID(), nullable=False),
    sa.Column('status', sa.Enum('draft', 'approved', name='foundation_status'), server_default='draft', nullable=False),
    sa.Column('business_type', sa.Enum('b2b', 'b2c', name='business_type'), nullable=True),
    sa.Column('business_type_reason', sa.Text(), nullable=True),
    sa.Column('score', sa.SmallInteger(), nullable=True),
    sa.Column('version_no', sa.Integer(), server_default='1', nullable=False),
    sa.Column('approved_by', sa.UUID(), nullable=True),
    sa.Column('approved_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('score BETWEEN 0 AND 100', name=op.f('ck_foundations_score_range')),
    sa.ForeignKeyConstraint(['approved_by'], ['users.id'], name=op.f('fk_foundations_approved_by')),
    sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], name=op.f('fk_foundations_workspace_id')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_foundations')),
    sa.UniqueConstraint('workspace_id', name=op.f('uq_foundations_workspace_id'))
    )
    op.create_table('sources',
    sa.Column('workspace_id', sa.UUID(), nullable=False),
    sa.Column('kind', sa.Enum('link', 'file', name='source_kind'), nullable=False),
    sa.Column('type', sa.String(length=50), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('url', sa.Text(), nullable=True),
    sa.Column('storage_key', sa.Text(), nullable=True),
    sa.Column('mime_type', sa.String(length=255), nullable=True),
    sa.Column('size_bytes', sa.BigInteger(), nullable=True),
    sa.Column('status', sa.Enum('pending', 'reading', 'read', 'partly_read', 'failed', name='source_status'), server_default='pending', nullable=False),
    sa.Column('read_summary', sa.Text(), nullable=True),
    sa.Column('error_message', sa.Text(), nullable=True),
    sa.Column('is_company_terms', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('added_by', sa.UUID(), nullable=True),
    sa.Column('added_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('last_read_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.ForeignKeyConstraint(['added_by'], ['users.id'], name=op.f('fk_sources_added_by')),
    sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], name=op.f('fk_sources_workspace_id')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_sources'))
    )
    op.create_index(op.f('ix_sources_workspace_id'), 'sources', ['workspace_id'], unique=False)
    op.create_table('business_lines',
    sa.Column('foundation_id', sa.UUID(), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('business_type', postgresql.ENUM('b2b', 'b2c', name='business_type', create_type=False), nullable=False),
    sa.Column('note', sa.Text(), nullable=True),
    sa.Column('evidence', sa.Text(), nullable=True),
    sa.Column('position', sa.SmallInteger(), nullable=False),
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.ForeignKeyConstraint(['foundation_id'], ['foundations.id'], name=op.f('fk_business_lines_foundation_id')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_business_lines'))
    )
    op.create_index(op.f('ix_business_lines_foundation_id'), 'business_lines', ['foundation_id'], unique=False)
    op.create_table('chat_history',
    sa.Column('chat_session_id', sa.UUID(), nullable=False),
    sa.Column('seq', sa.Integer(), nullable=False),
    sa.Column('sender', sa.Enum('user', 'assistant', name='sender'), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=True),
    sa.Column('message_type', sa.Enum('text', 'progress', 'question_set', 'answer_set', 'event', name='message_type'), nullable=False),
    sa.Column('content', sa.Text(), nullable=True),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['chat_session_id'], ['chat_sessions.id'], name=op.f('fk_chat_history_chat_session_id')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_chat_history_user_id')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_chat_history')),
    sa.UniqueConstraint('chat_session_id', 'seq', name=op.f('uq_chat_history_chat_session_id_seq'))
    )
    op.create_table('foundation_builds',
    sa.Column('foundation_id', sa.UUID(), nullable=False),
    sa.Column('chat_session_id', sa.UUID(), nullable=False),
    sa.Column('status', sa.Enum('in_progress', 'approved', name='build_status'), server_default='in_progress', nullable=False),
    sa.Column('current_step', sa.Enum('sources', 'analysis', 'lines', 'questions', 'confirm', 'done', name='build_step'), server_default='sources', nullable=False),
    sa.Column('stop_reason', sa.Enum('complete', 'skipping', 'stopped', name='stop_reason'), nullable=True),
    sa.Column('score_start', sa.SmallInteger(), nullable=True),
    sa.Column('score_end', sa.SmallInteger(), nullable=True),
    sa.Column('started_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.CheckConstraint('score_end BETWEEN 0 AND 100', name=op.f('ck_foundation_builds_score_end_range')),
    sa.CheckConstraint('score_start BETWEEN 0 AND 100', name=op.f('ck_foundation_builds_score_start_range')),
    sa.ForeignKeyConstraint(['chat_session_id'], ['chat_sessions.id'], name=op.f('fk_foundation_builds_chat_session_id')),
    sa.ForeignKeyConstraint(['foundation_id'], ['foundations.id'], name=op.f('fk_foundation_builds_foundation_id')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_foundation_builds')),
    sa.UniqueConstraint('chat_session_id', name=op.f('uq_foundation_builds_chat_session_id'))
    )
    op.create_index(op.f('ix_foundation_builds_foundation_id'), 'foundation_builds', ['foundation_id'], unique=False)
    op.create_index('uq_foundation_builds_one_in_progress', 'foundation_builds', ['foundation_id'], unique=True, postgresql_where=sa.text("status = 'in_progress'"))
    op.create_table('source_contents',
    sa.Column('source_id', sa.UUID(), nullable=False),
    sa.Column('position', sa.Integer(), nullable=False),
    sa.Column('location', sa.Text(), nullable=True),
    sa.Column('status', sa.Enum('read', 'skipped', name='content_status'), nullable=False),
    sa.Column('skip_reason', sa.Text(), nullable=True),
    sa.Column('content', sa.Text(), nullable=True),
    sa.Column('fetched_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.ForeignKeyConstraint(['source_id'], ['sources.id'], name=op.f('fk_source_contents_source_id')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_source_contents')),
    sa.UniqueConstraint('source_id', 'position', name=op.f('uq_source_contents_source_id_position'))
    )
    op.create_table('foundation_sections',
    sa.Column('foundation_id', sa.UUID(), nullable=False),
    sa.Column('business_line_id', sa.UUID(), nullable=True),
    sa.Column('section_key', sa.Enum('positioning', 'voice', 'rules', 'offerings', 'pillars', 'problems', 'customers', 'decision', 'industries', 'proof', name='section_key'), nullable=False),
    sa.Column('verdict', sa.Enum('strong', 'needs_work', 'weak', name='verdict'), nullable=True),
    sa.Column('fix_draft', sa.Text(), nullable=True),
    sa.Column('fix_changes', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('fix_status', sa.Enum('open', 'accepted', name='fix_status'), nullable=True),
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("(section_key IN ('positioning', 'voice', 'rules')) = (business_line_id IS NULL)", name=op.f('ck_foundation_sections_section_matches_level')),
    sa.ForeignKeyConstraint(['business_line_id'], ['business_lines.id'], name=op.f('fk_foundation_sections_business_line_id')),
    sa.ForeignKeyConstraint(['foundation_id'], ['foundations.id'], name=op.f('fk_foundation_sections_foundation_id')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_foundation_sections')),
    sa.UniqueConstraint('foundation_id', 'business_line_id', 'section_key', name='uq_foundation_sections_level_section', postgresql_nulls_not_distinct=True)
    )
    op.create_index(op.f('ix_foundation_sections_business_line_id'), 'foundation_sections', ['business_line_id'], unique=False)
    op.create_table('question_rounds',
    sa.Column('build_id', sa.UUID(), nullable=False),
    sa.Column('round_no', sa.SmallInteger(), nullable=False),
    sa.Column('score_before', sa.SmallInteger(), nullable=False),
    sa.Column('score_after', sa.SmallInteger(), nullable=True),
    sa.Column('submitted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('round_no BETWEEN 1 AND 3', name=op.f('ck_question_rounds_round_no_range')),
    sa.CheckConstraint('score_after BETWEEN 0 AND 100', name=op.f('ck_question_rounds_score_after_range')),
    sa.CheckConstraint('score_before BETWEEN 0 AND 100', name=op.f('ck_question_rounds_score_before_range')),
    sa.ForeignKeyConstraint(['build_id'], ['foundation_builds.id'], name=op.f('fk_question_rounds_build_id')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_question_rounds')),
    sa.UniqueConstraint('build_id', 'round_no', name=op.f('uq_question_rounds_build_id_round_no'))
    )
    op.create_table('foundation_items',
    sa.Column('section_id', sa.UUID(), nullable=False),
    sa.Column('text', sa.Text(), nullable=False),
    sa.Column('basis', sa.Enum('source', 'user', 'answer', 'inferred', name='item_basis'), nullable=False),
    sa.Column('details', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('position', sa.SmallInteger(), nullable=False),
    sa.Column('updated_by', sa.UUID(), nullable=True),
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['section_id'], ['foundation_sections.id'], name=op.f('fk_foundation_items_section_id')),
    sa.ForeignKeyConstraint(['updated_by'], ['users.id'], name=op.f('fk_foundation_items_updated_by')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_foundation_items'))
    )
    op.create_index(op.f('ix_foundation_items_section_id'), 'foundation_items', ['section_id'], unique=False)
    op.create_table('guided_questions',
    sa.Column('round_id', sa.UUID(), nullable=False),
    sa.Column('section_id', sa.UUID(), nullable=False),
    sa.Column('position', sa.SmallInteger(), nullable=False),
    sa.Column('question', sa.Text(), nullable=False),
    sa.Column('options', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('multi_select', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('is_permission', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('status', sa.Enum('open', 'answered', 'not_sure', 'skipped', name='question_status'), server_default='open', nullable=False),
    sa.Column('selected_options', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('note', sa.Text(), nullable=True),
    sa.Column('answered_by', sa.UUID(), nullable=True),
    sa.Column('answered_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.ForeignKeyConstraint(['answered_by'], ['users.id'], name=op.f('fk_guided_questions_answered_by')),
    sa.ForeignKeyConstraint(['round_id'], ['question_rounds.id'], name=op.f('fk_guided_questions_round_id')),
    sa.ForeignKeyConstraint(['section_id'], ['foundation_sections.id'], name=op.f('fk_guided_questions_section_id')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_guided_questions'))
    )
    op.create_index(op.f('ix_guided_questions_round_id'), 'guided_questions', ['round_id'], unique=False)
    op.create_index(op.f('ix_guided_questions_section_id'), 'guided_questions', ['section_id'], unique=False)
    op.create_table('contradictions',
    sa.Column('foundation_id', sa.UUID(), nullable=False),
    sa.Column('section_id', sa.UUID(), nullable=False),
    sa.Column('type', sa.Enum('fact', 'policy', 'audience', 'wording', 'duplicate', name='contradiction_type'), nullable=False),
    sa.Column('topic', sa.Text(), nullable=False),
    sa.Column('matters', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('picked_value', sa.Text(), nullable=False),
    sa.Column('picked_source_id', sa.UUID(), nullable=True),
    sa.Column('picked_location', sa.Text(), nullable=True),
    sa.Column('picked_date', sa.Date(), nullable=True),
    sa.Column('picked_item_id', sa.UUID(), nullable=True),
    sa.Column('other_value', sa.Text(), nullable=False),
    sa.Column('other_source_id', sa.UUID(), nullable=True),
    sa.Column('other_location', sa.Text(), nullable=True),
    sa.Column('other_date', sa.Date(), nullable=True),
    sa.Column('other_item_id', sa.UUID(), nullable=True),
    sa.Column('reason', sa.Text(), nullable=False),
    sa.Column('status', sa.Enum('open', 'needs_your_call', 'resolved', name='contradiction_status'), server_default='open', nullable=False),
    sa.Column('resolution', sa.Enum('keep_picked', 'use_other', 'both_true', 'merged', 'kept_both', name='contradiction_resolution'), nullable=True),
    sa.Column('context', sa.Text(), nullable=True),
    sa.Column('decided_by', sa.UUID(), nullable=True),
    sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['decided_by'], ['users.id'], name=op.f('fk_contradictions_decided_by')),
    sa.ForeignKeyConstraint(['foundation_id'], ['foundations.id'], name=op.f('fk_contradictions_foundation_id')),
    sa.ForeignKeyConstraint(['other_item_id'], ['foundation_items.id'], name=op.f('fk_contradictions_other_item_id'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['other_source_id'], ['sources.id'], name=op.f('fk_contradictions_other_source_id')),
    sa.ForeignKeyConstraint(['picked_item_id'], ['foundation_items.id'], name=op.f('fk_contradictions_picked_item_id'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['picked_source_id'], ['sources.id'], name=op.f('fk_contradictions_picked_source_id')),
    sa.ForeignKeyConstraint(['section_id'], ['foundation_sections.id'], name=op.f('fk_contradictions_section_id')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_contradictions'))
    )
    op.create_index(op.f('ix_contradictions_foundation_id'), 'contradictions', ['foundation_id'], unique=False)
    op.create_index(op.f('ix_contradictions_section_id'), 'contradictions', ['section_id'], unique=False)
    op.create_table('foundation_item_lines',
    sa.Column('item_id', sa.UUID(), nullable=False),
    sa.Column('business_line_id', sa.UUID(), nullable=False),
    sa.ForeignKeyConstraint(['business_line_id'], ['business_lines.id'], name=op.f('fk_foundation_item_lines_business_line_id')),
    sa.ForeignKeyConstraint(['item_id'], ['foundation_items.id'], name=op.f('fk_foundation_item_lines_item_id'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('item_id', 'business_line_id', name=op.f('pk_foundation_item_lines'))
    )
    op.create_index(op.f('ix_foundation_item_lines_business_line_id'), 'foundation_item_lines', ['business_line_id'], unique=False)
    op.create_table('foundation_item_sources',
    sa.Column('item_id', sa.UUID(), nullable=False),
    sa.Column('source_id', sa.UUID(), nullable=False),
    sa.ForeignKeyConstraint(['item_id'], ['foundation_items.id'], name=op.f('fk_foundation_item_sources_item_id'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['source_id'], ['sources.id'], name=op.f('fk_foundation_item_sources_source_id')),
    sa.PrimaryKeyConstraint('item_id', 'source_id', name=op.f('pk_foundation_item_sources'))
    )
    op.create_index(op.f('ix_foundation_item_sources_source_id'), 'foundation_item_sources', ['source_id'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_foundation_item_sources_source_id'), table_name='foundation_item_sources')
    op.drop_table('foundation_item_sources')
    op.drop_index(op.f('ix_foundation_item_lines_business_line_id'), table_name='foundation_item_lines')
    op.drop_table('foundation_item_lines')
    op.drop_index(op.f('ix_contradictions_section_id'), table_name='contradictions')
    op.drop_index(op.f('ix_contradictions_foundation_id'), table_name='contradictions')
    op.drop_table('contradictions')
    op.drop_index(op.f('ix_guided_questions_section_id'), table_name='guided_questions')
    op.drop_index(op.f('ix_guided_questions_round_id'), table_name='guided_questions')
    op.drop_table('guided_questions')
    op.drop_index(op.f('ix_foundation_items_section_id'), table_name='foundation_items')
    op.drop_table('foundation_items')
    op.drop_table('question_rounds')
    op.drop_index(op.f('ix_foundation_sections_business_line_id'), table_name='foundation_sections')
    op.drop_table('foundation_sections')
    op.drop_table('source_contents')
    op.drop_index('uq_foundation_builds_one_in_progress', table_name='foundation_builds', postgresql_where=sa.text("status = 'in_progress'"))
    op.drop_index(op.f('ix_foundation_builds_foundation_id'), table_name='foundation_builds')
    op.drop_table('foundation_builds')
    op.drop_table('chat_history')
    op.drop_index(op.f('ix_business_lines_foundation_id'), table_name='business_lines')
    op.drop_table('business_lines')
    op.drop_index(op.f('ix_sources_workspace_id'), table_name='sources')
    op.drop_table('sources')
    op.drop_table('foundations')
    op.drop_index(op.f('ix_chat_sessions_workspace_id'), table_name='chat_sessions')
    op.drop_table('chat_sessions')
    op.drop_index(op.f('ix_users_workspace_id'), table_name='users')
    op.drop_table('users')
    op.drop_table('workspaces')

    for enum_name in (
        'user_role',
        'chat_module',
        'foundation_status',
        'business_type',
        'source_kind',
        'source_status',
        'sender',
        'message_type',
        'build_status',
        'build_step',
        'stop_reason',
        'content_status',
        'section_key',
        'verdict',
        'fix_status',
        'item_basis',
        'question_status',
        'contradiction_type',
        'contradiction_status',
        'contradiction_resolution',
    ):
        op.execute(f'DROP TYPE {enum_name}')
