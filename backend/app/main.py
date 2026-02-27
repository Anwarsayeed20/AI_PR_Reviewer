import logging
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from app.db import (
    close_db,
    connect_db,
    get_installation,
    get_reviews,
    create_installation,
    update_installation,
)
from app.github_service import fetch_installation_info, fetch_installation_repos
from app.models import Installation, InstallationUpdate, RepoSettings, ReviewerConfig
from app.queue import close_queue, init_queue, start_worker, stop_worker
from app.settings import settings
from app.webhook import router as webhook_router

# Structured logging
structlog.configure(
    processors=[
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.dev.ConsoleRenderer(),
    ],
    wrapper_class=structlog.make_filtering_bound_logger(
        getattr(logging, settings.log_level.upper(), logging.INFO)
    ),
)

logger = structlog.get_logger()

# Rate limiter
limiter = Limiter(key_func=get_remote_address)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await connect_db()
    await init_queue()
    await start_worker()
    logger.info("app_started", port=settings.port)
    yield
    await stop_worker()
    await close_queue()
    await close_db()
    logger.info("app_stopped")


app = FastAPI(
    title="AI PR Reviewer",
    version="1.0.0",
    lifespan=lifespan,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Webhook routes
app.include_router(webhook_router)


# --- Health Check ---


@app.get("/health")
async def health():
    return {"status": "healthy", "version": "1.0.0"}


# --- Installation APIs ---


@app.get("/installations/{installation_id}")
@limiter.limit("60/minute")
async def get_installation_settings(installation_id: int, request: Request):
    inst = await get_installation(installation_id)
    if not inst:
        return Response(status_code=404, content="Installation not found")
    inst.pop("_id", None)
    return inst


@app.post("/installations/{installation_id}/settings")
@limiter.limit("30/minute")
async def create_installation_settings(
    installation_id: int, request: Request
):
    body = await request.json()

    existing = await get_installation(installation_id)
    if existing:
        return Response(status_code=409, content="Installation already exists")

    reviewer = ReviewerConfig(**body.get("reviewer", {}))
    selected_repos = body.get("selected_repos", [])
    repo_settings = [
        RepoSettings(**rs) for rs in body.get("repo_settings", [])
    ]

    inst = Installation(
        installation_id=installation_id,
        account_login=body.get("account_login", ""),
        selected_repos=selected_repos,
        reviewer=reviewer,
        repo_settings=repo_settings,
    )
    doc = await create_installation(inst)
    doc.pop("_id", None)
    return doc


@app.put("/installations/{installation_id}/settings")
@limiter.limit("30/minute")
async def update_installation_settings(
    installation_id: int, request: Request
):
    body = await request.json()

    update = InstallationUpdate(
        selected_repos=body.get("selected_repos"),
        reviewer=ReviewerConfig(**body["reviewer"]) if "reviewer" in body else None,
        repo_settings=(
            [RepoSettings(**rs) for rs in body["repo_settings"]]
            if "repo_settings" in body
            else None
        ),
    )

    result = await update_installation(installation_id, update)
    if not result:
        return Response(status_code=404, content="Installation not found")
    result.pop("_id", None)
    return result


@app.get("/installations/{installation_id}/repos")
@limiter.limit("30/minute")
async def list_installation_repos(installation_id: int, request: Request):
    repos = await fetch_installation_repos(installation_id)
    return {
        "repos": [
            {
                "full_name": r["full_name"],
                "name": r["name"],
                "private": r["private"],
                "language": r.get("language"),
                "default_branch": r.get("default_branch"),
            }
            for r in repos
        ]
    }


@app.get("/installations/{installation_id}/info")
@limiter.limit("30/minute")
async def get_installation_info(installation_id: int, request: Request):
    info = await fetch_installation_info(installation_id)
    return {
        "id": info["id"],
        "account": {
            "login": info["account"]["login"],
            "avatar_url": info["account"]["avatar_url"],
            "type": info["account"]["type"],
        },
        "app_slug": info.get("app_slug"),
        "target_type": info.get("target_type"),
        "permissions": info.get("permissions", {}),
        "events": info.get("events", []),
        "created_at": info.get("created_at"),
    }


@app.get("/installations/{installation_id}/reviews")
@limiter.limit("60/minute")
async def list_reviews(
    installation_id: int,
    request: Request,
    repo: str | None = None,
    limit: int = 50,
):
    reviews = await get_reviews(installation_id, repo, min(limit, 100))
    for r in reviews:
        r.pop("_id", None)
    return {"reviews": reviews}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        log_level=settings.log_level,
        reload=True,
    )
