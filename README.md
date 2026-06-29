# Neighborhood Library Hub

A full-stack library management system: **FastAPI + PostgreSQL** backend, **Next.js 16** frontend.  
Features: overview dashboard, book catalog, member registration (with OTP verification and real-time duplicate email/phone prevention), multi-copy borrow desk with `max_copies_per_title` policy enforcement, grouped return desk with partial check-in and per-copy fine calculation, configurable fine & blacklist policy engine, admin book catalog management, admin member deletion, staff management, and structured audit logging.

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
│   ├── requirements.txt
│   └── .env.example
├── frontend/                  Next.js 16 app (App Router, Tailwind, TypeScript)
│   ├── src/
│   │   ├── app/               page.tsx (main dashboard)
│   │   ├── components/        BorrowDesk, PolicyManager, StaffManagement, LoginScreen
│   │   ├── contexts/          AuthContext.tsx (session + admin auto-lock)
│   │   └── lib/               logger.ts (structured frontend logging)
│   └── .env.local.example
├── docs/
│   ├── frontend_user_guide.html   Staff & Admin user guide (open in browser → Save as PDF)
│   └── backend_api_guide.html     API reference with curl examples (open in browser → Save as PDF)
├── docker-compose.yml
└── README.md
```

---

## Option A — Docker Compose (quickest)

Requires Docker Desktop (or Docker Engine + Compose plugin).

**Before the first run**, create the root `.env` file and set a secret key:

```bash
cd library-hub
cp .env.example .env
# Open .env and replace the SECRET_KEY value with a real random string.
# Generate one:  python -c "import secrets; print(secrets.token_hex(32))"
```

`SECRET_KEY` is used to sign JWT login tokens. Docker Compose will refuse to
start if it is missing or left as the default placeholder.

```bash
docker compose up --build
```

| Service  | URL                                   |
|----------|---------------------------------------|
| Frontend | http://localhost:3000                 |
| Backend  | http://localhost:8000                 |
| API docs | http://localhost:8000/docs (Swagger)  |
| Postgres | container-internal, data in `pgdata`  |

Stop with `Ctrl+C`, then `docker compose down` (add `-v` to also delete the Postgres volume).

---

## Option B — Conda virtual environments (local dev)

### Prerequisites

- [Miniconda](https://docs.conda.io/en/latest/miniconda.html) or Anaconda installed
- PostgreSQL 14+ running locally (or use `docker compose up db` to start only the DB container)

---

### 1 — Create the Postgres database (skip if using Docker DB)

```bash
psql -U postgres
CREATE USER sumit WITH PASSWORD 'admin1234';
CREATE DATABASE mypgsql OWNER sumit;
\q
```

---

### 2 — Backend setup

```bash
# Create and activate the backend conda environment
conda create -n library-backend python=3.14 -y
conda activate library-backend

# Install Python dependencies
cd library-hub/backend
pip install -r requirements-dev.txt   # includes runtime + test packages

# Configure environment
cp .env.example .env
# Edit .env — two values are required before the server will start securely:
#
#   DATABASE_URL=postgresql+asyncpg://<user>:<password>@localhost/<dbname>
#
#   SECRET_KEY=<long random string>
#     The server uses this to sign and verify JWT login tokens.
#     Anyone who knows this value can forge admin tokens, so keep it private.
#     Generate one with:
#       python -c "import secrets; print(secrets.token_hex(32))"
#     The backend prints a warning at startup if you leave it as the default.
#
# Optional (for real OTP delivery):
#   SMTP_USERNAME=you@gmail.com
#   SMTP_PASSWORD=<Gmail App Password>
#   SMTP_FROM_EMAIL=you@gmail.com
#   TWO_FACTOR_API_KEY=<2factor.in API key>

# Start the backend (auto-creates all DB tables on first run)
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

First run creates the default admin account. Check the console for credentials, or create one manually:

