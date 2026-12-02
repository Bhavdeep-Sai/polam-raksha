import asyncio
import os
from collections.abc import AsyncGenerator, Generator
from typing import Any

import pytest
import pytest_asyncio
from fastapi.testclient import TestClient
from pymongo.asynchronous.database import AsyncDatabase

# Isolate all pytest runs to a dedicated test database on the MongoDB replica set
# and force local_dev OTP provider so automated tests never hit live SMS APIs.
os.environ.setdefault("APP_ENV", "test")
os.environ["OTP_PROVIDER"] = "local_dev"
os.environ.setdefault("MONGODB_DB", "polamraksha_test")
os.environ.setdefault(
    "MONGODB_URI",
    "mongodb://localhost:27018/polamraksha_test?directConnection=true",
)

from app.core.config import get_settings  # noqa: E402
from app.db import collections  # noqa: E402
from app.db.migrations import ALL_COLLECTIONS, apply_migrations  # noqa: E402
from app.db.mongo import get_database, reset_mongo_clients  # noqa: E402
from app.main import app  # noqa: E402

get_settings.cache_clear()


async def clear_test_database(db: AsyncDatabase[dict[str, Any]]) -> None:
    """Delete all documents from data collections while preserving schema/indexes."""
    await apply_migrations(db)
    for name in ALL_COLLECTIONS:
        if name == collections.SCHEMA_MIGRATIONS:
            continue
        await db[name].delete_many({})
    await db["rate_limits"].delete_many({})


@pytest.fixture
def clean_mongo_sync() -> Generator[None, None, None]:
    """Synchronously reset the MongoDB test database before and after a sync test."""

    async def _prep() -> None:
        db = get_database()
        await clear_test_database(db)
        await reset_mongo_clients()

    asyncio.run(_prep())
    yield
    asyncio.run(reset_mongo_clients())


@pytest.fixture
def client(clean_mongo_sync: None) -> Generator[TestClient, None, None]:
    """Provide a FastAPI TestClient backed by the clean MongoDB replica-set test DB."""
    _ = clean_mongo_sync
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    asyncio.run(reset_mongo_clients())


@pytest_asyncio.fixture
async def mongo_db() -> AsyncGenerator[AsyncDatabase[dict[str, Any]], None]:
    """Provide a clean AsyncDatabase for async MongoDB replica-set integration tests."""
    await reset_mongo_clients()
    db = get_database()
    await clear_test_database(db)
    yield db
    await reset_mongo_clients()
