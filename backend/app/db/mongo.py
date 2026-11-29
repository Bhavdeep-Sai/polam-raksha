"""Centralized PyMongo Async connection, database dependency, and transaction helpers."""

import asyncio
from collections.abc import AsyncGenerator, Awaitable, Callable
from datetime import UTC
from typing import Any

from pymongo import AsyncMongoClient
from pymongo.asynchronous.client_session import AsyncClientSession
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import PyMongoError

from app.core.config import get_settings

_clients_by_loop: dict[int, AsyncMongoClient[dict[str, Any]]] = {}


def _current_loop_id() -> int:
    try:
        return id(asyncio.get_running_loop())
    except RuntimeError:
        return 0


def get_mongo_client() -> AsyncMongoClient[dict[str, Any]]:
    """Return an AsyncMongoClient bound to the active asyncio event loop."""
    loop_id = _current_loop_id()
    client = _clients_by_loop.get(loop_id)
    if client is None:
        settings = get_settings()
        client = AsyncMongoClient(
            settings.mongodb_uri,
            tz_aware=True,
            tzinfo=UTC,
            uuidRepresentation="standard",
            serverSelectionTimeoutMS=5000,
            minPoolSize=2,
            maxIdleTimeMS=300_000,
        )
        _clients_by_loop[loop_id] = client
    return client


def get_database() -> AsyncDatabase[dict[str, Any]]:
    """Return the configured PolamRaksha AsyncDatabase."""
    settings = get_settings()
    return get_mongo_client()[settings.mongodb_db]


async def get_db() -> AsyncGenerator[AsyncDatabase[dict[str, Any]], None]:
    """FastAPI dependency yielding the active AsyncDatabase."""
    yield get_database()


async def close_mongo_clients() -> None:
    """Close AsyncMongoClient instances bound to the current loop (or all closed loops)."""
    loop_id = _current_loop_id()
    client = _clients_by_loop.pop(loop_id, None)
    if client is not None:
        await client.close()


async def reset_mongo_clients() -> None:
    """Close all cached AsyncMongoClient instances (used in test teardown)."""
    for loop_id in list(_clients_by_loop.keys()):
        client = _clients_by_loop.pop(loop_id)
        try:
            await client.close()
        except Exception:
            pass


async def check_db_connection(db: AsyncDatabase[dict[str, Any]]) -> bool:
    """Verify MongoDB connectivity and replica-set readiness."""
    await db.command("ping")
    hello = await db.command("hello")
    if not hello.get("isWritablePrimary", False):
        raise PyMongoError("MongoDB node is not a writable primary")
    return True


async def run_in_transaction[T](
    db: AsyncDatabase[dict[str, Any]],
    callback: Callable[[AsyncClientSession], Awaitable[T]],
) -> T:
    """Execute a coroutine callback inside a MongoDB multi-document ACID transaction."""
    async with db.client.start_session() as session:
        return await session.with_transaction(callback)
