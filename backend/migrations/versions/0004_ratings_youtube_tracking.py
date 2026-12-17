"""v0.6 : notes 1-5, catégorie/niveau des cours, source YouTube, clics et
impressions de recommandations, comptes simulés, exécutions d'évaluation.

Migration additive uniquement : aucune colonne ni table supprimée. La colonne
historique feedback.useful est conservée (les anciens avis restent lisibles).
"""
from alembic import op
import sqlalchemy as sa

revision = '0004'
down_revision = '0003'
branch_labels = depends_on = None


def upgrade():
    with op.batch_alter_table('courses') as batch:
        batch.add_column(sa.Column('category', sa.String(), nullable=False, server_default=''))
        batch.add_column(sa.Column('level', sa.String(), nullable=False, server_default=''))
    with op.batch_alter_table('resources') as batch:
        batch.add_column(sa.Column('youtube_id', sa.String(), nullable=True))
    with op.batch_alter_table('feedback') as batch:
        batch.add_column(sa.Column('rating', sa.Integer(), nullable=True))
    with op.batch_alter_table('users') as batch:
        batch.add_column(sa.Column('simulated', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_table(
        'ui_events',
        sa.Column('id', sa.String(), primary_key=True),
        sa.Column('user_id', sa.String(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('resource_id', sa.String(), sa.ForeignKey('resources.id'), nullable=False),
        sa.Column('event_type', sa.String(), nullable=False),
        sa.Column('context', sa.String(), nullable=False),
        sa.Column('request_id', sa.String(), nullable=True),
        sa.Column('algorithm', sa.String(), nullable=True),
        sa.Column('rank', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('ix_ui_events_user_id', 'ui_events', ['user_id'])
    op.create_index('ix_ui_events_resource_id', 'ui_events', ['resource_id'])
    op.create_index('ix_ui_events_created_at', 'ui_events', ['created_at'])
    op.create_index('ix_interaction_events_received_at', 'interaction_events', ['received_at'])
    op.create_table(
        'evaluation_runs',
        sa.Column('id', sa.String(), primary_key=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('k', sa.Integer(), nullable=False),
        sa.Column('parameters', sa.JSON(), nullable=False),
        sa.Column('results', sa.JSON(), nullable=False),
    )


def downgrade():
    raise RuntimeError('Downgrade destructif non pris en charge')
