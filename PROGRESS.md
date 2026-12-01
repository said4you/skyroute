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

## UI/UX refinement
- Refined the home page, database-backed destinations, flight tickets, booking forms and confirmations, booking list, and flight administration while retaining the existing visual identity and application workflows.
- Added an original SVG navigation illustration, responsive layouts, accessible focus states and reduced-motion support.
- Rebuilt and started the web container. PostgreSQL integration tests passed (3 tests); Playwright verified desktop and mobile pages, search, booking and flight CRUD, cancellation confirmation, and horizontal overflow. Reviewed the mobile booking layout after the final adjustment.

## Accounts, portability and final verification
- Added users, Argon2id authentication, signed HttpOnly sessions, role checks, booking ownership, administrator dashboard and user blocking. Existing ownerless bookings remain available to administrators.
- Added Alembic migrations and idempotent demonstration data, local credential generation, a Docker-only setup command, pinned Python dependencies and persistent credential storage.
- A separate Compose project started with a fresh PostgreSQL volume and produced 22 users, 36 flights and 36 bookings. After browser tests and a database/web restart, 23 users, 36 flights and 36 bookings remained; the extra user was created by the browser test.
- Playwright verified desktop/mobile layouts, registration, login, search, booking and flight CRUD. Final container pytest run: 5 passed, 1 upstream TestClient deprecation warning. Compared the result with the original DOCX; details are in FINAL_REPORT.md.
