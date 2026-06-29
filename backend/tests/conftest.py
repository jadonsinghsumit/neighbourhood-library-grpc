import os

import pytest
import pytest_asyncio

os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///:memory:"

from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.models import database as db_module
from app.models.database import Base, StaffUserModel
from app.repositories.library_repo import LibraryRepository
from app.core.security import get_current_user, require_admin

# Dummy admin user — bypasses real JWT validation in all integration tests.
# role="admin" satisfies both get_current_user and require_admin dependencies.
_TEST_ADMIN = StaffUserModel(
    id=999,
    username="test_admin",
    password_hash="x",
    role="admin",
    is_active=True,
)


async def _bypass_auth():
    return _TEST_ADMIN


@pytest_asyncio.fixture
async def test_engine():
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    TestSessionLocal = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    db_module.engine = engine
    db_module.AsyncSessionLocal = TestSessionLocal

    yield engine
    await engine.dispose()


@pytest_asyncio.fixture
async def db_session(test_engine):
    async with db_module.AsyncSessionLocal() as session:
        await LibraryRepository.seed_defaults(session)
        yield session


@pytest_asyncio.fixture
async def client(test_engine):
    from app.main import app
    from app.models.database import get_db

    async def override_get_db():
        async with db_module.AsyncSessionLocal() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = _bypass_auth
    app.dependency_overrides[require_admin] = _bypass_auth

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        async with db_module.AsyncSessionLocal() as session:
            await LibraryRepository.seed_defaults(session)
        yield ac

    app.dependency_overrides.clear()
