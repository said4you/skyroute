# SkyRoute — progress

## Stage 1 — interface
- Created the initial responsive layout, navigation, search form and three pages.
- Verified `/`, `/flights` and `/bookings` return HTTP 200 using FastAPI TestClient. Pages use empty demonstration states until database integration.

## Stage 2 — database
- PostgreSQL 17 runs in Docker Compose with persistent storage and a health check.
- Added SQLAlchemy models, constraints and Alembic migration. Applied migration and seeded 3 airlines, 6 airports and 12 flights; verified records through SQLAlchemy.

## Stage 3 — application workflows
- Connected flight search, schedule management and booking CRUD to PostgreSQL. Added server-side validation and CSRF protection.
- Locked the flight row when booking, changing capacity or deleting a flight; deletion is blocked while bookings exist.
- Ran PostgreSQL integration tests: 3 passed, including concurrent requests for the last seat, search, CRUD, validation and CSRF.

## Stage 4 — delivery
- Added README with setup, demonstration and test instructions.
- Started the complete application with Docker Compose on port 8001 (port 8000 was occupied).
- Re-ran integration tests: 3 passed. Playwright with local Chromium verified search, booking creation/edit/cancellation and the absence of horizontal overflow on five pages at 375 px.
- Restarted PostgreSQL and web containers; all 12 demo flights remained in the persistent database.
