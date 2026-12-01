import re
import uuid
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.database import SessionLocal
from app.main import app, hasher
from app.models import Airline, Airport, Booking, Flight, User


def token(response):
    return re.search(r'name="csrf" value="([^"]+)"', response.text).group(1)


@pytest.fixture
def accounts():
    suffix = uuid.uuid4().hex
    password = 'Integration test password 123!'
    with SessionLocal.begin() as db:
        users = [User(name=role, email=f'{role}-{suffix}@example.com', password_hash=hasher.hash(password), role=role, is_blocked=False, session_version=0) for role in ('admin', 'user')]
        db.add_all(users)
        db.flush()
        result = {user.role: (user.id, user.email, password) for user in users}
    yield result
    with SessionLocal.begin() as db:
        for id, _, _ in result.values():
            for booking in db.scalars(select(Booking).where(Booking.user_id == id)):
                db.delete(booking)
            db.flush()
            user = db.get(User, id)
            if user:
                db.delete(user)


def login(client, account):
    _, email, password = account
    csrf = token(client.get('/login'))
    response = client.post('/login', data={'csrf': csrf, 'email': email, 'password': password}, follow_redirects=False)
    assert response.status_code == 303
    assert 'httponly' in response.headers['set-cookie'].lower()
    return token(client.get('/profile'))


@pytest.fixture
def flight_data():
    with SessionLocal() as db:
        airline = db.scalar(select(Airline.id).limit(1))
        airports = db.scalars(select(Airport.id).limit(2)).all()
    assert airline and len(airports) == 2, 'Seed the database before running tests'
    return {'flight_number': 'T' + uuid.uuid4().hex[:10].upper(), 'airline_id': str(airline),
            'departure_airport_id': str(airports[0]), 'arrival_airport_id': str(airports[1]),
            'departure_at': '2035-06-15T10:00', 'arrival_at': '2035-06-15T13:00',
            'price': '120.00', 'currency': 'USD', 'capacity': '1'}


@pytest.fixture
def created_flight(flight_data, accounts):
    client = TestClient(app)
    csrf = login(client, accounts['admin'])
    response = client.post('/admin/flights/new', data={**flight_data, 'csrf': csrf}, follow_redirects=False)
    assert response.status_code == 303
    with SessionLocal() as db:
        flight_id = db.scalar(select(Flight.id).where(Flight.flight_number == flight_data['flight_number']))
    yield client, csrf, flight_id
    with SessionLocal.begin() as db:
        for booking in db.scalars(select(Booking).where(Booking.flight_id == flight_id)):
            db.delete(booking)
        db.flush()
        flight = db.get(Flight, flight_id)
        if flight:
            db.delete(flight)


def test_search_and_flight_crud(created_flight, flight_data):
    client, csrf, flight_id = created_flight
    assert flight_data['flight_number'] in client.get('/flights', params={'origin': flight_data['departure_airport_id'], 'date': '2035-06-15'}).text
    assert flight_data['flight_number'] not in client.get('/flights', params={'date': '2035-06-16'}).text
    assert 'valid airport and date' in client.get('/flights?date=bad').text
    invalid = client.post(f'/admin/flights/{flight_id}/edit', data={**flight_data, 'arrival_airport_id': flight_data['departure_airport_id'], 'csrf': csrf})
    assert 'Airports must differ' in invalid.text
    updated = client.post(f'/admin/flights/{flight_id}/edit', data={**flight_data, 'price': '222.00', 'csrf': csrf}, follow_redirects=False)
    assert updated.status_code == 303
    with SessionLocal() as db:
        assert str(db.get(Flight, flight_id).price) == '222.00'
    assert client.post(f'/admin/flights/{flight_id}/delete', data={'csrf': csrf}, follow_redirects=False).status_code == 303
    with SessionLocal() as db:
        assert db.get(Flight, flight_id) is None


