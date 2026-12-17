"""Additive migration for learning, discussion and teaching tools."""
from alembic import op
import sqlalchemy as sa

revision = '0005'
down_revision = '0004'
branch_labels = depends_on = None


def upgrade():
    if not sa.inspect(op.get_bind()).has_table('learning_records'):
        op.create_table('learning_records',
            sa.Column('id', sa.String(), primary_key=True),
            sa.Column('owner', sa.String(), nullable=False, index=True),
            sa.Column('kind', sa.String(), nullable=False, index=True),
            sa.Column('target', sa.String(), nullable=False, index=True),
            sa.Column('data', sa.JSON(), nullable=False),
            sa.Column('updated', sa.DateTime(timezone=True), nullable=False, index=True))


def downgrade():
    raise RuntimeError("Rétrogradation bloquée pour préserver les données de formation.")

