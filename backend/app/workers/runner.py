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
        while _running:
            try:
                processed = await process_due_jobs(db)
                if processed > 0:
                    logger.info("Worker processed %d due jobs", processed)
            except PyMongoError as exc:
                logger.warning("Worker job cycle failed: %s", exc)

            await asyncio.sleep(settings.worker_poll_interval_seconds)
    finally:
        await close_mongo_clients()

    logger.info("PolamRaksha worker stopped")


def run_worker() -> None:
    asyncio.run(run_worker_async())


if __name__ == "__main__":
    run_worker()
