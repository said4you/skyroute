"""Run against a started demo server with a local Chromium installation."""
import os
from playwright.sync_api import sync_playwright

url = os.environ.get('SKYROUTE_URL', 'http://127.0.0.1:8001')
chromium = os.environ.get('CHROMIUM_PATH', '/usr/bin/chromium')

with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path=chromium, headless=True)
    page = browser.new_page(viewport={'width': 1280, 'height': 800})
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto(url, wait_until='domcontentloaded')
    page.get_by_role('button', name='Search flights').click()
    assert page.get_by_role('heading', name='Available flights').is_visible()
    page.get_by_role('link', name='Book flight').first.click()
    page.get_by_label('Passenger name').fill('Browser Test')
    page.get_by_label('Email address').fill('browser-test@example.com')
    page.get_by_role('button', name='Confirm booking').click()
    booking = page.locator('article').filter(has_text='browser-test@example.com')
    assert booking.count() == 1
    booking.get_by_role('link', name='Edit').click()
    page.get_by_label('Passenger name').fill('Browser Test Updated')
    page.get_by_role('button', name='Save changes').click()
    booking = page.locator('article').filter(has_text='browser-test@example.com')
    assert 'Browser Test Updated' in booking.inner_text()
    page.once('dialog', lambda dialog: dialog.accept())
    booking.get_by_role('button', name='Cancel booking').click()
    assert page.locator('article').filter(has_text='browser-test@example.com').count() == 0
    page.set_viewport_size({'width': 375, 'height': 812})
    for path in ('/', '/flights', '/bookings', '/admin/flights', '/admin/flights/new'):
        page.goto(url + path, wait_until='domcontentloaded')
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), f'Horizontal overflow on {path}'
    assert not errors, errors
    browser.close()
    print('Browser booking CRUD and 375px layout checks passed')
