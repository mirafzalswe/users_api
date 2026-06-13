# Users API

User management service on **FastAPI**: registration, JWT auth, email/SMS
verification, roles, and automatic cleanup of unverified accounts. Built as an
async modular monolith.

**Stack:** FastAPI · SQLAlchemy 2.0 (async) · PostgreSQL · Alembic · Celery +
Redis · JWT · Docker.

## Quick start (Docker)

```bash
cp .env.example .env
docker compose up --build
```

Brings up five services: `api`, `db` (PostgreSQL), `redis`, `worker` (Celery),
`beat` (scheduler). Migrations run automatically before the API starts.

- Swagger UI: http://localhost:8000/docs
- Health: http://localhost:8000/health

Set `FIRST_ADMIN_EMAIL` / `FIRST_ADMIN_PASSWORD` in `.env` to auto-create an
admin on startup.

## Quick start (local, no Docker)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

export DATABASE_URL="sqlite+aiosqlite:///./users.db"
alembic upgrade head          # required: creates the tables
uvicorn app.main:app --reload
```

> The app does not create tables on startup — always run `alembic upgrade head`
> first, or you'll get `no such table: users`.

## Endpoints

All paths are prefixed with `/api/v1`.

| Method | Path             | Access        | Description                  |
|--------|------------------|---------------|------------------------------|
| POST   | `/auth/signup`   | public        | Register a user              |
| POST   | `/auth/login`    | public        | Get access + refresh tokens  |
| POST   | `/auth/refresh`  | public        | Refresh the access token     |
| POST   | `/auth/verify`   | public        | Confirm a verification code  |
| GET    | `/me`            | authenticated | Current user                 |
| GET    | `/users`         | admin         | List users                   |
| GET    | `/users/{id}`    | admin         | Get user by ID               |
| PATCH  | `/users/{id}`    | self / admin  | Update (partial)             |
| DELETE | `/users/{id}`    | admin         | Delete user                  |

A regular user may edit their own profile; only admins may change roles,
verification status, or other users.

## Example flow

```bash
BASE=http://localhost:8000/api/v1

# 1. Register (returns an unverified user)
curl -X POST $BASE/auth/signup -H 'Content-Type: application/json' \
  -d '{"email":"jane@example.com","password":"password123"}'

# 2. Grab the code from the server console:
#    [DEV] Verification code for jane@example.com: 123456
curl -X POST $BASE/auth/verify -H 'Content-Type: application/json' \
  -d '{"email":"jane@example.com","code":"123456"}'

# 3. Log in
curl -X POST $BASE/auth/login -H 'Content-Type: application/json' \
  -d '{"email":"jane@example.com","password":"password123"}'

# 4. Call a protected endpoint
curl $BASE/me -H "Authorization: Bearer <access_token>"
```

In Swagger, paste the access token into the **Authorize** dialog.

## Auth

- **Access token** — short-lived (15 min), sent as `Authorization: Bearer <token>`.
- **Refresh token** — long-lived (7 days), exchanged at `/auth/refresh`.
- Passwords are hashed with bcrypt; tokens are signed with `JWT_SECRET_KEY`.

## Verification

Signup generates a 6-digit code with a TTL (`VERIFICATION_CODE_TTL_MINUTES`).
Delivery is chosen automatically:

- **`SMTP_HOST` empty** → the code is printed to the console (dev).
- **`SMTP_HOST` set** → the code is emailed over SMTP.

### Email setup (Gmail)

1. Enable 2-Step Verification on the Google account.
2. Create an **App Password**: Google Account → Security → App passwords.
3. Fill `.env`:

```env
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USERNAME=your_email@gmail.com
SMTP_PASSWORD=your_16_char_app_password
SMTP_FROM=your_email@gmail.com
SMTP_USE_TLS=true
```

Any SMTP provider works the same way (Mailgun, SendGrid SMTP, etc.). Verify
with `POST /auth/verify { email, code }`.

> Sending happens inline during signup. For high throughput you'd move it to a
> Celery task so the request isn't blocked.

## Automatic cleanup

The Celery beat task `delete_unverified_users` runs every
`CLEANUP_INTERVAL_SECONDS` (hourly by default) and deletes unverified users
older than `UNVERIFIED_RETENTION_DAYS` (2 days). Run the workers manually if not
using Docker:

```bash
celery -A app.tasks.celery_app.celery_app worker --loglevel=info
celery -A app.tasks.celery_app.celery_app beat   --loglevel=info
```

## Tests

```bash
pytest
```

61 tests covering auth, verification, RBAC, cleanup and the OpenAPI schema. They
run on in-memory SQLite with the DB dependency overridden — no Postgres or Redis
needed.

## Configuration

Everything is set via environment variables (see `.env.example`).

| Variable                      | Default                   | Purpose                |
|-------------------------------|---------------------------|------------------------|
| `DATABASE_URL`                | PostgreSQL (compose)      | Async DB URL           |
| `JWT_SECRET_KEY`              | `change-me-in-production` | JWT signing secret     |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `15`                      | Access token TTL       |
| `REFRESH_TOKEN_EXPIRE_DAYS`   | `7`                       | Refresh token TTL      |
| `UNVERIFIED_RETENTION_DAYS`   | `2`                       | Cleanup window         |
| `CLEANUP_INTERVAL_SECONDS`    | `3600`                    | Cleanup frequency      |
| `FIRST_ADMIN_EMAIL/PASSWORD`  | unset                     | Optional startup admin |

## Layout

```
app/
├── main.py            # app entry, router wiring, admin bootstrap
├── core/              # config, database, security (JWT + hashing)
├── modules/
│   ├── auth/          # signup / login / refresh / verify
│   ├── users/         # /me + user CRUD (router → service → repository → model)
│   └── verification/  # verification codes + notification sender
└── tasks/             # Celery app + cleanup task
alembic/               # migrations
tests/                 # pytest suite
```

Each module is layered: **router** (HTTP) → **service** (logic) → **repository**
(data) → **model** (ORM).

## Known simplifications

- Notifications are a console stub, not a real email/SMS provider.
- No refresh-token rotation or revocation list.
- `bcrypt` truncates passwords beyond 72 bytes (library behavior).
