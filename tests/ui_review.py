"""Exercise responsive pages and UI workflows against a running demo server."""
import os
import uuid

from playwright.sync_api import sync_playwright

url = os.environ.get('SKYROUTE_URL', 'http://127.0.0.1:8001')
chromium = os.environ.get('CHROMIUM_PATH', '/usr/bin/chromium')
suffix = uuid.uuid4().hex[:8]
flight_number = f'T{suffix}'.upper()
email = f'ui-{suffix}@example.com'
password = os.environ['SKYROUTE_ADMIN_PASSWORD']

with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path=chromium, headless=True)
    page = browser.new_page(viewport={'width': 1440, 'height': 900})
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto(url + '/register')
    page.get_by_label('Full name').fill('UI Traveler')
    page.get_by_label('Email address').fill(email)
    page.get_by_label('Password').fill('Safe demo passphrase 123!')
    page.get_by_role('button', name='Create account').click()
    assert page.get_by_role('heading', name='Your profile').is_visible()
    page.get_by_role('button', name='Log out').click()
    page.goto(url + '/login')
    page.get_by_label('Email address').fill('admin@skyroute.test')
    page.get_by_label('Password').fill(password)
    page.get_by_role('button', name='Log in').click()
    assert page.get_by_role('heading', name='Your profile').is_visible()
    page.goto(url + '/flights', wait_until='domcontentloaded')
    booking_url = page.get_by_role('link', name='Book flight').first.get_attribute('href')
    page.goto(url + '/admin/flights', wait_until='domcontentloaded')
    edit_url = page.locator('a[href$="/edit"]').first.get_attribute('href')

    for size, viewport in [('desktop', {'width': 1440, 'height': 900}), ('mobile', {'width': 375, 'height': 812})]:
        page.set_viewport_size(viewport)
        for name, path in [('home', '/'), ('flights', '/flights'), ('empty', '/flights?date=1900-01-01'),
                           ('booking', booking_url), ('bookings', '/bookings'), ('admin', '/admin/flights'),
                           ('flight-new', '/admin/flights/new'), ('flight-edit', edit_url), ('dashboard', '/admin'),
                           ('users', '/admin/users'), ('profile', '/profile'), ('login', '/login'), ('register', '/register')]:
            response = page.goto(url + path, wait_until='domcontentloaded')
            assert response.status == 200, (path, response.status)
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), f'Overflow on {size}: {path}'
            if name in ('home', 'flights', 'booking', 'admin'):
                page.screenshot(path=f'/tmp/opencode/skyroute-{name}-{size}.png')
        page.goto(url + edit_url)
        assert page.get_by_role('heading', name='Edit flight').is_visible()

    page.goto(url, wait_until='domcontentloaded')
    destination = page.locator('.destination').first
    assert destination.count() == 1
    destination.click()
    assert 'destination=' in page.url
    page.goto(url + '/flights?date=1900-01-01', wait_until='domcontentloaded')
    page.get_by_role('link', name='Clear filters').click()
    assert page.locator('.flight-ticket').count() > 0

    page.goto(url + booking_url, wait_until='domcontentloaded')
    page.get_by_label('Passenger name').fill('UI Review')
    page.get_by_label('Email address').fill(email)
    page.get_by_role('button', name='Confirm booking').click()
    assert page.get_by_role('status').filter(has_text='booking has been created').is_visible()
    booking = page.locator('article').filter(has_text=email)
    assert booking.count() == 1
    edit_booking_url = booking.get_by_role('link', name='Edit').get_attribute('href')
    for viewport in ({'width': 1440, 'height': 900}, {'width': 375, 'height': 812}):
        page.set_viewport_size(viewport)
        page.goto(url + edit_booking_url, wait_until='domcontentloaded')
        assert page.get_by_role('heading', name='Edit passenger details').is_visible()
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    page.get_by_label('Passenger name').fill('UI Review Updated')
    page.get_by_role('button', name='Save changes').click()
    booking = page.locator('article').filter(has_text=email)
    assert 'UI Review Updated' in booking.inner_text()
    page.once('dialog', lambda dialog: dialog.dismiss())
    booking.get_by_role('button', name='Cancel booking').click()
    assert booking.count() == 1
    page.once('dialog', lambda dialog: dialog.accept())
    booking.get_by_role('button', name='Cancel booking').click()
    assert page.get_by_role('status').filter(has_text='booking has been cancelled').is_visible()
    assert page.locator('article').filter(has_text=email).count() == 0

    page.goto(url + '/admin/flights/new', wait_until='domcontentloaded')
    page.get_by_label('Flight number').fill(flight_number)
    page.get_by_label('Airline').select_option(index=1)
    page.locator('select[name="departure_airport_id"]').select_option(index=1)
    page.locator('select[name="arrival_airport_id"]').select_option(index=2)
    page.get_by_label('Departure (UTC)').fill('2035-06-15T10:00')
    page.get_by_label('Arrival (UTC)').fill('2035-06-15T13:00')
    page.get_by_label('Price', exact=True).fill('150')
    page.get_by_label('Capacity').fill('10')
    page.get_by_role('button', name='Save flight').click()
    row = page.locator('tr').filter(has_text=flight_number)
    assert row.count() == 1
    row.get_by_role('link', name='Edit').click()
    page.get_by_label('Capacity').fill('11')
    page.get_by_role('button', name='Save flight').click()
    row = page.locator('tr').filter(has_text=flight_number)
    assert '11 seats' in row.inner_text()
    page.once('dialog', lambda dialog: dialog.accept())
    row.get_by_role('button', name='Delete').click()
    assert page.locator('tr').filter(has_text=flight_number).count() == 0
    assert not errors, errors
    browser.close()
    print('Desktop/mobile pages, search, booking and flight CRUD passed')
