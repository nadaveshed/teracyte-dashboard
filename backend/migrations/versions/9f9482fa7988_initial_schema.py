"""initial_schema

Revision ID: 9f9482fa7988
Revises:
Create Date: 2026-06-17

Baseline migration for image_records table.
Existing deployments can be stamped with:
    alembic stamp 9f9482fa7988
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '9f9482fa7988'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    from sqlalchemy import inspect as sa_inspect
    existing_tables = sa_inspect(bind).get_table_names()

    if 'image_records' not in existing_tables:
        op.create_table(
            'image_records',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('image_id', sa.String(length=64), nullable=False),
            sa.Column('timestamp', sa.DateTime(), nullable=False),
            sa.Column('intensity_average', sa.Float(), nullable=False),
            sa.Column('focus_score', sa.Float(), nullable=False),
            sa.Column('classification_label', sa.String(length=64), nullable=False),
            sa.Column('histogram_json', sa.Text(), nullable=False),
            sa.Column('image_data_base64', sa.Text(), nullable=True),
            sa.Column('processed_image_base64', sa.Text(), nullable=True),
            sa.Column('created_at', sa.DateTime(), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=True),
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('image_id'),
        )
        # Use op.create_index directly (no batch_alter_table) — it's a new table,
        # no copy needed, and avoids SQLite locking issues.
        op.create_index('ix_image_records_timestamp', 'image_records', ['timestamp'])
        op.create_index('ix_image_records_classification_label', 'image_records', ['classification_label'])
    else:
        # Table already exists (pre-Alembic install) — ensure all columns are present.
        existing_cols = {c['name'] for c in sa_inspect(bind).get_columns('image_records')}
        with op.batch_alter_table('image_records') as batch_op:
            if 'image_data_base64' not in existing_cols:
                batch_op.add_column(sa.Column('image_data_base64', sa.Text(), nullable=True))
            if 'processed_image_base64' not in existing_cols:
                batch_op.add_column(sa.Column('processed_image_base64', sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_index('ix_image_records_classification_label', table_name='image_records')
    op.drop_index('ix_image_records_timestamp', table_name='image_records')
    op.drop_table('image_records')
