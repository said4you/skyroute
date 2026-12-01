"""Track demo records already provisioned, even after user deletion."""
from alembic import op
import sqlalchemy as sa

revision = '003'
down_revision = '002'
branch_labels = None
depends_on = None

def upgrade():
    op.create_table('seed_markers', sa.Column('key', sa.String(80), primary_key=True))

def downgrade():
    op.drop_table('seed_markers')
