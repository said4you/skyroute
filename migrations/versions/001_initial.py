"""Initial SkyRoute schema.

Revision ID: 001
"""
from alembic import op
import sqlalchemy as sa

revision = '001'
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    op.create_table('airlines', sa.Column('id', sa.Integer, primary_key=True), sa.Column('name', sa.String(100), nullable=False, unique=True), sa.Column('code', sa.String(3), nullable=False, unique=True))
    op.create_table('airports', sa.Column('id', sa.Integer, primary_key=True), sa.Column('name', sa.String(120), nullable=False), sa.Column('city', sa.String(80), nullable=False), sa.Column('country', sa.String(80), nullable=False), sa.Column('iata_code', sa.String(3), nullable=False, unique=True), sa.Column('timezone', sa.String(64), nullable=False))
    op.create_table('flights', sa.Column('id', sa.Integer, primary_key=True), sa.Column('airline_id', sa.Integer, sa.ForeignKey('airlines.id', ondelete='RESTRICT'), nullable=False), sa.Column('departure_airport_id', sa.Integer, sa.ForeignKey('airports.id', ondelete='RESTRICT'), nullable=False), sa.Column('arrival_airport_id', sa.Integer, sa.ForeignKey('airports.id', ondelete='RESTRICT'), nullable=False), sa.Column('flight_number', sa.String(12), nullable=False), sa.Column('departure_at', sa.DateTime(timezone=True), nullable=False), sa.Column('arrival_at', sa.DateTime(timezone=True), nullable=False), sa.Column('price', sa.Numeric(10, 2), nullable=False), sa.Column('currency', sa.String(3), nullable=False), sa.Column('capacity', sa.Integer, nullable=False), sa.CheckConstraint('departure_airport_id <> arrival_airport_id', name='different_airports'), sa.CheckConstraint('arrival_at > departure_at', name='valid_times'), sa.CheckConstraint('price > 0', name='positive_price'), sa.CheckConstraint('capacity > 0', name='positive_capacity'), sa.UniqueConstraint('flight_number', 'departure_at', name='flight_departure_unique'))
    op.create_table('bookings', sa.Column('id', sa.Integer, primary_key=True), sa.Column('flight_id', sa.Integer, sa.ForeignKey('flights.id', ondelete='RESTRICT'), nullable=False), sa.Column('passenger_name', sa.String(100), nullable=False), sa.Column('passenger_email', sa.String(254), nullable=False), sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()))
    op.create_index('ix_bookings_flight_id', 'bookings', ['flight_id'])

def downgrade():
    op.drop_table('bookings')
    op.drop_table('flights')
    op.drop_table('airports')
    op.drop_table('airlines')