def test_booking_crud_capacity_and_csrf(created_flight, flight_data):
    client, csrf, flight_id = created_flight
    path = f'/flights/{flight_id}/book'
    assert client.post(path, data={'passenger_name': 'Test', 'passenger_email': 'test@example.com'}).status_code == 403
    invalid = client.post(path, data={'csrf': csrf, 'passenger_name': 'Test', 'passenger_email': 'invalid'})
    assert 'valid email' in invalid.text
    assert client.post(path, data={'csrf': csrf, 'passenger_name': 'Test Person', 'passenger_email': 'test@example.com'}, follow_redirects=False).status_code == 303
    assert 'fully booked' in client.post(path, data={'csrf': csrf, 'passenger_name': 'Another', 'passenger_email': 'another@example.com'}).text
    assert 'Cannot+delete' in client.post(f'/admin/flights/{flight_id}/delete', data={'csrf': csrf}, follow_redirects=False).headers['location']
    with SessionLocal() as db:
        booking_id = db.scalar(select(Booking.id).where(Booking.flight_id == flight_id))
    assert client.post(f'/bookings/{booking_id}/edit', data={'csrf': csrf, 'passenger_name': 'Changed', 'passenger_email': 'changed@example.com'}, follow_redirects=False).status_code == 303
    assert 'Changed' in client.get('/bookings').text
    assert client.post(f'/bookings/{booking_id}/delete', data={'csrf': csrf}, follow_redirects=False).status_code == 303
    with SessionLocal() as db:
        assert db.get(Booking, booking_id) is None


def test_last_seat_concurrent(created_flight, accounts):
    _, _, flight_id = created_flight
    barrier = Barrier(2)
    def book(index):
        client = TestClient(app)
        csrf = login(client, accounts['user'])
        barrier.wait(timeout=10)
        return client.post(f'/flights/{flight_id}/book', data={'csrf': csrf, 'passenger_name': f'Passenger {index}', 'passenger_email': f'person{index}@example.com'}, follow_redirects=False)
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(book, range(2)))
    assert sorted(r.status_code for r in responses) == [200, 303]
    assert any('fully booked' in r.text for r in responses)
    with SessionLocal() as db:
        assert len(db.scalars(select(Booking).where(Booking.flight_id == flight_id)).all()) == 1


def test_access_and_blocking(created_flight, accounts):
    admin, admin_csrf, flight_id = created_flight
    user = TestClient(app)
    csrf = login(user, accounts['user'])
    assert user.get('/admin', follow_redirects=False).status_code == 403
    assert user.post('/admin/flights/new', data={'csrf': csrf}, follow_redirects=False).status_code == 403
    response = admin.post(f'/flights/{flight_id}/book', data={'csrf': admin_csrf, 'passenger_name': 'Private passenger', 'passenger_email': 'private@example.com'}, follow_redirects=False)
    assert response.status_code == 303
    with SessionLocal() as db:
        booking_id = db.scalar(select(Booking.id).where(Booking.flight_id == flight_id))
    assert 'Private passenger' not in user.get('/bookings').text
    assert user.get(f'/bookings/{booking_id}/edit').status_code == 404
    assert user.post(f'/bookings/{booking_id}/delete', data={'csrf': csrf}).status_code == 404
    assert 'Private passenger' in admin.get('/admin/bookings').text
    assert admin.post(f'/admin/users/{accounts["user"][0]}/block', data={'csrf': admin_csrf}).status_code == 200
    assert user.get('/profile', follow_redirects=False).status_code == 303
    assert admin.post(f'/admin/users/{accounts["user"][0]}/block', data={'csrf': admin_csrf}).status_code == 200
    login(user, accounts['user'])


def test_registration_login_logout(accounts):
    client = TestClient(app)
    csrf = token(client.get('/register'))
    assert client.post('/register', data={'csrf': csrf, 'name': 'New User', 'email': 'bad', 'password': 'short'}).status_code == 200
    assert client.post('/login', data={'csrf': csrf, 'email': accounts['user'][1], 'password': 'incorrect password'}).status_code == 200
    csrf = login(client, accounts['user'])
    assert client.get('/profile').status_code == 200
    assert client.post('/logout', data={'csrf': 'invalid'}).status_code == 403
    assert client.post('/logout', data={'csrf': csrf}, follow_redirects=False).status_code == 303
    assert client.get('/profile', follow_redirects=False).status_code == 303
