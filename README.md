# Neighborhood Library Hub

A full-stack library management system: **FastAPI + gRPC + PostgreSQL** backend, **Next.js 16** frontend.

Features: overview dashboard, book catalog, member registration (with OTP verification and real-time duplicate email/phone prevention), multi-copy borrow desk with `max_copies_per_title` policy enforcement, grouped return desk with partial check-in and per-copy fine calculation, configurable fine & blacklist policy engine, admin book catalog management, admin member deletion, staff management, and structured audit logging.

**Architecture:** all business logic runs in an internal **gRPC server** (port 50051). A thin **FastAPI HTTP gateway** (port 8000) translates every REST call into a gRPC call and returns the result — the frontend is completely unchanged.

---

## Table of Contents

- [gRPC architecture](#grpc-architecture)
- [Generating proto stubs](#generating-proto-stubs)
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

## gRPC architecture

```
Browser / mobile
     │  HTTP/JSON  (REST — unchanged for the frontend)
     ▼
┌────────────────────────────────────────┐
│  FastAPI HTTP gateway  :8000           │  ← thin translators only
│  routers/auth.py                       │    JWT validation stays here
│  routers/books.py                      │    grpc_client.py builds stubs
│  routers/…                             │
└──────────────────┬─────────────────────┘
                   │  gRPC / protobuf  (localhost:50051, same process)
                   ▼
┌────────────────────────────────────────┐
│  gRPC server  :50051  (internal only)  │  ← all business logic lives here
│  grpc_server/servicers.py              │    LibraryRepository, LibraryService
│                                        │    OTP service, fine engine
└──────────────────┬─────────────────────┘
                   │  asyncpg
                   ▼
            PostgreSQL :5432
```

Both servers run in the **same Python process** — the gRPC server is started inside FastAPI's `lifespan` context manager and shares the same asyncio event loop as uvicorn. The gRPC port (50051) is **never exposed to the internet** — it is only called by the in-process HTTP gateway.

The contract between the two layers is defined in **`backend/proto/library.proto`** (Proto3). Every service, message, and field is defined there. The generated Python stubs (`library_pb2.py` / `library_pb2_grpc.py`) in `backend/app/grpc_generated/` are committed to the repo and regenerated with `make proto` when the proto changes.

---

## Generating proto stubs

### Recommended: grpcio-tools (pip — works everywhere)

```bash
# From the library-hub root:
cd library-hub

# One-time: install grpcio-tools
pip install "grpcio-tools>=1.65.0"

# Generate stubs (run whenever proto/library.proto changes)
make proto
```

`make proto` runs:
```bash
python -m grpc_tools.protoc \
    --proto_path=backend/proto \
    --python_out=backend/app/grpc_generated \
    --grpc_python_out=backend/app/grpc_generated \
    library.proto
# then fixes the generated import for package compatibility
```

It produces two files:
- `backend/app/grpc_generated/library_pb2.py` — message classes
- `backend/app/grpc_generated/library_pb2_grpc.py` — service stubs and servicer base classes

### Alternative: stand-alone protoc binary

Use this if you need the official `protoc` binary (e.g. for CI, multi-language projects, or linting proto files with `buf`).

**Latest versions (check for newer):**
- protoc: [github.com/protocolbuffers/protobuf/releases](https://github.com/protocolbuffers/protobuf/releases) — currently **v27.3**
- grpcio: [github.com/grpc/grpc/releases](https://github.com/grpc/grpc/releases) — currently **v1.65.1**

```bash
# 1. Download protoc binary for your platform (Linux x86-64 shown; change for Mac/Win)
PROTOC_VERSION=27.3
curl -sL \
  https://github.com/protocolbuffers/protobuf/releases/download/v${PROTOC_VERSION}/protoc-${PROTOC_VERSION}-linux-x86_64.zip \
  -o /tmp/protoc.zip
unzip -oq /tmp/protoc.zip -d /tmp/protoc
chmod +x /tmp/protoc/bin/protoc

# 2. Install grpcio-tools for the grpc_python_out plugin
pip install "grpcio-tools>=1.65.0"

# 3. Generate stubs
cd library-hub/backend
/tmp/protoc/bin/protoc \
  --proto_path=proto \
  --python_out=app/grpc_generated \
  --plugin=protoc-gen-grpc_python=$(python -c "import grpc_tools; import os; print(os.path.join(os.path.dirname(grpc_tools.__file__), '_protoc_compiler.cpython-311-x86_64-linux-gnu.so'))") \
  --grpc_python_out=app/grpc_generated \
  library.proto

# 4. Fix the package import
sed -i 's/^import library_pb2 as library__pb2/from app.grpc_generated import library_pb2 as library__pb2/' \
    app/grpc_generated/library_pb2_grpc.py
```

> **Docker:** the Dockerfile runs `make proto` equivalent steps automatically during `docker build`, so you never need to run it manually for the Docker path.

---

## Project layout

```
library-hub/
├── backend/
│   ├── proto/
│   │   └── library.proto          Source of truth for all gRPC services & messages
│   ├── app/
│   │   ├── grpc_generated/        Auto-generated pb2 stubs (regenerate with make proto)
│   │   │   ├── library_pb2.py
│   │   │   └── library_pb2_grpc.py
│   │   ├── grpc_server/
│   │   │   └── servicers.py       All 8 gRPC servicers (business logic lives here)
│   │   ├── grpc_client.py         Shared channel + stub factory for the HTTP gateway
│   │   ├── core/                  config.py, security.py (bcrypt + JWT)
│   │   ├── models/                SQLAlchemy ORM models (unchanged)
│   │   ├── repositories/          Async data-access layer (unchanged)
│   │   ├── routers/               Thin HTTP → gRPC gateway wrappers
│   │   │   ├── auth.py, books.py, loans.py, members.py
│   │   │   ├── policies.py, admin.py, staff_mgmt.py, logs.py
│   │   │   └── _grpc_helpers.py   Shared error-mapping + message converters
│   │   ├── services/              library_service.py (fine engine, blacklist)
│   │   │   └── otp/               OTP generation & multi-channel delivery
│   │   └── main.py                App factory — starts gRPC + HTTP in one process
│   ├── tests/                     Backend integration + unit tests
│   ├── requirements.txt           Production dependencies (includes grpcio)
│   ├── requirements-dev.txt       + pytest, httpx for testing
│   ├── .env                       Your local secrets (placeholder values committed)
│   └── .env.example               Template — copy and fill in
├── frontend/                      Next.js 16 app (App Router, Tailwind, TypeScript)
│   ├── src/
│   │   ├── app/                   page.tsx (main dashboard)
│   │   ├── components/            BorrowDesk, PolicyManager, StaffManagement, LoginScreen
│   │   ├── contexts/              AuthContext.tsx (session + admin auto-lock)
│   │   └── lib/                   logger.ts (structured frontend logging)
│   ├── .env.local                 Your local API base URL
│   └── .env.local.example         Template
├── docs/
│   ├── frontend_user_guide.html   Staff & Admin user guide
│   └── backend_api_guide.html     API reference with curl examples
├── Makefile                       proto generation, dev server shortcuts
├── .env                           Docker Compose secrets (DB credentials + SECRET_KEY)
├── .env.example                   Template for Docker Compose .env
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

First, generate a secret key. Run this command in your terminal:

```bash
python -c "import secrets; print(secrets.token_hex(64))"
```

It prints a 128-character random string like:
```
a3f8c2e1d94b7065f231a8c4e76b0d3f9182a47c5e0b6d8f3c1a29e74b05c6d8f2a41b9c73e5d0f8b2640e9c7f31a58d
```

Copy that output, then open `.env` and fill in the three values:

```env
# Paste the output of the command above
SECRET_KEY=a3f8c2e1d94b7065f231a8c4e76b0d3f9182a47c5e0b6d8f3c1a29e74b05c6d8f2a41b9c73e5d0f8b2640e9c7f31a58d

# Choose any username and password for the Postgres container
DB_USER=library_user
DB_PASSWORD=choose_a_strong_password
DB_NAME=library_db
```

> **Why SECRET_KEY matters:** it signs every JWT login token. Docker Compose will refuse to start if it is still set to the placeholder value. The `token_hex(64)` command generates 512 bits of cryptographic randomness — safe for production.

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

**Follow steps3 its covered under it**
Use whatever username, password, and database name you like — just match them in `backend/.env` in the next step.

### Step 3 — Backend setup

```bash
# Create the Python environment (Python 3.11+ works; 3.14 is what was developed on)
conda create -n library-backend python=3.14 -y
conda activate library-backend

cd library-hub/backend

# 1. Install conda-managed packages first (PostgreSQL client + asyncpg binary)
#    postgresql  -> provides the psql CLI tool and the libpq headers asyncpg needs
#    asyncpg     -> pre-built binary from conda-forge; avoids compiler issues on WSL
```bash
conda install -c conda-forge --file conda-packages.txt
mkdir -p ~/postgres-data-grpc
initdb -D ~/postgres-data-grpc
pg_ctl -D ~/postgres-data-grpc -l ~/postgres-data-grpc/postgresql.log start
psql -d postgres
```

```sql
CREATE USER library_user WITH PASSWORD 'choose_a_strong_password';
CREATE DATABASE library_db OWNER library_user;
\q
```

# 2. Install remaining Python dependencies via pip
pip install -r requirements-dev.txt
```

Configure the backend environment:

```bash
# .env is already in the repo with placeholder values — edit it directly
# OR copy fresh from the template
cp .env.example .env
```

Open `backend/.env` and set these **required** values:

Generate a secret key (if you haven't already done so for Option A):

```bash
python -c "import secrets; print(secrets.token_hex(64))"
```

Then set these values in `backend/.env`:

```env
# Match the credentials you chose in Step 2
DATABASE_URL=postgresql+asyncpg://library_user:choose_a_strong_password@localhost/library_db

# Paste the output of the command above
SECRET_KEY=a3f8c2e1d94b7065f231a8c4e76b0d3f9182a47c5e0b6d8f3c1a29e74b05c6d8f2a41b9c73e5d0f8b2640e9c7f31a58d
```

**Generate gRPC stubs** (required once, and again any time `proto/library.proto` changes):

```bash
# From library-hub/backend/ — install grpcio-tools if not already present
pip install "grpcio-tools>=1.65.0"

# Generate: creates app/grpc_generated/library_pb2.py + library_pb2_grpc.py
cd ..   # back to library-hub root
make proto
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
[Startup] gRPC server listening on port 50051
[Startup] gRPC client channel ready → localhost:50051
[Startup] Neighborhood Library Hub is ready. HTTP on :8000 | gRPC on :50051
```

Verify it is working:

```bash
curl http://localhost:8000/api/v1/health
# Expected: {"status":"ok"}
```

### Step 4 — Frontend setup

Open a **second terminal**:

```bash
conda create -n library-frontend -y
conda activate library-frontend

cd library-hub/frontend

# Install conda-managed packages (Node.js 20 + bundled npm)
conda install --file conda-packages.txt -c conda-forge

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

On first startup the backend seeds a default **admin** account automatically. This applies to **both Docker Compose and local conda dev**. No extra step needed.

| Field    | Value     |
|----------|-----------|
| Role     | Admin     |
| Username | `admin`   |
| Password | `admin1234` |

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
        hashed = bcrypt.hashpw(b"admin1234", bcrypt.gensalt()).decode()
        db.add(StaffUserModel(username="admin", password_hash=hashed, role="admin"))
        await db.commit()
    print("Admin created: admin / admin1234")

asyncio.run(create_admin())
EOF
```

---

## Environment variables reference

### Understanding which `.env` file to use

There are **four** environment files in this project. Each is read by a different runtime — they do not overlap.

| File | Read by | When it applies |
|------|---------|-----------------|
| `.env.example` | Nobody — it is a template | Always present in the repo; copy it to create `.env` |
| `.env` (root) | **Docker Compose** | Only when you run `docker compose up` |
| `backend/.env` | **Python / uvicorn** (via `python-dotenv`) | Only when you run `uvicorn` locally (Option B) |
| `frontend/.env.local` | **Next.js** dev server / build | Always; only holds the backend URL — no secrets |

**Where to put `SECRET_KEY`:**

> **Using Docker Compose (Option A)?** → put it in the **root `.env`**
> Docker Compose injects it as a container environment variable — `backend/.env` is ignored when running inside Docker.

> **Running locally with uvicorn (Option B)?** → put it in **`backend/.env`**
> Python-dotenv loads it at startup — the root `.env` is ignored in this case.

> **Using both?** → put it in **both files** with the same value so switching between Docker and local dev works seamlessly.

```
docker compose up
    └─ reads root .env ──► injected into container ──► app/core/config.py

uvicorn app.main:app  (local)
    └─ python-dotenv loads backend/.env ──► app/core/config.py
```

`frontend/.env.local` only contains `NEXT_PUBLIC_API_BASE` (the backend URL). It never holds secrets.

---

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

### `RuntimeError: gRPC channel not initialised`

The gRPC server and client channel are started in the FastAPI lifespan. This error means an endpoint was called before the lifespan completed (very early startup), or the app was imported without being started via uvicorn. Ensure you start the app with `uvicorn app.main:app …` rather than importing the `app` object directly.

### `ModuleNotFoundError: No module named 'library_pb2'`

The gRPC stubs have not been generated yet. Run:

```bash
# From library-hub root
make proto
```

If `make` is not available (Windows without WSL), run the command directly:

```bash
cd backend
python -m grpc_tools.protoc \
    --proto_path=proto \
    --python_out=app/grpc_generated \
    --grpc_python_out=app/grpc_generated \
    library.proto
sed -i 's/^import library_pb2 as library__pb2/from app.grpc_generated import library_pb2 as library__pb2/' \
    app/grpc_generated/library_pb2_grpc.py
```

### gRPC port 50051 conflicts with another process

The gRPC server binds to `0.0.0.0:50051`. If something else uses that port:

```bash
# Find the process
lsof -i :50051    # Linux/Mac
netstat -ano | findstr :50051   # Windows

# Or change the port: edit _GRPC_PORT in backend/app/main.py and
# update _GRPC_ADDR in backend/app/grpc_client.py to match.
```

---

### `docker compose up` fails with "SECRET_KEY" error

The root `.env` still has the placeholder value. Generate a real key and update it:

```bash
python -c "import secrets; print(secrets.token_hex(64))"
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
