"""Add accounts while retaining legacy bookings without an owner."""
from alembic import op
import sqlalchemy as sa

revision = '002'
down_revision = '001'
branch_labels = None
depends_on = None

def upgrade():
    op.create_table('users',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('name', sa.String(100), nullable=False),
        sa.Column('email', sa.String(254), nullable=False),
        sa.Column('password_hash', sa.String(255), nullable=False),
        sa.Column('role', sa.String(10), nullable=False),
        sa.Column('is_blocked', sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column('session_version', sa.Integer, nullable=False, server_default='0'),
        sa.CheckConstraint("role IN ('user', 'admin')", name='valid_user_role'))
    op.create_index('ix_users_email', 'users', ['email'], unique=True)
    op.add_column('bookings', sa.Column('user_id', sa.Integer, nullable=True))
    op.create_foreign_key('fk_bookings_user_id', 'bookings', 'users', ['user_id'], ['id'], ondelete='RESTRICT')
    op.create_index('ix_bookings_user_id', 'bookings', ['user_id'])

def downgrade():
    op.drop_index('ix_bookings_user_id', table_name='bookings')
    op.drop_constraint('fk_bookings_user_id', 'bookings', type_='foreignkey')
    op.drop_column('bookings', 'user_id')
    op.drop_index('ix_users_email', table_name='users')
    op.drop_table('users')
