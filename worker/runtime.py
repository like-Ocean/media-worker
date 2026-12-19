import asyncio
import logging
from core.event_log import event

from helpers.jobs.job_helper import TaskError
from worker.helpers.jobs.queue_helper import LeaseLost
from helpers.storage.lock_helper import storage_guard
from .handlers import HANDLERS
from .storage import enqueue_cleanup


class Worker:
    def __init__(self, queue, handlers=None):
        self.queue = queue
        self.config = queue.config
        self.handlers = HANDLERS if handlers is None else handlers
        self.heartbeat_interval = max(1, min(5, self.config.WORKER_LEASE_SECONDS / 3))

    async def _maintain_lease(self, claimed):
        while True:
            await asyncio.sleep(self.heartbeat_interval)
            try:
                if not await self.queue.heartbeat(claimed):
                    raise LeaseLost()
            except Exception:
                raise LeaseLost() from None

    async def _record_failure(self, claimed, code, permanent=False):
        event('job.failed', level=logging.WARNING, job_id=claimed.id, attempt=claimed.number, code=code)
        try:
            await self.queue.fail(claimed, code, permanent=permanent)
        except Exception as error:
            event('job.failure_record_failed', level=logging.ERROR, job_id=claimed.id, attempt=claimed.number, error=error)

    async def _perform(self, claimed, handler):
        if claimed.type in ('document.extract', 'presentation.pdf', 'audio.transcribe', 'lecture.summary'):
            async with storage_guard(self.config.PROCESSED_DIR):
                result = await handler(claimed.payload, self.queue.session_factory, self.config)
                return await self.queue.finish(claimed, result)
        result = await handler(claimed.payload, self.queue.session_factory, self.config)
        return await self.queue.finish(claimed, result)

    async def execute(self, claimed):
        event('job.started', job_id=claimed.id, attempt=claimed.number)
        handler = self.handlers[claimed.type]
        timeout = (self.config.TRANSCRIPTION_TIMEOUT_SECONDS + 30 if claimed.type == 'audio.transcribe'
                   else self.config.SUMMARY_TIMEOUT_SECONDS if claimed.type == 'lecture.summary'
                   else self.config.WORKER_JOB_TIMEOUT)
        work = asyncio.create_task(asyncio.wait_for(
            self._perform(claimed, handler), timeout))
        heartbeat = asyncio.create_task(self._maintain_lease(claimed))
        try:
            done, _ = await asyncio.wait((work, heartbeat), return_when=asyncio.FIRST_COMPLETED)
            if heartbeat in done:
                raise LeaseLost()
            if not work.result():
                raise LeaseLost()
            event('job.completed', level=logging.INFO, job_id=claimed.id, attempt=claimed.number)
        except LeaseLost:
            event('job.lease_lost', level=logging.WARNING, job_id=claimed.id, attempt=claimed.number)
        except asyncio.CancelledError:
            work.cancel()
            await self._record_failure(claimed, 'worker_shutdown')
            raise
        except TimeoutError:
            await self._record_failure(claimed, 'timeout')
        except TaskError as error:
            await self._record_failure(claimed, error.code, error.permanent)
        except Exception:
            await self._record_failure(claimed, 'handler_error')
        finally:
            work.cancel()
            heartbeat.cancel()
            await asyncio.gather(work, heartbeat, return_exceptions=True)

    async def _pause(self, stop):
        try:
            await asyncio.wait_for(stop.wait(), self.config.WORKER_POLL_SECONDS)
        except TimeoutError:
            pass

    async def _slot(self, stop):
        while not stop.is_set():
            try:
                claimed = await self.queue.claim(tuple(self.handlers))
            except Exception as error:
                event('queue.claim_failed', level=logging.ERROR, error=error)
                await self._pause(stop)
                continue
            if claimed is None:
                await self._pause(stop)
            elif stop.is_set():
                await self._record_failure(claimed, 'worker_shutdown')
            else:
                await self.execute(claimed)

    async def _process_heartbeat(self, stop):
        while not stop.is_set():
            try:
                await asyncio.wait_for(stop.wait(), self.heartbeat_interval)
            except TimeoutError:
                try:
                    await self.queue.ping()
                except Exception as error:
                    event('worker.heartbeat_failed', level=logging.ERROR, error=error)

    async def _storage_schedule(self, stop):
        while not stop.is_set():
            try:
                await enqueue_cleanup(self.queue.session_factory, self.config)
            except Exception as error:
                event('cleanup.schedule_failed', level=logging.ERROR, error=error)
            try:
                await asyncio.wait_for(stop.wait(), min(60, self.config.STORAGE_CLEANUP_INTERVAL_SECONDS))
            except TimeoutError:
                pass

    async def run(self, stop):
        await self.queue.ping(started=True)
        slots = [asyncio.create_task(self._slot(stop)) for _ in range(self.config.WORKER_CONCURRENCY)]
        process_heartbeat = asyncio.create_task(self._process_heartbeat(stop))
        maintenance = ([asyncio.create_task(self._storage_schedule(stop))]
                       if 'storage.cleanup' in self.handlers and self.config.STORAGE_CLEANUP_ENABLED else [])
        stopped = asyncio.create_task(stop.wait())
        unexpected_exit = False
        try:
            await asyncio.wait([stopped, process_heartbeat, *slots, *maintenance], return_when=asyncio.FIRST_COMPLETED)
            unexpected_exit = not stop.is_set()
        finally:
            stop.set()
            try:
                await asyncio.wait_for(asyncio.gather(*slots, return_exceptions=True), self.config.WORKER_SHUTDOWN_GRACE)
            except (TimeoutError, asyncio.CancelledError):
                for slot in slots:
                    slot.cancel()
                await asyncio.gather(*slots, return_exceptions=True)
            finally:
                process_heartbeat.cancel()
                stopped.cancel()
                for task in maintenance:
                    task.cancel()
                await asyncio.gather(process_heartbeat, stopped, *maintenance, return_exceptions=True)
                try:
                    await self.queue.ping(running=False)
                except Exception as error:
                    event('worker.stop_failed', level=logging.ERROR, error=error)
        if unexpected_exit:
            raise RuntimeError('Worker loop terminated unexpectedly')
