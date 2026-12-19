# Online Support Ticket Management System

A session-authenticated REST API for support ticket handling, built to the supplied FastAPI. It provides public user registration, login/logout, role-based dashboards, ticket CRUD, an administrator view, event logging, short-lived per-user ticket-list caching, and isolated API/MagicMock tests.

## Technology and data model

- FastAPI, Pydantic 2, SQLAlchemy 2, and SQLite
- Starlette signed-cookie sessions; no JWT
- Python `hashlib` PBKDF2-HMAC password hashing
- Python logging, an in-memory ticket-list cache, Pytest, TestClient, and MagicMock
- Exactly two tables: `users` and `support_tickets`, linked by `support_tickets.user_id` to `users.id` in a one-to-many relationship

## Project layout

```text
.
|-- SourceCode/
|   |-- main.py
|   |-- database.py
|   |-- models.py
|   |-- schemas.py
|   |-- auth.py
|   |-- crud.py
|   |-- cache.py
|   |-- logging_config.py
|   |-- seed_admin.py
|   |-- requirements.txt
|   `-- tests/
|       |-- conftest.py
|       |-- test_api.py
|       `-- test_mocking.py
|-- logs/
|   `-- application.log
|-- Swagger_Screenshots/
|   |-- Positive/
|   |-- Negative/
|   `-- Exceptions/
|-- Pytest_Results/
|-- Scenario_Traceability.csv
`-- README.md
```

## Install and configure

Activate the virtual environment, then install dependencies:

```bash
python -m pip install -r requirements.txt
```

Set a stable, private session key before running the server. Keep it out of source control and logs.

```bash
export SESSION_SECRET="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
```

The SQLite database defaults to `./support_tickets.db`. Set `DATABASE_URL` to use another SQLAlchemy database URL if needed. For HTTPS deployments, set `COOKIE_HTTPS_ONLY=true`.

## Create an administrator

The public registration endpoint always creates a normal user and rejects extra fields such as `role`. Create an administrator through the controlled seed script:

```bash
export ADMIN_EMAIL="admin@example.com"
export ADMIN_PASSWORD="choose-a-private-password"
python -m SourceCode.seed_admin
```

Register normal users with `POST /register`, then log in with `POST /login`. The browser/client keeps the session cookie; `POST /logout` clears it.

## Run

```bash
uvicorn SourceCode.main:app --reload
```

Swagger UI: <http://127.0.0.1:8000/docs>

Available endpoints include `/register`, `/login`, `/logout`, `/dashboard`, `/tickets`, `/tickets/{ticket_id}`, `/admin/dashboard`, `/admin/users`, `/admin/tickets`, and `/admin/tickets/{ticket_id}`. Normal users can only access their own tickets. Cross-user ticket access consistently returns 404. Administrators can access and update any ticket. `GET /tickets` is cached per authenticated user for up to 60 seconds; ticket creation, update, and deletion invalidate affected entries.

Application events are written to `logs/application.log`. The log contains IDs and event details, never passwords, password hashes, or session secrets.

## Tests

```bash
pytest -q
```

Tests use a per-test in-memory SQLite database. `SourceCode/tests/test_mocking.py` overrides the CRUD ticket-store dependency with MagicMock instances for success, not-found, creation, and controlled exception cases. The running application initializes the two tables at startup.

The latest complete test run is recorded in `Pytest_Results/pytest_results.xml`. To rebuild the E01-E06 evidence page from that JUnit file, run `python Pytest_Results/build_exception_evidence.py`; the corresponding screenshots are in `Swagger_Screenshots/Exceptions/`.

## Submission evidence

`Swagger_Screenshots/` contains the executed positive and negative Swagger request/response screenshots and the controlled Pytest exception evidence. `Scenario_Traceability.csv` maps all P01-P17, N01-N18, and E01-E06 scenarios to their screenshots and verified log entries. The JUnit result file and test source are included under `Pytest_Results/` and `tests/`.
