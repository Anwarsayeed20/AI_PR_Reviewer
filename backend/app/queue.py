import asyncio
import json
from collections import deque

import structlog

from app.settings import settings

logger = structlog.get_logger()

_task_queue: deque[dict] = deque()
_worker_task: asyncio.Task | None = None
_redis = None


async def init_queue() -> None:
    global _redis
    try:
        import redis.asyncio as aioredis

        _redis = aioredis.from_url(settings.redis_url, decode_responses=True)
        await _redis.ping()
        logger.info("redis_connected", url=settings.redis_url)
    except Exception:
        _redis = None
        logger.info("redis_unavailable_using_memory_queue")


async def close_queue() -> None:
    global _redis
    if _redis:
        await _redis.close()


async def enqueue_review(
    installation_id: int, repo_full_name: str, pull_number: int
) -> None:
    job = {
        "installation_id": installation_id,
        "repo_full_name": repo_full_name,
        "pull_number": pull_number,
    }

    if _redis:
        await _redis.rpush("review_queue", json.dumps(job))
        logger.info("review_enqueued_redis", **job)
    else:
        _task_queue.append(job)
        logger.info("review_enqueued_memory", **job)


async def dequeue_review() -> dict | None:
    if _redis:
        raw = await _redis.lpop("review_queue")
        if raw:
            return json.loads(raw)
        return None
    else:
        if _task_queue:
            return _task_queue.popleft()
        return None


async def _worker_loop() -> None:
    from app.review_engine import review_pull_request

    logger.info("queue_worker_started")
    while True:
        try:
            job = await dequeue_review()
            if job:
                logger.info("processing_review_job", **job)
                try:
                    await review_pull_request(
                        job["installation_id"],
                        job["repo_full_name"],
                        job["pull_number"],
                    )
                except Exception as e:
                    logger.error("review_job_failed", error=str(e), **job)
            else:
                await asyncio.sleep(1)
        except asyncio.CancelledError:
            logger.info("queue_worker_stopped")
            return
        except Exception as e:
            logger.error("worker_loop_error", error=str(e))
            await asyncio.sleep(5)


async def start_worker() -> None:
    global _worker_task
    _worker_task = asyncio.create_task(_worker_loop())


async def stop_worker() -> None:
    global _worker_task
    if _worker_task:
        _worker_task.cancel()
        try:
            await _worker_task
        except asyncio.CancelledError:
            pass
