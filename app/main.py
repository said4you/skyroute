import hmac
import os
import re
import secrets
from datetime import date as date_type, datetime, time, timedelta, timezone
from decimal import Decimal, InvalidOperation

from email_validator import EmailNotValidError, validate_email
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from starlette.middleware.sessions import SessionMiddleware

from app.database import SessionLocal
from app.models import Airline, Airport, Booking, Flight

app = FastAPI()
secret = os.environ.get('SECRET_KEY')
if not secret:
    raise RuntimeError('SECRET_KEY must be set')
app.add_middleware(SessionMiddleware, secret_key=secret, same_site='lax')
app.mount('/static', StaticFiles(directory='app/static'), name='static')
templates = Jinja2Templates(directory='app/templates')


def render(request, name, **context):
    if 'csrf' not in request.session:
        request.session['csrf'] = secrets.token_urlsafe(32)
    return templates.TemplateResponse(request=request, name=name, context={'csrf': request.session['csrf'], **context})


async def form_data(request):
    form = dict(await request.form())
    token = form.get('csrf', '')
    if not isinstance(token, str) or not token or not hmac.compare_digest(token.encode(), request.session.get('csrf', '').encode()):
        raise HTTPException(403, 'Invalid CSRF token')
    return form


def redirect(path):
    return RedirectResponse(path, status_code=303)


def get_or_404(db, model, id):
    obj = db.get(model, id)
    if obj is None:
        raise HTTPException(404, 'Not found')
    return obj


def references(db):
    return {'airports': db.scalars(select(Airport).order_by(Airport.city)).all(),
            'airlines': db.scalars(select(Airline).order_by(Airline.name)).all()}


def count_bookings(db, flight_id):
    return db.scalar(select(func.count(Booking.id)).where(Booking.flight_id == flight_id))


@app.get('/', response_class=HTMLResponse)
def home(request: Request):
    with SessionLocal() as db:
        return render(request, 'home.html', **references(db))


@app.get('/flights', response_class=HTMLResponse)
def flights(request: Request, origin: str = '', destination: str = '', date: str = ''):
    with SessionLocal() as db:
        query = select(Flight).order_by(Flight.departure_at)
        error = ''
        try:
            if origin:
                origin_id = int(origin)
                if not 1 <= origin_id <= 2147483647:
                    raise ValueError
                query = query.where(Flight.departure_airport_id == origin_id)
            if destination:
                destination_id = int(destination)
                if not 1 <= destination_id <= 2147483647:
                    raise ValueError
                query = query.where(Flight.arrival_airport_id == destination_id)
            if date:
                start = datetime.combine(date_type.fromisoformat(date), time.min, timezone.utc)
                query = query.where(Flight.departure_at >= start, Flight.departure_at < start + timedelta(days=1))
        except ValueError:
            error = 'Please provide a valid airport and date.'
            query = query.where(False)
        rows = db.scalars(query).all()
        results = [(f, f.capacity - count_bookings(db, f.id)) for f in rows]
        return render(request, 'flights.html', flights=results, error=error, origin=origin, destination=destination, date=date, **references(db))


@app.get('/bookings', response_class=HTMLResponse)
def bookings(request: Request):
    with SessionLocal() as db:
        rows = db.scalars(select(Booking).order_by(Booking.created_at.desc())).all()
        return render(request, 'bookings.html', bookings=rows)


def passenger_values(form):
    name = str(form.get('passenger_name', '')).strip()
    email = str(form.get('passenger_email', '')).strip()
    if not name or len(name) > 100:
        raise ValueError('Enter a passenger name of up to 100 characters.')
    try:
        email = validate_email(email, check_deliverability=False).normalized
    except EmailNotValidError:
        raise ValueError('Enter a valid email address.')
    if len(email) > 254:
        raise ValueError('Email address is too long.')
    return name, email


@app.get('/flights/{flight_id}/book', response_class=HTMLResponse)
def booking_new(request: Request, flight_id: int):
    with SessionLocal() as db:
        flight = get_or_404(db, Flight, flight_id)
        return render(request, 'booking_form.html', flight=flight, values={}, editing=False, remaining=flight.capacity-count_bookings(db, flight_id))


@app.post('/flights/{flight_id}/book', response_class=HTMLResponse)
async def booking_create(request: Request, flight_id: int):
    form = await form_data(request)
    with SessionLocal() as db:
        flight = db.scalar(select(Flight).where(Flight.id == flight_id).with_for_update())
        if not flight:
            raise HTTPException(404, 'Flight not found')
        remaining = flight.capacity - count_bookings(db, flight_id)
        try:
            name, email = passenger_values(form)
            if remaining <= 0:
                raise ValueError('This flight is fully booked.')
            db.add(Booking(flight_id=flight_id, passenger_name=name, passenger_email=email))
            db.commit()
            return redirect('/bookings')
        except ValueError as exc:
            return render(request, 'booking_form.html', flight=flight, values=form, editing=False, remaining=remaining, error=str(exc))


@app.get('/bookings/{booking_id}/edit', response_class=HTMLResponse)
def booking_edit(request: Request, booking_id: int):
    with SessionLocal() as db:
        booking = get_or_404(db, Booking, booking_id)
        return render(request, 'booking_form.html', flight=booking.flight, values={'passenger_name': booking.passenger_name, 'passenger_email': booking.passenger_email}, editing=True)