```bash
# In a separate terminal with the backend env active
python - <<'EOF'
import asyncio, bcrypt
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from app.models.database import StaffUserModel, Base

DATABASE_URL = "postgresql+asyncpg://sumit:admin1234@localhost/mypgsql"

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

Run the test suite at any time:

```bash
pytest -v    # 22 tests covering policy engine, books, loans, members
```

---

### 3 — Frontend setup

```bash
# Create and activate the frontend conda environment (conda manages Node.js version)
conda create -n library-frontend nodejs=20 -y
conda activate library-frontend

cd library-hub/frontend
npm install

# Configure API base URL (only needed if backend is not on localhost:8000)
cp .env.local.example .env.local
# Edit NEXT_PUBLIC_API_BASE=http://localhost:8000/api/v1

# Start Next.js dev server
npm run dev
```

Open http://localhost:3000.

---

### 4 — Running both services

Open **two terminals** side by side:

| Terminal 1 (Backend)                                    | Terminal 2 (Frontend)                        |
|---------------------------------------------------------|----------------------------------------------|
| `conda activate library-backend`                        | `conda activate library-frontend`            |
| `cd library-hub/backend`                                | `cd library-hub/frontend`                    |
| `uvicorn app.main:app --reload --host 0.0.0.0 --port 8000` | `npm run dev`                             |

---

## Environment variables (.env)

| Variable              | Default / Example                                  | Purpose                        |
|-----------------------|----------------------------------------------------|--------------------------------|
| `DATABASE_URL`        | `postgresql+asyncpg://sumit:admin1234@localhost/mypgsql` | Async Postgres connection    |
| `SECRET_KEY`          | **required — no default**                          | Signs and verifies JWT login tokens. Any request with a forged or tampered token is rejected. Generate with: `python -c "import secrets; print(secrets.token_hex(32))"` — keep this value private and out of version control. |
| `CORS_ORIGINS`        | `["*"]`                                            | Allowed frontend origins       |
| `DEFAULT_LOAN_DAYS`   | `14`                                               | Loan period in days            |
| `SMTP_USERNAME`       | *(Gmail address)*                                  | Email OTP delivery             |
| `SMTP_PASSWORD`       | *(Gmail App Password)*                             | Use App Password, not login pw |
| `SMTP_FROM_EMAIL`     | *(same as username)*                               | Sender address                 |
| `TWO_FACTOR_API_KEY`  | *(from 2factor.in)*                                | Phone OTP delivery (India)     |
| `FAST2SMS_API_KEY`    | *(from fast2sms.com)*                              | Alternative SMS provider       |
| `TWILIO_ACCOUNT_SID`  | *(Twilio)*                                         | International SMS fallback     |
| `TWILIO_AUTH_TOKEN`   | *(Twilio)*                                         | —                              |
| `TWILIO_FROM_NUMBER`  | *(Twilio number)*                                  | —                              |

**OTP delivery chain:** the backend tries Fast2SMS → 2Factor.in → Twilio in order, stopping at the first success. If none are configured, the OTP is returned in the API response (`dev_otp`) for development use.

---

## Log files

All log files are created automatically on startup:

| File                              | Contents                                           |
|-----------------------------------|----------------------------------------------------|
| `logs/library_audit.log`          | Combined backend + frontend events (master log)    |
| `backend/logs/backend.log`        | Backend-only: requests, auth, DB ops, business logic |
| `frontend/logs/frontend.log`      | Frontend events forwarded via `/api/v1/logs/frontend` |

Log levels used:

| Level    | Examples                                                            |
|----------|---------------------------------------------------------------------|
| DEBUG    | JWT decode, DB queries, search operations                           |
| INFO     | Successful logins, member registration, borrow/return success       |
| WARNING  | Login failures, invalid OTPs, fines applied, blacklist triggers     |
| ERROR    | Delivery failures (SMTP/SMS), handler-level exceptions              |
| CRITICAL | Startup DB failures, unhandled exceptions caught by middleware      |

---

## Admin book catalog management

Admins can correct any book data that staff entered incorrectly. In the **Inventory & History** tab, admin users see an **Actions** column with edit (pencil) and delete (trash) buttons per book group.

