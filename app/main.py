import hmac
import os
import re
import secrets
from datetime import date as date_type, datetime, time, timedelta, timezone
from decimal import Decimal, InvalidOperation

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, InvalidHashError
from email_validator import EmailNotValidError, validate_email
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from starlette.middleware.sessions import SessionMiddleware

from app.database import SessionLocal
from app.models import Airline, Airport, Booking, Flight, User

app = FastAPI()
secret = os.environ.get('SECRET_KEY')
if not secret:
    raise RuntimeError('SECRET_KEY must be set')
hasher = PasswordHasher()


@app.middleware('http')
async def access_control(request: Request, call_next):
    request.state.user = None
    user_id = request.session.get('user_id')
    if isinstance(user_id, int):
        with SessionLocal() as db:
            user = db.get(User, user_id)
            if user and not user.is_blocked and user.session_version == request.session.get('session_version'):
                request.state.user = user
            else:
                request.session.clear()
    path = request.url.path
    protected = path.startswith('/admin') or path.startswith('/bookings') or (path.startswith('/flights/') and path.endswith('/book')) or path == '/profile'
    if protected and not request.state.user:
        if request.method == 'GET':
            return RedirectResponse('/login', status_code=303)
        return HTMLResponse('Authentication required', status_code=401)
    if path.startswith('/admin') and request.state.user.role != 'admin':
        return HTMLResponse('Forbidden', status_code=403)
    return await call_next(request)


app.add_middleware(SessionMiddleware, secret_key=secret, same_site='lax', https_only=os.getenv('COOKIE_SECURE', 'false').lower() == 'true', max_age=60 * 60 * 8)
app.mount('/static', StaticFiles(directory='app/static'), name='static')
templates = Jinja2Templates(directory='app/templates')


def duration(flight):
    minutes = int((flight.arrival_at - flight.departure_at).total_seconds() // 60)
    return f'{minutes // 60}h {minutes % 60:02d}m'


templates.env.filters['duration'] = duration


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


def owned_booking(db, request, booking_id):
    booking = get_or_404(db, Booking, booking_id)
    if request.state.user.role != 'admin' and booking.user_id != request.state.user.id:
        raise HTTPException(404, 'Not found')
    return booking


def normalize_email(value):
    try:
        email = validate_email(str(value).strip(), check_deliverability=False).normalized.lower()
        if len(email) > 254:
            raise ValueError
        return email
    except (EmailNotValidError, ValueError):
        raise ValueError('Enter a valid email address.')


@app.get('/login', response_class=HTMLResponse)
def login_page(request: Request):
    return render(request, 'auth.html', mode='login', values={})


@app.post('/login', response_class=HTMLResponse)
async def login(request: Request):
    form = await form_data(request)
    email = str(form.get('email', '')).strip().lower()
    password = str(form.get('password', ''))
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email))
        try:
            valid = bool(user and len(password) <= 1024 and hasher.verify(user.password_hash, password))
        except (VerificationError, InvalidHashError):
            valid = False
        if not valid or user.is_blocked:
            return render(request, 'auth.html', mode='login', values={'email': email}, error='Invalid credentials or account unavailable.')
        if hasher.check_needs_rehash(user.password_hash):
            user.password_hash = hasher.hash(password)
            db.commit()
        request.session.clear()
        request.session.update(user_id=user.id, session_version=user.session_version)
        return redirect('/profile')


@app.get('/register', response_class=HTMLResponse)
def register_page(request: Request):
    return render(request, 'auth.html', mode='register', values={})


@app.post('/register', response_class=HTMLResponse)
async def register(request: Request):
    form = await form_data(request)
    try:
        name = str(form.get('name', '')).strip()
        email = normalize_email(form.get('email', ''))
        password = str(form.get('password', ''))
        if not name or len(name) > 100:
            raise ValueError('Enter a name of up to 100 characters.')
        if not 12 <= len(password) <= 1024:
            raise ValueError('Password must contain 12–1024 characters.')
        with SessionLocal() as db:
            user = User(name=name, email=email, password_hash=hasher.hash(password), role='user', is_blocked=False, session_version=0)
            db.add(user)
            db.commit()
            request.session.clear()
            request.session.update(user_id=user.id, session_version=user.session_version)
        return redirect('/profile')
    except IntegrityError:
        error = 'An account with this email already exists.'
    except ValueError as exc:
        error = str(exc)
    return render(request, 'auth.html', mode='register', values=form, error=error)


