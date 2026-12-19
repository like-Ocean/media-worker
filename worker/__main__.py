import asyncio
import logging
import signal
import socket

from core.config import settings
from core.event_log import configure_logging, event
from .database import worker_database
from .queue import PostgresQueue
from .runtime import Worker


async def main():
    configure_logging('media-worker')
    event('worker.started')
    engine, session_factory = worker_database()
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for signum in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(signum, stop.set)
    worker_id = settings.WORKER_ID or socket.gethostname()
    try:
        await Worker(PostgresQueue(session_factory, worker_id)).run(stop)
    finally:
        await engine.dispose()


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
    except Exception as error:
        event('worker.stopped', level=logging.ERROR, error=error)
        raise SystemExit(1) from None
