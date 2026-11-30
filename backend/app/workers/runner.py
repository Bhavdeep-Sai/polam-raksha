import asyncio
import logging
import signal
from types import FrameType

from pymongo.errors import PyMongoError

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.migrations import apply_migrations
from app.db.mongo import close_mongo_clients, get_database
from app.workers.jobs import process_due_jobs

logger = logging.getLogger(__name__)
_running = True


def _handle_shutdown(signum: int, _frame: FrameType | None) -> None:
    global _running
    logger.info("Worker received shutdown signal (%s); stopping...", signum)
    _running = False


async def run_worker_cycle_loop(
    *,
    poll_interval_seconds: int,
    stop_event: asyncio.Event | None = None,
) -> None:
    """Poll MongoDB for due background jobs until stopped."""
    db = get_database()
    while _running and (stop_event is None or not stop_event.is_set()):
        try:
            processed = await process_due_jobs(db)
            if processed > 0:
                logger.info("Worker processed %d due jobs", processed)
        except PyMongoError as exc:
            logger.warning("Worker job cycle failed: %s", exc)

        await asyncio.sleep(poll_interval_seconds)


async def run_worker_async() -> None:
    """Run the PolamRaksha async background worker loop against MongoDB."""
    settings = get_settings()
    configure_logging(settings.log_level)

    signal.signal(signal.SIGINT, _handle_shutdown)
    signal.signal(signal.SIGTERM, _handle_shutdown)

    logger.info(
        "PolamRaksha worker started (env=%s, interval=%ss)",
        settings.app_env,
        settings.worker_poll_interval_seconds,
    )

    db = get_database()
    try:
        await apply_migrations(db)
        await run_worker_cycle_loop(
            poll_interval_seconds=settings.worker_poll_interval_seconds
        )
    finally:
        await close_mongo_clients()

    logger.info("PolamRaksha worker stopped")


def run_worker() -> None:
    asyncio.run(run_worker_async())


if __name__ == "__main__":
    run_worker()