- **Edit** — opens an inline row to change the title, author, ISBN, or total copy count.
- **Total copies** — the input is floor-bounded by the number of copies currently on loan (can never go below that). Removing copies only deletes available copies; loaned copies are untouched.
- **Delete** — removes all copies of a book. The trash button is greyed out (with a tooltip) while any copy is on loan. Only allowed when every copy has been returned.

Staff users see the same table but without the Actions column.

---

## Admin member deletion

Admins can permanently remove a library member from the **Members & Returns** tab. Search for the member, select them, and use the **Delete Member** button (visible to admin only).

Two hard guards prevent accidental deletion:

- **Active loans** — if the member has any book currently on loan, deletion is blocked with a message listing the count. Return all books first (use the "Check In" buttons on their loan list).
- **Unpaid fines** — if `total_unpaid_fines > 0`, deletion is blocked until fines are cleared or waived by an admin via the Policies tab.

Once both conditions are satisfied, deletion removes the member and all their historical loan records permanently. Books already returned are not affected.

---

## Admin policy configuration

Open the **Admin Policies** tab. Each tier defines what happens when a loan is overdue by at least N days:

- **Flat Fine (₹)** — charged once the threshold is crossed.
- **+ Per Extra Day (₹)** — additional daily charge beyond the threshold.
- **Blacklist?** — suspends the member on the next return or sync.

Only the highest-threshold tier the loan has crossed is applied. Click **Scan & Enforce** to retroactively apply tier changes to all current active loans.

---

## API reference

Interactive docs: **http://localhost:8000/docs** (Swagger UI) or **http://localhost:8000/redoc** (ReDoc).

For offline or printable reference, open **`docs/backend_api_guide.html`** in a browser and use *File → Print → Save as PDF*.  
For the staff user guide (all tabs explained), open **`docs/frontend_user_guide.html`** the same way.

Key endpoints summary:

| Method | Path                                         | Auth     | Purpose                             |
|--------|----------------------------------------------|----------|-------------------------------------|
| POST   | `/api/v1/auth/login`                         | None     | Get JWT token                       |
| GET    | `/api/v1/members/`                           | Staff    | List members                        |
| POST   | `/api/v1/members/`                           | Staff    | Register member                     |
| POST   | `/api/v1/members/pre-verify`                 | Staff    | Send OTP before registration        |
| POST   | `/api/v1/members/pre-verify/confirm`         | Staff    | Verify and consume OTP              |
| GET    | `/api/v1/books/inventory/grouped`            | Staff    | Inventory grouped by ISBN           |
| POST   | `/api/v1/books/`                             | Staff    | Add book copies                     |
| PUT    | `/api/v1/books/by-isbn/{isbn}`               | Admin    | Edit title/author/ISBN/quantity     |
| DELETE | `/api/v1/books/by-isbn/{isbn}`               | Admin    | Delete all copies (none on loan)    |
| DELETE | `/api/v1/members/{id}`                       | Admin    | Delete member (no loans, no fines)  |
| POST   | `/api/v1/loans/borrow`                       | Staff    | Issue a book                        |
| POST   | `/api/v1/loans/return`                       | Staff    | Return a book                       |
| GET    | `/api/v1/policies/tiers`                     | Staff    | List fine tiers                     |
| PUT    | `/api/v1/policies/settings/{key}`            | Admin    | Change app setting                  |
| POST   | `/api/v1/admin/sync-blacklist`               | Admin    | Manual blacklist re-scan            |
| GET    | `/api/v1/staff/`                             | Admin    | List staff accounts                 |
| POST   | `/api/v1/staff/`                             | Admin    | Create staff account                |

---

## Testing

```bash
cd backend
conda activate library-backend
# Install runtime + test packages (dev only — Docker uses requirements.txt only)
pip install -r requirements-dev.txt
pytest -v    # 22 backend tests

# Frontend TypeScript check
cd frontend
conda activate library-frontend
npx tsc --noEmit
```
