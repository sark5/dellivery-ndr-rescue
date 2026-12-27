"""persist hybrid conversation state

Revision ID: f6a0017bc750
Revises: 04e57f72531c
Create Date: 2026-12-26 15:34:30.403281

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f6a0017bc750'
down_revision: Union[str, Sequence[str], None] = '04e57f72531c'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_cols = {col['name'] for col in inspector.get_columns('conversations')}
    existing_indexes = {idx['name'] for idx in inspector.get_indexes('conversations')}
    existing_fks = {fk['name'] for fk in inspector.get_foreign_keys('conversations') if fk.get('name')}

    with op.batch_alter_table('conversations', schema=None) as batch_op:
        if 'reason_code' not in existing_cols:
            batch_op.add_column(sa.Column('reason_code', sa.String(length=100), nullable=False, server_default=''))
        if 'brand_id' not in existing_cols:
            batch_op.add_column(sa.Column('brand_id', sa.String(length=36), nullable=True))
        if 'agent_state_ciphertext' not in existing_cols:
            batch_op.add_column(sa.Column('agent_state_ciphertext', sa.Text(), nullable=True))
        if 'tms_api_key_ciphertext' not in existing_cols:
            batch_op.add_column(sa.Column('tms_api_key_ciphertext', sa.Text(), nullable=True))
        if 'last_message_at' not in existing_cols:
            batch_op.add_column(sa.Column('last_message_at', sa.DateTime(timezone=True), nullable=True))
        if 'ix_conversations_brand_id' not in existing_indexes:
            batch_op.create_index(batch_op.f('ix_conversations_brand_id'), ['brand_id'], unique=False)
        if 'fk_conversations_brand_id_brands' not in existing_fks:
            batch_op.create_foreign_key(
                'fk_conversations_brand_id_brands',
                'brands',
                ['brand_id'],
                ['id'],
                ondelete='RESTRICT',
            )


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('conversations', schema=None) as batch_op:
        batch_op.drop_constraint('fk_conversations_brand_id_brands', type_='foreignkey')
        batch_op.drop_index(batch_op.f('ix_conversations_brand_id'))
        batch_op.drop_column('last_message_at')
        batch_op.drop_column('tms_api_key_ciphertext')
        batch_op.drop_column('agent_state_ciphertext')
        batch_op.drop_column('brand_id')
        batch_op.drop_column('reason_code')