@app.post('/logout')
async def logout(request: Request):
    await form_data(request)
    if request.state.user:
        with SessionLocal.begin() as db:
            user = db.get(User, request.state.user.id)
            if user:
                user.session_version += 1
    request.session.clear()
    return redirect('/')


@app.get('/profile', response_class=HTMLResponse)
def profile(request: Request):
    return render(request, 'profile.html')


@app.get('/admin', response_class=HTMLResponse)
def dashboard(request: Request):
    with SessionLocal() as db:
        counts = {name: db.scalar(select(func.count()).select_from(model)) for name, model in [('users', User), ('flights', Flight), ('bookings', Booking)]}
        return render(request, 'dashboard.html', counts=counts)


@app.get('/admin/users', response_class=HTMLResponse)
def admin_users(request: Request):
    with SessionLocal() as db:
        return render(request, 'users.html', users=db.scalars(select(User).order_by(User.id)).all())


@app.post('/admin/users/{user_id}/block')
async def toggle_user(request: Request, user_id: int):
    await form_data(request)
    with SessionLocal.begin() as db:
        user = get_or_404(db, User, user_id)
        if user.id == request.state.user.id or user.role == 'admin':
            raise HTTPException(403, 'Cannot block an administrator')
        user.is_blocked = not user.is_blocked
        user.session_version += 1
    return redirect('/admin/users')


@app.get('/', response_class=HTMLResponse)
def home(request: Request):
    with SessionLocal() as db:
        destinations = db.execute(
            select(Airport, func.count(Flight.id).label('flight_count'))
            .join(Flight, Flight.arrival_airport_id == Airport.id)
            .group_by(Airport.id)
            .order_by(func.count(Flight.id).desc(), Airport.city)
            .limit(4)
        ).all()
        return render(request, 'home.html', destinations=destinations, **references(db))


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
        rows = db.scalars(select(Booking).where(Booking.user_id == request.state.user.id).order_by(Booking.created_at.desc())).all()
        return render(request, 'bookings.html', bookings=rows, notice=request.session.pop('notice', None))


@app.get('/admin/bookings', response_class=HTMLResponse)
def admin_bookings(request: Request):
    with SessionLocal() as db:
        rows = db.scalars(select(Booking).order_by(Booking.created_at.desc())).all()
        return render(request, 'bookings.html', bookings=rows, notice=request.session.pop('notice', None), all_bookings=True)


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
            db.add(Booking(flight_id=flight_id, user_id=request.state.user.id, passenger_name=name, passenger_email=email))
            db.commit()
            request.session['notice'] = 'Your demonstration booking has been created.'
            return redirect('/bookings')
        except ValueError as exc:
            return render(request, 'booking_form.html', flight=flight, values=form, editing=False, remaining=remaining, error=str(exc))


@app.get('/bookings/{booking_id}/edit', response_class=HTMLResponse)
def booking_edit(request: Request, booking_id: int):
    with SessionLocal() as db:
        booking = owned_booking(db, request, booking_id)
        return render(request, 'booking_form.html', flight=booking.flight, values={'passenger_name': booking.passenger_name, 'passenger_email': booking.passenger_email}, editing=True)


@app.post('/bookings/{booking_id}/edit', response_class=HTMLResponse)
async def booking_update(request: Request, booking_id: int):
    form = await form_data(request)
    with SessionLocal() as db:
        booking = owned_booking(db, request, booking_id)
        try:
            booking.passenger_name, booking.passenger_email = passenger_values(form)
            db.commit()
            request.session['notice'] = 'Your passenger details have been updated.'
            return redirect('/admin/bookings' if request.state.user.role == 'admin' else '/bookings')
        except ValueError as exc:
            return render(request, 'booking_form.html', flight=booking.flight, values=form, editing=True, error=str(exc))


@app.post('/bookings/{booking_id}/delete')
async def booking_delete(request: Request, booking_id: int):
    await form_data(request)
    with SessionLocal() as db:
        booking = owned_booking(db, request, booking_id)
        db.delete(booking)
        db.commit()
    request.session['notice'] = 'Your booking has been cancelled.'
    return redirect('/admin/bookings' if request.state.user.role == 'admin' else '/bookings')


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
