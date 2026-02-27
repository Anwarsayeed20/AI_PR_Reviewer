from datetime import datetime

import structlog
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase

from app.models import Installation, InstallationUpdate, ReviewRecord
from app.settings import settings

logger = structlog.get_logger()

_client: AsyncIOMotorClient | None = None
_db: AsyncIOMotorDatabase | None = None


async def connect_db() -> None:
    global _client, _db
    _client = AsyncIOMotorClient(settings.mongodb_url)
    _db = _client[settings.mongodb_db_name]

    await _db.installations.create_index("installation_id", unique=True)
    await _db.reviews.create_index(
        [("installation_id", 1), ("repo_full_name", 1), ("pull_number", 1)]
    )
    await _db.webhook_events.create_index("delivery_id", unique=True)
    await _db.webhook_events.create_index(
        "created_at", expireAfterSeconds=86400  # TTL: 24h
    )
    logger.info("mongodb_connected", db=settings.mongodb_db_name)


async def close_db() -> None:
    global _client
    if _client:
        _client.close()
        logger.info("mongodb_disconnected")


def get_db() -> AsyncIOMotorDatabase:
    if _db is None:
        raise RuntimeError("Database not initialized")
    return _db


# --- Installation CRUD ---


async def get_installation(installation_id: int) -> dict | None:
    db = get_db()
    return await db.installations.find_one({"installation_id": installation_id})


async def create_installation(installation: Installation) -> dict:
    db = get_db()
    doc = installation.model_dump()
    await db.installations.insert_one(doc)
    logger.info("installation_created", installation_id=installation.installation_id)
    return doc


async def update_installation(
    installation_id: int, update: InstallationUpdate
) -> dict | None:
    db = get_db()
    update_data = update.model_dump(exclude_none=True)
    update_data["updated_at"] = datetime.utcnow()
    result = await db.installations.find_one_and_update(
        {"installation_id": installation_id},
        {"$set": update_data},
        return_document=True,
    )
    if result:
        logger.info("installation_updated", installation_id=installation_id)
    return result


async def delete_installation(installation_id: int) -> bool:
    db = get_db()
    result = await db.installations.delete_one({"installation_id": installation_id})
    if result.deleted_count > 0:
        logger.info("installation_deleted", installation_id=installation_id)
        return True
    return False


# --- Review Records ---


async def save_review(record: ReviewRecord) -> None:
    db = get_db()
    await db.reviews.insert_one(record.model_dump())


async def update_review_status(
    installation_id: int,
    repo: str,
    pull_number: int,
    head_sha: str,
    status: str,
    result: dict | None = None,
    error: str | None = None,
) -> None:
    db = get_db()
    update_data: dict = {"status": status, "updated_at": datetime.utcnow()}
    if status in ("completed", "failed"):
        update_data["completed_at"] = datetime.utcnow()
    if result:
        update_data["result"] = result
    if error:
        update_data["error"] = error
    await db.reviews.update_one(
        {
            "installation_id": installation_id,
            "repo_full_name": repo,
            "pull_number": pull_number,
            "head_sha": head_sha,
        },
        {"$set": update_data},
        upsert=True,
    )


async def get_reviews(
    installation_id: int, repo: str | None = None, limit: int = 50
) -> list[dict]:
    db = get_db()
    query: dict = {"installation_id": installation_id}
    if repo:
        query["repo_full_name"] = repo
    cursor = db.reviews.find(query).sort("created_at", -1).limit(limit)
    return await cursor.to_list(length=limit)


# --- Webhook Idempotency ---


async def check_webhook_processed(delivery_id: str) -> bool:
    db = get_db()
    existing = await db.webhook_events.find_one({"delivery_id": delivery_id})
    return existing is not None


async def mark_webhook_processed(delivery_id: str) -> None:
    db = get_db()
    await db.webhook_events.insert_one(
        {"delivery_id": delivery_id, "created_at": datetime.utcnow()}
    )