@app.post('/bookings/{booking_id}/edit', response_class=HTMLResponse)
async def booking_update(request: Request, booking_id: int):
    form = await form_data(request)
    with SessionLocal() as db:
        booking = get_or_404(db, Booking, booking_id)
        try:
            booking.passenger_name, booking.passenger_email = passenger_values(form)
            db.commit()
            return redirect('/bookings')
        except ValueError as exc:
            return render(request, 'booking_form.html', flight=booking.flight, values=form, editing=True, error=str(exc))


@app.post('/bookings/{booking_id}/delete')
async def booking_delete(request: Request, booking_id: int):
    await form_data(request)
    with SessionLocal() as db:
        booking = get_or_404(db, Booking, booking_id)
        db.delete(booking)
        db.commit()
    return redirect('/bookings')


@app.get('/admin/flights', response_class=HTMLResponse)
def manage_flights(request: Request):
    with SessionLocal() as db:
        rows = db.scalars(select(Flight).order_by(Flight.departure_at)).all()
        return render(request, 'manage_flights.html', flights=rows, error=request.query_params.get('error', ''))


def flight_values(form, db):
    try:
        number = str(form.get('flight_number', '')).strip().upper()
        airline_id, origin_id, destination_id = (int(form[k]) for k in ('airline_id', 'departure_airport_id', 'arrival_airport_id'))
        if any(not 1 <= value <= 2147483647 for value in (airline_id, origin_id, destination_id)):
            raise ValueError('Choose valid airline and airports.')
        departure = datetime.fromisoformat(str(form['departure_at'])).replace(tzinfo=timezone.utc)
        arrival = datetime.fromisoformat(str(form['arrival_at'])).replace(tzinfo=timezone.utc)
        price = Decimal(str(form['price']))
        capacity = int(form['capacity'])
        currency = str(form.get('currency', '')).strip().upper()
        if not re.fullmatch(r'[A-Z0-9]{2,12}', number) or not re.fullmatch(r'[A-Z]{3}', currency):
            raise ValueError('Use a 2–12 character flight number and a three-letter currency code.')
        if not db.get(Airline, airline_id) or not db.get(Airport, origin_id) or not db.get(Airport, destination_id):
            raise ValueError('Choose valid airline and airports.')
        if origin_id == destination_id or arrival <= departure:
            raise ValueError('Airports must differ and arrival must be after departure.')
        if not price.is_finite() or price <= 0 or price >= 100000000 or price.as_tuple().exponent < -2 or not 1 <= capacity <= 100000:
            raise ValueError('Enter a valid price (up to two decimals) and capacity (1–100000).')
        return dict(flight_number=number, airline_id=airline_id, departure_airport_id=origin_id, arrival_airport_id=destination_id, departure_at=departure, arrival_at=arrival, price=price, currency=currency, capacity=capacity)
    except (KeyError, TypeError, InvalidOperation, OverflowError):
        raise ValueError('Please fill in all fields with valid values.')


@app.get('/admin/flights/new', response_class=HTMLResponse)
def flight_new(request: Request):
    with SessionLocal() as db:
        return render(request, 'flight_form.html', values={'currency': 'USD'}, editing=False, **references(db))


@app.get('/admin/flights/{flight_id}/edit', response_class=HTMLResponse)
def flight_edit(request: Request, flight_id: int):
    with SessionLocal() as db:
        flight = get_or_404(db, Flight, flight_id)
        values = {key: getattr(flight, key) for key in ('flight_number', 'airline_id', 'departure_airport_id', 'arrival_airport_id', 'price', 'currency', 'capacity')}
        values.update({key: getattr(flight, key).astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M') for key in ('departure_at', 'arrival_at')})
        return render(request, 'flight_form.html', values=values, editing=True, **references(db))


async def save_flight(request, flight_id=None):
    form = await form_data(request)
    with SessionLocal() as db:
        flight = db.scalar(select(Flight).where(Flight.id == flight_id).with_for_update()) if flight_id else Flight()
        if flight is None:
            raise HTTPException(404, 'Flight not found')
        try:
            values = flight_values(form, db)
            if flight_id and values['capacity'] < count_bookings(db, flight_id):
                raise ValueError('Capacity cannot be lower than the number of bookings.')
            for key, value in values.items():
                setattr(flight, key, value)
            db.add(flight)
            db.commit()
            return redirect('/admin/flights')
        except (ValueError, IntegrityError) as exc:
            db.rollback()
            error = 'A flight with this number and departure time already exists.' if isinstance(exc, IntegrityError) else str(exc)
            return render(request, 'flight_form.html', values=form, editing=bool(flight_id), error=error, **references(db))


@app.post('/admin/flights/new')
async def flight_create(request: Request):
    return await save_flight(request)


@app.post('/admin/flights/{flight_id}/edit')
async def flight_update(request: Request, flight_id: int):
    return await save_flight(request, flight_id)


@app.post('/admin/flights/{flight_id}/delete')
async def flight_delete(request: Request, flight_id: int):
    await form_data(request)
    with SessionLocal() as db:
        flight = db.scalar(select(Flight).where(Flight.id == flight_id).with_for_update())
        if not flight:
            raise HTTPException(404, 'Flight not found')
        if count_bookings(db, flight_id):
            return redirect('/admin/flights?error=Cannot+delete+a+flight+with+bookings.')
        db.delete(flight)
        db.commit()
    return redirect('/admin/flights')
