"""Idempotently add synthetic demo records without changing existing records."""
import json
import os
import secrets
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from argon2 import PasswordHasher
from sqlalchemy import func, select
from app.database import SessionLocal
from app.models import Airline, Airport, Booking, Flight, SeedMarker, User

DATA_DIR = Path(os.getenv('DEMO_DATA_DIR', '/data'))
CREDS = DATA_DIR / 'demo-credentials.json'

def credentials():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if CREDS.exists():
        return json.loads(CREDS.read_text())
    result = {email: secrets.token_urlsafe(18) for email in ['admin@skyroute.test', 'traveler@skyroute.test'] + [f'traveler{i:02d}@skyroute.test' for i in range(1, 21)]}
    fd = os.open(CREDS, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as stream:
        json.dump(result, stream, indent=2)
    return result

def seed():
    creds = credentials()
    hasher = PasswordHasher()
    with SessionLocal.begin() as db:
        airline = db.scalar(select(Airline).where(Airline.code == 'KC'))
        if not airline:
            airline = Airline(name='Air Astana', code='KC')
            db.add(airline)
            db.flush()
        airports = {}
        for name, city, country, code, tz in [
            ('Almaty International Airport', 'Almaty', 'Kazakhstan', 'ALA', 'Asia/Almaty'),
            ('Nursultan Nazarbayev International Airport', 'Astana', 'Kazakhstan', 'NQZ', 'Asia/Almaty'),
            ('Shymkent International Airport', 'Shymkent', 'Kazakhstan', 'CIT', 'Asia/Almaty'),
            ('Aktau International Airport', 'Aktau', 'Kazakhstan', 'SCO', 'Asia/Aqtau'),
            ('Atyrau International Airport', 'Atyrau', 'Kazakhstan', 'GUW', 'Asia/Atyrau'),
            ('Istanbul Airport', 'Istanbul', 'Türkiye', 'IST', 'Europe/Istanbul'),
            ('Frankfurt Airport', 'Frankfurt', 'Germany', 'FRA', 'Europe/Berlin'),
            ('Dubai International Airport', 'Dubai', 'United Arab Emirates', 'DXB', 'Asia/Dubai'),
            ('Heathrow Airport', 'London', 'United Kingdom', 'LHR', 'Europe/London')]:
            airport = db.scalar(select(Airport).where(Airport.iata_code == code))
            if not airport:
                airport = Airport(name=name, city=city, country=country, iata_code=code, timezone=tz)
                db.add(airport)
                db.flush()
            airports[code] = airport
        users = []
        for index, (email, password) in enumerate(creds.items()):
            user = db.scalar(select(User).where(User.email == email))
            if not user:
                name = 'SkyRoute Administrator' if index == 0 else ('Demo Traveler' if index == 1 else f'Demo Traveler {index - 1:02d}')
                user = User(name=name, email=email, password_hash=hasher.hash(password), role='admin' if index == 0 else 'user', is_blocked=False, session_version=0)
                db.add(user)
                db.flush()
            users.append(user)
        routes = [('ALA','NQZ'), ('NQZ','CIT'), ('ALA','SCO'), ('NQZ','GUW'), ('ALA','IST'), ('NQZ','DXB'), ('ALA','FRA'), ('NQZ','LHR'), ('CIT','ALA')]
        start = datetime(2030, 5, 1, 6, tzinfo=timezone.utc)
        for i in range(36):
            number = f'SR{1000+i}'
            flight = db.scalar(select(Flight).where(Flight.flight_number == number, Flight.departure_at == start + timedelta(days=i)))
            flight_key = f'flight:{number}'
            if not flight and db.get(SeedMarker, flight_key):
                continue
            if not flight:
                origin, destination = routes[i % len(routes)]
                departure = start + timedelta(days=i)
                flight = Flight(airline_id=airline.id, departure_airport_id=airports[origin].id, arrival_airport_id=airports[destination].id, flight_number=number, departure_at=departure, arrival_at=departure + timedelta(hours=2 + i % 5), price=Decimal(65 + i * 7), currency='USD', capacity=60 + i % 5 * 20)
                db.add(flight)
                db.flush()
            if not db.get(SeedMarker, flight_key):
                db.add(SeedMarker(key=flight_key))
            user = users[1 + i % (len(users) - 1)]
            booking_key = f'booking:{number}'
            if db.get(SeedMarker, booking_key):
                continue
            booked = db.scalar(select(Booking.id).where(Booking.flight_id == flight.id, Booking.user_id == user.id, Booking.passenger_email == user.email))
            count = db.scalar(select(func.count(Booking.id)).where(Booking.flight_id == flight.id))
            if not booked and count < flight.capacity:
                db.add(Booking(flight_id=flight.id, user_id=user.id, passenger_name=user.name, passenger_email=user.email))
            if booked or count < flight.capacity:
                db.add(SeedMarker(key=booking_key))

if __name__ == '__main__':
    seed()
