import time
from pathlib import Path

import httpx
import jwt
import structlog

from app.models import FileChange, InlineComment
from app.settings import settings

logger = structlog.get_logger()

GITHUB_API = "https://api.github.com"

# --- Token Cache ---

_token_cache: dict[int, tuple[str, float]] = {}
TOKEN_TTL = 55 * 60  # 55 minutes (tokens last 60)


def _generate_jwt() -> str:
    now = int(time.time())
    private_key = Path(settings.github_private_key_path).read_text()
    payload = {
        "iat": now - 60,
        "exp": now + (10 * 60),
        "iss": settings.github_app_id,
    }
    return jwt.encode(payload, private_key, algorithm="RS256")


async def get_installation_token(installation_id: int) -> str:
    cached = _token_cache.get(installation_id)
    if cached and time.time() < cached[1]:
        return cached[0]

    app_jwt = _generate_jwt()
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{GITHUB_API}/app/installations/{installation_id}/access_tokens",
            headers={
                "Authorization": f"Bearer {app_jwt}",
                "Accept": "application/vnd.github+json",
            },
        )
        resp.raise_for_status()
        token = resp.json()["token"]
        _token_cache[installation_id] = (token, time.time() + TOKEN_TTL)
        logger.info("installation_token_generated", installation_id=installation_id)
        return token


def _auth_headers(token: str) -> dict[str, str]:
    return {
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github+json",
    }


# --- Repo Operations ---


async def fetch_installation_repos(installation_id: int) -> list[dict]:
    token = await get_installation_token(installation_id)
    repos: list[dict] = []
    page = 1
    async with httpx.AsyncClient(timeout=30) as client:
        while True:
            resp = await client.get(
                f"{GITHUB_API}/installation/repositories",
                headers=_auth_headers(token),
                params={"per_page": 100, "page": page},
            )
            resp.raise_for_status()
            data = resp.json()
            repos.extend(data.get("repositories", []))
            if len(repos) >= data.get("total_count", 0):
                break
            page += 1
    return repos


async def fetch_installation_info(installation_id: int) -> dict:
    app_jwt = _generate_jwt()
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.get(
            f"{GITHUB_API}/app/installations/{installation_id}",
            headers={
                "Authorization": f"Bearer {app_jwt}",
                "Accept": "application/vnd.github+json",
            },
        )
        resp.raise_for_status()
        return resp.json()


# --- PR Operations ---


async def fetch_pr_diff(
    installation_id: int, owner: str, repo: str, pull_number: int
) -> str:
    token = await get_installation_token(installation_id)
    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.get(
            f"{GITHUB_API}/repos/{owner}/{repo}/pulls/{pull_number}",
            headers={
                "Authorization": f"token {token}",
                "Accept": "application/vnd.github.v3.diff",
            },
        )
        resp.raise_for_status()
        return resp.text


async def fetch_pr_files(
    installation_id: int, owner: str, repo: str, pull_number: int
) -> list[FileChange]:
    token = await get_installation_token(installation_id)
    files: list[FileChange] = []
    page = 1
    async with httpx.AsyncClient(timeout=30) as client:
        while True:
            resp = await client.get(
                f"{GITHUB_API}/repos/{owner}/{repo}/pulls/{pull_number}/files",
                headers=_auth_headers(token),
                params={"per_page": 100, "page": page},
            )
            resp.raise_for_status()
            data = resp.json()
            if not data:
                break
            for f in data:
                files.append(
                    FileChange(
                        filename=f["filename"],
                        status=f["status"],
                        patch=f.get("patch", ""),
                        additions=f.get("additions", 0),
                        deletions=f.get("deletions", 0),
                    )
                )
            if len(data) < 100:
                break
            page += 1
    return files


async def fetch_pr_info(
    installation_id: int, owner: str, repo: str, pull_number: int
) -> dict:
    token = await get_installation_token(installation_id)
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.get(
            f"{GITHUB_API}/repos/{owner}/{repo}/pulls/{pull_number}",
            headers=_auth_headers(token),
        )
        resp.raise_for_status()
        return resp.json()


# --- Comment Operations ---


async def post_review_comments(
    installation_id: int,
    owner: str,
    repo: str,
    pull_number: int,
    commit_sha: str,
    comments: list[InlineComment],
) -> None:
    if not comments:
        return

    token = await get_installation_token(installation_id)
    review_comments = []
    for c in comments:
        review_comments.append(
            {
                "path": c.path,
                "line": c.line,
                "side": c.side,
                "body": f"**[{c.severity.value.upper()}]** {c.body}",
            }
        )

    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(
            f"{GITHUB_API}/repos/{owner}/{repo}/pulls/{pull_number}/reviews",
            headers=_auth_headers(token),
            json={
                "commit_id": commit_sha,
                "body": "AI Review - Inline Comments",
                "event": "COMMENT",
                "comments": review_comments,
            },
        )
        if resp.status_code == 422:
            logger.warning(
                "review_comments_validation_error",
                status=resp.status_code,
                body=resp.text,
            )
            for comment_data in review_comments:
                await _post_single_comment(
                    client, token, owner, repo, pull_number, commit_sha, comment_data
                )
        else:
            resp.raise_for_status()
            logger.info(
                "review_comments_posted",
                repo=f"{owner}/{repo}",
                pr=pull_number,
                count=len(comments),
            )


async def _post_single_comment(
    client: httpx.AsyncClient,
    token: str,
    owner: str,
    repo: str,
    pull_number: int,
    commit_sha: str,
    comment: dict,
) -> None:
    try:
        resp = await client.post(
            f"{GITHUB_API}/repos/{owner}/{repo}/pulls/{pull_number}/comments",
            headers=_auth_headers(token),
            json={**comment, "commit_id": commit_sha},
        )
        resp.raise_for_status()
    except httpx.HTTPStatusError:
        logger.warning("single_comment_failed", path=comment.get("path"))


async def post_summary_comment(
    installation_id: int,
    owner: str,
    repo: str,
    pull_number: int,
    summary: str,
    score: int,
    issues_found: int,
) -> None:
    token = await get_installation_token(installation_id)
    body = (
        f"## 🤖 AI PR Review Summary\n\n"
        f"**Score:** {score}/100 | **Issues Found:** {issues_found}\n\n"
        f"---\n\n{summary}\n\n"
        f"---\n*Generated by AI PR Reviewer*"
    )
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(
            f"{GITHUB_API}/repos/{owner}/{repo}/issues/{pull_number}/comments",
            headers=_auth_headers(token),
            json={"body": body},
        )
        resp.raise_for_status()
        logger.info("summary_comment_posted", repo=f"{owner}/{repo}", pr=pull_number)
