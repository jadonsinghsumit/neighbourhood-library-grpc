# Neighborhood Library Hub

A full-stack library management system: **FastAPI + PostgreSQL** backend, **Next.js 16** frontend.

Features: overview dashboard, book catalog, member registration (with OTP verification and real-time duplicate email/phone prevention), multi-copy borrow desk with `max_copies_per_title` policy enforcement, grouped return desk with partial check-in and per-copy fine calculation, configurable fine & blacklist policy engine, admin book catalog management, admin member deletion, staff management, and structured audit logging.

---

## Table of Contents

- [Project layout](#project-layout)
- [Option A — Docker Compose](#option-a--docker-compose-recommended)  ← quickest, no local installs needed
- [Option B — Local dev with Conda](#option-b--local-dev-with-conda)  ← for active development
- [First login](#first-login)
- [Environment variables reference](#environment-variables-reference)
- [OTP delivery setup](#otp-delivery-setup)
- [Log files](#log-files)
- [Running tests](#running-tests)
- [API reference](#api-reference)
- [Admin features](#admin-features)
- [Troubleshooting](#troubleshooting)

---

## Project layout

```
library-hub/
├── backend/                   FastAPI app (async SQLAlchemy 2.0, PostgreSQL)
│   ├── app/
│   │   ├── core/              config.py, security.py (bcrypt + JWT)
│   │   ├── models/            SQLAlchemy ORM models
│   │   ├── repositories/      Async data-access layer
│   │   ├── routers/           auth, books, loans, members, policies, admin, staff_mgmt
│   │   ├── services/          library_service.py (business logic + fine engine)
│   │   │   └── otp/           OTP generation & multi-channel delivery
│   │   └── main.py            App factory, logging config, HTTP middleware
│   ├── tests/                 22 backend integration + unit tests
│   ├── requirements.txt       Production dependencies
│   ├── requirements-dev.txt   + pytest, httpx for testing
│   ├── .env                   Your local secrets (not committed with real values)
│   └── .env.example           Template — copy and fill in
├── frontend/                  Next.js 16 app (App Router, Tailwind, TypeScript)
│   ├── src/
│   │   ├── app/               page.tsx (main dashboard)
│   │   ├── components/        BorrowDesk, PolicyManager, StaffManagement, LoginScreen
│   │   ├── contexts/          AuthContext.tsx (session + admin auto-lock)
│   │   └── lib/               logger.ts (structured frontend logging)
│   ├── .env.local             Your local API base URL
│   └── .env.local.example     Template
├── docs/
│   ├── frontend_user_guide.html   Staff & Admin user guide
│   └── backend_api_guide.html     API reference with curl examples
├── .env                       Docker Compose secrets (DB credentials + SECRET_KEY)
├── .env.example               Template for Docker Compose .env
├── docker-compose.yml
└── README.md
```

---

## Option A — Docker Compose (recommended)

> **Prerequisites:** [Docker Desktop](https://www.docker.com/products/docker-desktop/) (Windows/Mac) or Docker Engine + Compose plugin (Linux). Git.

### Step 1 — Clone the repository

```bash
git clone https://github.com/<your-username>/library-hub.git
cd library-hub
```

### Step 2 — Create the root `.env` file

The root `.env` is used by Docker Compose to set database credentials and the JWT secret. Copy the template and fill in your values:

```bash
cp .env.example .env
```

Open `.env` in any text editor and set these three values:

```env
# Generate a secure secret key — run this in your terminal and paste the output:
# python -c "import secrets; print(secrets.token_hex(32))"
SECRET_KEY=paste-your-generated-secret-key-here

# Choose any username and password for the Postgres container
DB_USER=library_user
DB_PASSWORD=choose_a_strong_password
DB_NAME=library_db
```

> **Why SECRET_KEY matters:** it signs every JWT login token. Docker Compose will refuse to start if it is still set to the placeholder value.

### Step 3 — Build and start all containers

```bash
docker compose up --build
```

The first run downloads base images and installs dependencies — this takes 2–5 minutes. Subsequent starts are fast.

You should see lines like:

```
backend   | INFO:     Application startup complete.
frontend  | ▲ Next.js 16.x.x
frontend  | ✓ Ready in Xs
```

### Step 4 — Verify everything is running

Open these URLs in your browser:

| URL | Expected |
|-----|----------|
| http://localhost:3000 | Login screen |
| http://localhost:8000/api/v1/health | `{"status":"ok"}` |
| http://localhost:8000/docs | Swagger API explorer |

### Step 5 — Log in

See [First login](#first-login) below for credentials.

### Stopping and restarting

```bash
# Stop (keeps database data)
docker compose down

# Stop AND delete all data (fresh start)
docker compose down -v

# Restart without rebuilding
docker compose up

# Rebuild after code changes
docker compose up --build
```

---

## Option B — Local dev with Conda

> **Prerequisites:** [Miniconda](https://docs.conda.io/en/latest/miniconda.html) or Anaconda. Git. PostgreSQL 14+ **or** Docker (to run just the DB container).

### Step 1 — Clone the repository

```bash
git clone https://github.com/<your-username>/library-hub.git
cd library-hub
```

### Step 2 — Start PostgreSQL

**Option B1 — Use Docker just for the database** (easiest, no local Postgres install needed):

```bash
# From the library-hub root — starts only the db container
docker compose up db -d
```

The database will be available at `localhost:5432` with the credentials from your root `.env` (see Step 3 of Option A).

**Option B2 — Use a locally installed PostgreSQL:**

```bash
psql -U postgres
```

```sql
CREATE USER library_user WITH PASSWORD 'choose_a_strong_password';
CREATE DATABASE library_db OWNER library_user;
\q
```

Use whatever username, password, and database name you like — just match them in `backend/.env` in the next step.

### Step 3 — Backend setup

```bash
# Create the Python environment (Python 3.11+ works; 3.14 is what was developed on)
conda create -n library-backend python=3.11 -y
conda activate library-backend

cd library-hub/backend
pip install -r requirements-dev.txt
```

Configure the backend environment:

```bash
# .env is already in the repo with placeholder values — edit it directly
# OR copy fresh from the template
cp .env.example .env
```

Open `backend/.env` and set these **required** values:

```env
# Match the credentials you chose in Step 2
DATABASE_URL=postgresql+asyncpg://library_user:choose_a_strong_password@localhost/library_db

# Generate: python -c "import secrets; print(secrets.token_hex(32))"
SECRET_KEY=paste-your-generated-secret-key-here
```

Start the backend:

```bash
# From library-hub/backend/
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

On first start you will see:

```
[Startup] All tables created / verified.
[Startup] Default policies seeded.
[Startup] Neighborhood Library Hub is ready.
```

Verify it is working:

```bash
curl http://localhost:8000/api/v1/health
# Expected: {"status":"ok"}
```

### Step 4 — Frontend setup

Open a **second terminal**:

```bash
conda create -n library-frontend nodejs=20 -y
conda activate library-frontend

cd library-hub/frontend
npm install
```

The `frontend/.env.local` file is already in the repo pointing to `localhost:8000`. If your backend runs on a different port, edit it:

```env
NEXT_PUBLIC_API_BASE=http://localhost:8000/api/v1
```

Start the frontend:

```bash
npm run dev
```

You should see:

```
▲ Next.js 16.x.x
✓ Ready in Xs
```

Open **http://localhost:3000**.

### Step 5 — Running both services together

Keep two terminals open side by side:

| Terminal 1 — Backend | Terminal 2 — Frontend |
|---|---|
| `conda activate library-backend` | `conda activate library-frontend` |
| `cd library-hub/backend` | `cd library-hub/frontend` |
| `uvicorn app.main:app --reload --host 0.0.0.0 --port 8000` | `npm run dev` |

---

## First login

On first startup the backend seeds a default **admin** account automatically.

| Field    | Value     |
|----------|-----------|
| Role     | Admin     |
| Username | `admin`   |
| Password | `admin123` |

> **Change this password immediately** after your first login via the Staff Management tab.

If you need to create the admin manually (e.g. the auto-seed did not run):

```bash
# Run from library-hub/backend/ with the conda env active
python - <<'EOF'
import asyncio, bcrypt
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from app.models.database import StaffUserModel, Base
import os

DATABASE_URL = os.environ["DATABASE_URL"]

async def create_admin():
    engine = create_async_engine(DATABASE_URL)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with Session() as db:
        hashed = bcrypt.hashpw(b"admin123", bcrypt.gensalt()).decode()
        db.add(StaffUserModel(username="admin", password_hash=hashed, role="admin"))
        await db.commit()
    print("Admin created: admin / admin123")

asyncio.run(create_admin())
EOF
```

---

## Environment variables reference

### Root `.env` (Docker Compose only)

| Variable      | Example value          | Purpose                                      |
|---------------|------------------------|----------------------------------------------|
| `SECRET_KEY`  | *(generated)*          | Signs JWT tokens — keep private, never share |
| `DB_USER`     | `library_user`         | Postgres username created in the db container |
| `DB_PASSWORD` | `choose_a_strong_password` | Postgres password                        |
| `DB_NAME`     | `library_db`           | Postgres database name                       |

### `backend/.env` (both options)

| Variable             | Example / Default                                  | Purpose                        |
|----------------------|----------------------------------------------------|--------------------------------|
| `DATABASE_URL`       | `postgresql+asyncpg://library_user:password@localhost/library_db` | Async Postgres connection |
| `SECRET_KEY`         | *(generated)*                                      | JWT signing secret — required  |
| `CORS_ORIGINS`       | `["http://localhost:3000"]`                        | Allowed frontend origins       |
| `DEFAULT_LOAN_DAYS`  | `14`                                               | Default loan period in days    |
| `SMTP_USERNAME`      | `you@gmail.com`                                    | Email OTP sender               |
| `SMTP_PASSWORD`      | *(Gmail App Password)*                             | Use App Password, not login pw |
| `SMTP_FROM_EMAIL`    | `you@gmail.com`                                    | From address for OTP emails    |
| `TWO_FACTOR_API_KEY` | *(from 2factor.in)*                                | SMS OTP — India                |
| `FAST2SMS_API_KEY`   | *(from fast2sms.com)*                              | SMS OTP — India (alternative)  |
| `TWILIO_ACCOUNT_SID` | `ACxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx`               | SMS OTP — international        |
| `TWILIO_AUTH_TOKEN`  | *(Twilio)*                                         | —                              |
| `TWILIO_FROM_NUMBER` | `+1xxxxxxxxxx`                                     | —                              |

### `frontend/.env.local`

| Variable                | Default                              | Purpose               |
|-------------------------|--------------------------------------|-----------------------|
| `NEXT_PUBLIC_API_BASE`  | `http://localhost:8000/api/v1`       | Backend API base URL  |

---

## OTP delivery setup

OTP verification for member registration is **off by default**. Turn it on in the Admin Policies tab after logging in.

When OTP is enabled the backend tries providers in this order, stopping at the first success:

```
Fast2SMS → 2Factor.in → Twilio
```

If **none** are configured the OTP is returned in the API response (`dev_otp`) and displayed on screen — this is the dev/demo mode and works out of the box.

### Gmail (email OTP)

1. Enable 2-Step Verification on your Google account.
2. Go to **Google Account → Security → App Passwords**, create a new app password.
3. Set `SMTP_USERNAME`, `SMTP_PASSWORD` (the app password), and `SMTP_FROM_EMAIL` in `backend/.env`.

### Fast2SMS (SMS OTP — India)

1. Sign up at [fast2sms.com](https://www.fast2sms.com/) and get your API key.
2. Set `FAST2SMS_API_KEY` in `backend/.env`.

### 2Factor.in (SMS OTP — India)

1. Sign up at [2factor.in](https://2factor.in/) and get your API key.
2. Set `TWO_FACTOR_API_KEY` in `backend/.env`.

---

## Log files

Created automatically on first startup — no manual setup needed.

| File | Contents |
|------|----------|
| `logs/library_audit.log` | Combined backend + frontend events (master audit trail) |
| `backend/logs/backend.log` | Backend-only: requests, auth, DB ops, business logic |
| `frontend/logs/frontend.log` | Frontend events forwarded via `/api/v1/logs/frontend` |

| Level | Examples |
|-------|----------|
| DEBUG | JWT decode, DB queries, search |
| INFO | Logins, registrations, borrow/return success |
| WARNING | Login failures, invalid OTPs, fines, blacklist triggers |
| ERROR | SMTP/SMS delivery failures, handler exceptions |
| CRITICAL | DB startup failure, unhandled exceptions |

---

## Running tests

Tests require a running Postgres database. Use the same `DATABASE_URL` from `backend/.env`.

```bash
conda activate library-backend
cd library-hub/backend

pytest -v
# 22 tests: policy engine unit tests + books/loans/members/policies integration tests
```

Frontend TypeScript type check (no browser needed):

```bash
conda activate library-frontend
cd library-hub/frontend

npx tsc --noEmit
```

---

## API reference

Interactive Swagger UI (try any endpoint in the browser):

```
http://localhost:8000/docs
```

ReDoc (read-only, printable):

```
http://localhost:8000/redoc
```

Offline HTML reference: open `docs/backend_api_guide.html` in a browser → *File → Print → Save as PDF*.

Key endpoints summary:

| Method | Path | Auth | Purpose |
|--------|------|------|---------|
| POST | `/api/v1/auth/login` | None | Get JWT token |
| GET | `/api/v1/members/` | Staff | List members |
| POST | `/api/v1/members/` | Staff | Register member |
| POST | `/api/v1/members/pre-verify` | Staff | Send OTP before registration |
| POST | `/api/v1/members/pre-verify/confirm` | Staff | Verify and consume OTP |
| GET | `/api/v1/books/inventory/grouped` | Staff | Inventory grouped by ISBN |
| POST | `/api/v1/books/` | Staff | Add book copies |
| PUT | `/api/v1/books/by-isbn/{isbn}` | Admin | Edit title/author/ISBN/quantity |
| DELETE | `/api/v1/books/by-isbn/{isbn}` | Admin | Delete all copies (none on loan) |
| DELETE | `/api/v1/members/{id}` | Admin | Delete member (no loans, no fines) |
| POST | `/api/v1/loans/borrow` | Staff | Issue a book |
| POST | `/api/v1/loans/return` | Staff | Return a book |
| GET | `/api/v1/policies/tiers` | Staff | List fine tiers |
| PUT | `/api/v1/policies/settings/{key}` | Admin | Change app setting |
| POST | `/api/v1/admin/sync-blacklist` | Admin | Manual blacklist re-scan |
| GET | `/api/v1/staff/` | Admin | List staff accounts |
| POST | `/api/v1/staff/` | Admin | Create staff account |
| POST | `/api/v1/logs/frontend` | None | Frontend log forwarding |

---

## Admin features

### Book catalog management

In the **Inventory & History** tab admins see an **Actions** column with edit (pencil) and delete (trash) per ISBN group.

- **Edit** — change title, author, ISBN, or total copy count inline.
- **Total copies** — floored by the number currently on loan; you can never go below that.
- **Delete** — blocked while any copy is on loan (tooltip shows the count).

### Member deletion

In the **Members & Returns** tab, select a member and use **Delete Member** (admin only).

Blocked if the member has active loans or unpaid fines — both must be cleared first.

### Policy configuration

In the **Admin Policies** tab, configure fine tiers (flat fee + daily increment + blacklist trigger per overdue threshold) and general settings:

| Setting | Purpose |
|---------|---------|
| `max_copies_per_title` | Max simultaneous copies of the same ISBN per member |
| `otp_new_member_email` | Require email OTP on member registration (0=off, 1=on) |
| `otp_new_member_sms` | Require phone OTP on member registration (0=off, 1=on) |

Click **Scan & Enforce** to retroactively apply tier changes to all currently active loans.

---

## Troubleshooting

### `docker compose up` fails with "SECRET_KEY" error

The root `.env` still has the placeholder value. Generate a real key and update it:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
# paste the output as SECRET_KEY= in .env
```

### Backend starts but frontend shows "Failed to fetch"

The frontend cannot reach the backend. Check:

1. Backend container/process is running: `http://localhost:8000/api/v1/health` should return `{"status":"ok"}`.
2. `NEXT_PUBLIC_API_BASE` in `frontend/.env.local` matches the backend URL and port.
3. Docker: both services are in the same compose file and on the same network (they are by default).

### `uvicorn` fails with `asyncpg.exceptions.InvalidCatalogNameError`

The database does not exist yet. Follow Step 2 of Option B to create it, or make sure `docker compose up db` finished before starting the backend.

### Postgres connection refused on port 5432

- **Docker:** the `db` container is not running. Run `docker compose up db -d` first.
- **Local Postgres:** the service is not started. On Linux: `sudo systemctl start postgresql`. On Mac: `brew services start postgresql`.

### `pip install` fails on `bcrypt` or `asyncpg` (Windows)

These packages require a C compiler on Windows. The easiest fix is to run the backend inside WSL (Ubuntu) where the build tools are available, or use Docker (Option A).

### Admin account does not exist after first start

The auto-seed only runs if no admin exists yet. If you wiped and recreated the database, run the manual admin creation script from the [First login](#first-login) section.

### OTP is not delivered (email or SMS)

The SMTP/SMS keys in `backend/.env` may not be set or may be wrong. In that case the system falls back to **dev mode**: the OTP is shown in the API response and displayed on-screen as an amber box. You can use this OTP to complete registration without any delivery credentials configured.
