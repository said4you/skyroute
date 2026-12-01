from datetime import datetime
from decimal import Decimal
from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Integer, Numeric, String, UniqueConstraint, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

class Base(DeclarativeBase):
    pass

class SeedMarker(Base):
    __tablename__ = 'seed_markers'
    key: Mapped[str] = mapped_column(String(80), primary_key=True)

class User(Base):
    __tablename__ = 'users'
    __table_args__ = (CheckConstraint("role IN ('user', 'admin')", name='valid_user_role'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(10), default='user')
    is_blocked: Mapped[bool] = mapped_column(Boolean, default=False)
    session_version: Mapped[int] = mapped_column(Integer, default=0)

class Airline(Base):
    __tablename__ = 'airlines'
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    code: Mapped[str] = mapped_column(String(3), unique=True)

class Airport(Base):
    __tablename__ = 'airports'
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    city: Mapped[str] = mapped_column(String(80))
    country: Mapped[str] = mapped_column(String(80))
    iata_code: Mapped[str] = mapped_column(String(3), unique=True)
    timezone: Mapped[str] = mapped_column(String(64))

class Flight(Base):
    __tablename__ = 'flights'
    __table_args__ = (
        CheckConstraint('departure_airport_id <> arrival_airport_id', name='different_airports'),
        CheckConstraint('arrival_at > departure_at', name='valid_times'),
        CheckConstraint('price > 0', name='positive_price'),
        CheckConstraint('capacity > 0', name='positive_capacity'),
        UniqueConstraint('flight_number', 'departure_at', name='flight_departure_unique'),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    airline_id: Mapped[int] = mapped_column(ForeignKey('airlines.id', ondelete='RESTRICT'))
    departure_airport_id: Mapped[int] = mapped_column(ForeignKey('airports.id', ondelete='RESTRICT'))
    arrival_airport_id: Mapped[int] = mapped_column(ForeignKey('airports.id', ondelete='RESTRICT'))
    flight_number: Mapped[str] = mapped_column(String(12))
    departure_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    arrival_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    currency: Mapped[str] = mapped_column(String(3), default='USD')
    capacity: Mapped[int] = mapped_column(Integer)
    airline: Mapped[Airline] = relationship()
    origin: Mapped[Airport] = relationship(foreign_keys=[departure_airport_id])
    destination: Mapped[Airport] = relationship(foreign_keys=[arrival_airport_id])
    bookings: Mapped[list['Booking']] = relationship(back_populates='flight', passive_deletes='all')

class Booking(Base):
    __tablename__ = 'bookings'
    id: Mapped[int] = mapped_column(primary_key=True)
    flight_id: Mapped[int] = mapped_column(ForeignKey('flights.id', ondelete='RESTRICT'), index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey('users.id', ondelete='RESTRICT'), index=True, nullable=True)
    passenger_name: Mapped[str] = mapped_column(String(100))
    passenger_email: Mapped[str] = mapped_column(String(254))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    flight: Mapped[Flight] = relationship(back_populates='bookings')
