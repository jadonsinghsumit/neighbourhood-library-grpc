import logging
import os
import time
import traceback
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api import schemas
from app.core.config import settings
from app.grpc_client import close_channel, init_channel
from app.grpc_server.servicers import build_grpc_server
from app.models.database import AsyncSessionLocal, Base, engine
from app.repositories.library_repo import LibraryRepository
from app.routers import admin, auth, books, loans, logs, members, policies, staff_mgmt

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.abspath(os.path.join(BASE_DIR, ".."))
ROOT_DIR = os.path.abspath(os.path.join(BACKEND_DIR, ".."))

ROOT_LOG_DIR = os.path.join(ROOT_DIR, "logs")
BACKEND_LOG_DIR = os.path.join(BACKEND_DIR, "logs")
FRONTEND_LOG_DIR = os.path.join(ROOT_DIR, "frontend", "logs")

for d in [ROOT_LOG_DIR, BACKEND_LOG_DIR, FRONTEND_LOG_DIR]:
    os.makedirs(d, exist_ok=True)

combined_log_path = os.path.join(ROOT_LOG_DIR, "library_audit.log")
backend_log_path = os.path.join(BACKEND_LOG_DIR, "backend.log")
frontend_log_path = os.path.join(FRONTEND_LOG_DIR, "frontend.log")

logger = logging.getLogger("library_audit")
logger.setLevel(logging.DEBUG)
formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")

if not logger.handlers:
    handlers = [
        logging.FileHandler(combined_log_path, encoding="utf-8"),
        logging.FileHandler(backend_log_path, encoding="utf-8"),
        logging.FileHandler(frontend_log_path, encoding="utf-8"),
        logging.StreamHandler(),
    ]
    for h in handlers:
        h.setLevel(logging.DEBUG)
        h.setFormatter(formatter)
        logger.addHandler(h)


def log_backend(level: int, msg: str):
    logger.log(level, msg)


_GRPC_PORT = 50051


@asynccontextmanager
async def lifespan(app: FastAPI):
    db_host = settings.database_url.split("@")[-1] if "@" in settings.database_url else settings.database_url
    log_backend(logging.INFO, f"[Startup] Connecting to database: {db_host}")
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        log_backend(logging.INFO, "[Startup] All tables created / verified.")
    except Exception as e:
        log_backend(logging.CRITICAL, f"[Startup] FAILED to create tables: {type(e).__name__}: {e}\n{traceback.format_exc()}")
        raise

    try:
        async with AsyncSessionLocal() as session:
            await LibraryRepository.seed_defaults(session)
        log_backend(logging.INFO, "[Startup] Default policies seeded.")
    except Exception as e:
        log_backend(logging.CRITICAL, f"[Startup] FAILED to seed defaults: {type(e).__name__}: {e}\n{traceback.format_exc()}")
        raise

    # ── Start gRPC server ──────────────────────────────────────────────────────
    grpc_server = build_grpc_server()
    grpc_server.add_insecure_port(f"[::]:{ _GRPC_PORT}")
    await grpc_server.start()
    log_backend(logging.INFO, f"[Startup] gRPC server listening on port {_GRPC_PORT}")

    # Open the client channel (HTTP gateway → gRPC server)
    init_channel()
    log_backend(logging.INFO, f"[Startup] gRPC client channel ready → localhost:{_GRPC_PORT}")

    log_backend(logging.INFO, f"[Startup] {settings.app_name} is ready. HTTP on :8000 | gRPC on :{_GRPC_PORT}")
    yield

    # ── Graceful shutdown ──────────────────────────────────────────────────────
    await close_channel()
    await grpc_server.stop(grace=5)
    log_backend(logging.INFO, "[Shutdown] gRPC server stopped.")
    log_backend(logging.INFO, "[Shutdown] Application stopped.")


app = FastAPI(title=settings.app_name, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


@app.middleware("http")
async def audit_logging_middleware(request: Request, call_next):
    start_time = time.time()
    client_ip = request.client.host if request.client else "unknown"
    try:
        response = await call_next(request)
        process_time = time.time() - start_time
        log_msg = f"IP: {client_ip} | {request.method} {request.url.path} | Status: {response.status_code} | {process_time:.4f}s"
        if response.status_code >= 500:
            log_backend(logging.CRITICAL, f"[Audit] CRITICAL: {log_msg}")
        elif response.status_code >= 400:
            log_backend(logging.WARNING, f"[Audit] REJECTED: {log_msg}")
        else:
            log_backend(logging.INFO, f"SUCCESS: {log_msg}")
        return response
    except Exception as e:
        tb = traceback.format_exc()
        log_backend(
            logging.CRITICAL,
            f"[Audit] UNHANDLED {type(e).__name__}: {e} | IP: {client_ip} | {request.method} {request.url.path}\n{tb}",
        )
        return JSONResponse(status_code=500, content={"detail": "Internal server error"})


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(status_code=422, content={"detail": exc.errors()})


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


@app.get("/api/v1/health")
async def health_check():
    return {"status": "ok"}


app.include_router(auth.router)
app.include_router(books.router)
app.include_router(members.router)
app.include_router(loans.router)
app.include_router(policies.router)
app.include_router(admin.router)
app.include_router(staff_mgmt.router)
app.include_router(logs.router)
