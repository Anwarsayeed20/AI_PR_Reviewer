import hashlib
import hmac

import structlog
from fastapi import APIRouter, Header, HTTPException, Request

from app.db import (
    check_webhook_processed,
    create_installation,
    delete_installation,
    get_installation,
    mark_webhook_processed,
    save_review,
    update_installation,
)
from app.models import (
    Installation,
    InstallationUpdate,
    RepoSettings,
    ReviewRecord,
)
from app.queue import enqueue_review
from app.settings import settings

logger = structlog.get_logger()
router = APIRouter()


def verify_signature(payload: bytes, signature: str) -> bool:
    if not settings.github_webhook_secret:
        return True
    expected = (
        "sha256="
        + hmac.new(
            settings.github_webhook_secret.encode(), payload, hashlib.sha256
        ).hexdigest()
    )
    return hmac.compare_digest(expected, signature)


@router.post("/webhook")
async def handle_webhook(
    request: Request,
    x_github_event: str = Header(..., alias="X-GitHub-Event"),
    x_github_delivery: str = Header(..., alias="X-GitHub-Delivery"),
    x_hub_signature_256: str = Header("", alias="X-Hub-Signature-256"),
):
    body = await request.body()

    # Verify signature
    if not verify_signature(body, x_hub_signature_256):
        raise HTTPException(status_code=401, detail="Invalid signature")

    # Idempotency check
    if await check_webhook_processed(x_github_delivery):
        logger.info("webhook_duplicate", delivery=x_github_delivery)
        return {"status": "duplicate"}

    await mark_webhook_processed(x_github_delivery)

    payload = await request.json()
    log = logger.bind(event=x_github_event, delivery=x_github_delivery)

    if x_github_event == "pull_request":
        return await _handle_pull_request(payload, log)
    elif x_github_event == "installation":
        return await _handle_installation(payload, log)
    elif x_github_event == "installation_repositories":
        return await _handle_installation_repos(payload, log)
    else:
        log.info("webhook_ignored")
        return {"status": "ignored"}


async def _handle_pull_request(payload: dict, log) -> dict:
    action = payload.get("action")
    if action not in ("opened", "synchronize", "reopened"):
        log.info("pr_action_ignored", action=action)
        return {"status": "ignored"}

    installation_id = payload.get("installation", {}).get("id")
    if not installation_id:
        raise HTTPException(status_code=400, detail="Missing installation ID")

    repo_full_name = payload["repository"]["full_name"]
    pull_number = payload["pull_request"]["number"]
    head_sha = payload["pull_request"]["head"]["sha"]

    log = log.bind(
        installation_id=installation_id,
        repo=repo_full_name,
        pr=pull_number,
        action=action,
    )

    # Check if installation exists and repo is enabled
    inst = await get_installation(installation_id)
    if not inst:
        log.info("installation_not_configured")
        return {"status": "not_configured"}

    # Save initial review record
    await save_review(
        ReviewRecord(
            installation_id=installation_id,
            repo_full_name=repo_full_name,
            pull_number=pull_number,
            head_sha=head_sha,
            status="queued",
        )
    )

    # Enqueue async review
    await enqueue_review(installation_id, repo_full_name, pull_number)
    log.info("pr_review_queued")

    return {"status": "queued"}


async def _handle_installation(payload: dict, log) -> dict:
    action = payload.get("action")
    installation_id = payload["installation"]["id"]
    account_login = payload["installation"]["account"]["login"]

    log = log.bind(installation_id=installation_id, account=account_login, action=action)

    if action == "created":
        repos = payload.get("repositories", [])
        repo_names = [r["full_name"] for r in repos]
        await create_installation(
            Installation(
                installation_id=installation_id,
                account_login=account_login,
                selected_repos=repo_names,
                repo_settings=[
                    RepoSettings(repo_name=name) for name in repo_names
                ],
            )
        )
        log.info("installation_created_via_webhook")
        return {"status": "created"}

    elif action == "deleted":
        await delete_installation(installation_id)
        log.info("installation_deleted_via_webhook")
        return {"status": "deleted"}

    return {"status": "ignored"}


async def _handle_installation_repos(payload: dict, log) -> dict:
    installation_id = payload["installation"]["id"]
    added = [r["full_name"] for r in payload.get("repositories_added", [])]
    removed = [r["full_name"] for r in payload.get("repositories_removed", [])]

    log = log.bind(installation_id=installation_id, added=added, removed=removed)

    inst = await get_installation(installation_id)
    if not inst:
        log.warning("installation_not_found_for_repo_update")
        return {"status": "not_found"}

    current_repos = set(inst.get("selected_repos", []))
    current_repos.update(added)
    current_repos -= set(removed)

    current_settings = inst.get("repo_settings", [])
    existing_names = {rs["repo_name"] for rs in current_settings}
    for name in added:
        if name not in existing_names:
            current_settings.append(RepoSettings(repo_name=name).model_dump())

    current_settings = [
        rs for rs in current_settings if rs["repo_name"] not in removed
    ]

    await update_installation(
        installation_id,
        InstallationUpdate(
            selected_repos=list(current_repos),
            repo_settings=[RepoSettings(**rs) for rs in current_settings],
        ),
    )

    log.info("installation_repos_updated")
    return {"status": "updated"}
