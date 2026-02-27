import asyncio
import fnmatch
from datetime import datetime

import structlog

from app.ai_providers.registry import get_provider
from app.db import get_installation, update_review_status
from app.github_service import (
    fetch_pr_files,
    fetch_pr_info,
    post_review_comments,
    post_summary_comment,
)
from app.models import (
    FileChange,
    InlineComment,
    Installation,
    ReviewerConfig,
    ReviewResult,
    ReviewSeverity,
)

logger = structlog.get_logger()

MAX_DIFF_CHARS = 100_000
MAX_FILES_PER_CHUNK = 15
REVIEW_TIMEOUT = 300  # 5 minutes
MAX_RETRIES = 2


# --- Static Rules ---

STATIC_RULES: list[
    tuple[str, str, ReviewSeverity]
] = [
    (r"TODO|FIXME|HACK|XXX", "Contains TODO/FIXME marker", ReviewSeverity.INFO),
    (r"console\.log\(", "Leftover console.log statement", ReviewSeverity.WARNING),
    (r"debugger;", "Debugger statement left in code", ReviewSeverity.ERROR),
    (r"binding\.pry", "Debugger binding left in code", ReviewSeverity.ERROR),
    (r"import pdb", "Python debugger import left in code", ReviewSeverity.ERROR),
    (
        r"password\s*=\s*['\"][^'\"]+['\"]",
        "Possible hardcoded password",
        ReviewSeverity.CRITICAL,
    ),
    (
        r"(api[_-]?key|secret|token)\s*=\s*['\"][^'\"]+['\"]",
        "Possible hardcoded secret",
        ReviewSeverity.CRITICAL,
    ),
]


def run_static_rules(changes: list[FileChange]) -> list[InlineComment]:
    import re

    comments: list[InlineComment] = []
    for change in changes:
        if not change.patch:
            continue
        lines = change.patch.split("\n")
        current_line = 0
        for line_text in lines:
            if line_text.startswith("@@"):
                match = re.search(r"\+(\d+)", line_text)
                if match:
                    current_line = int(match.group(1)) - 1
                continue
            if line_text.startswith("+") and not line_text.startswith("+++"):
                current_line += 1
                for pattern, message, severity in STATIC_RULES:
                    if re.search(pattern, line_text, re.IGNORECASE):
                        comments.append(
                            InlineComment(
                                path=change.filename,
                                line=current_line,
                                body=f"[Static Analysis] {message}",
                                severity=severity,
                            )
                        )
            elif line_text.startswith("-"):
                continue
            else:
                current_line += 1
    return comments


# --- File Filtering ---


def should_ignore_file(filename: str, ignore_patterns: list[str]) -> bool:
    default_ignores = [
        "*.lock",
        "*.min.js",
        "*.min.css",
        "package-lock.json",
        "yarn.lock",
        "pnpm-lock.yaml",
        "*.map",
        "*.svg",
        "*.png",
        "*.jpg",
        "*.gif",
        "*.ico",
        "*.woff",
        "*.woff2",
        "*.ttf",
        "*.eot",
    ]
    all_patterns = default_ignores + ignore_patterns
    return any(fnmatch.fnmatch(filename, pat) for pat in all_patterns)


def filter_changes(
    changes: list[FileChange], ignore_patterns: list[str]
) -> list[FileChange]:
    return [c for c in changes if not should_ignore_file(c.filename, ignore_patterns)]


# --- Diff Chunking ---


def chunk_changes(
    changes: list[FileChange], max_chars: int = MAX_DIFF_CHARS
) -> list[list[FileChange]]:
    chunks: list[list[FileChange]] = []
    current_chunk: list[FileChange] = []
    current_size = 0

    for change in changes:
        patch_size = len(change.patch)
        if (
            current_size + patch_size > max_chars
            or len(current_chunk) >= MAX_FILES_PER_CHUNK
        ) and current_chunk:
            chunks.append(current_chunk)
            current_chunk = []
            current_size = 0

        if patch_size > max_chars:
            truncated = FileChange(
                filename=change.filename,
                status=change.status,
                patch=change.patch[:max_chars]
                + "\n... (truncated due to size)",
                additions=change.additions,
                deletions=change.deletions,
            )
            chunks.append([truncated])
        else:
            current_chunk.append(change)
            current_size += patch_size

    if current_chunk:
        chunks.append(current_chunk)

    return chunks if chunks else [changes]


# --- Branch Filtering ---


def should_review_branch(branch: str, branch_filters: list[str]) -> bool:
    if not branch_filters:
        return True
    return any(fnmatch.fnmatch(branch, f) for f in branch_filters)


# --- Core Review Function ---


async def review_pull_request(
    installation_id: int,
    repo_full_name: str,
    pull_number: int,
) -> ReviewResult | None:
    log = logger.bind(
        installation_id=installation_id,
        repo=repo_full_name,
        pr=pull_number,
    )

    # Load installation settings
    inst_doc = await get_installation(installation_id)
    if not inst_doc:
        log.warning("installation_not_found")
        return None

    inst = Installation(**inst_doc)

    if not inst.reviewer.enabled:
        log.info("reviewer_disabled")
        return None

    # Check repo is enabled
    owner, repo = repo_full_name.split("/")
    repo_config = next(
        (r for r in inst.repo_settings if r.repo_name == repo_full_name), None
    )
    if repo_config and not repo_config.enabled:
        log.info("repo_disabled")
        return None

    # Fetch PR info for branch check
    pr_info = await fetch_pr_info(installation_id, owner, repo, pull_number)
    base_branch = pr_info.get("base", {}).get("ref", "")
    head_sha = pr_info.get("head", {}).get("sha", "")

    # Check branch filters
    branch_filters = repo_config.branch_filters if repo_config else []
    if branch_filters and not should_review_branch(base_branch, branch_filters):
        log.info("branch_filtered", branch=base_branch)
        return None

    # Mark review as processing
    await update_review_status(
        installation_id, repo_full_name, pull_number, head_sha, "processing"
    )

    try:
        # Fetch files
        changes = await fetch_pr_files(installation_id, owner, repo, pull_number)

        # Filter ignored files
        ignore_patterns = repo_config.ignore_patterns if repo_config else []
        changes = filter_changes(changes, ignore_patterns)

        if not changes:
            log.info("no_reviewable_changes")
            await update_review_status(
                installation_id, repo_full_name, pull_number, head_sha, "completed",
                result={"summary": "No reviewable changes.", "score": 100, "issues_found": 0},
            )
            return ReviewResult(summary="No reviewable changes.", score=100)

        # Run static rules
        static_comments = run_static_rules(changes)

        # Chunk large diffs
        chunks = chunk_changes(changes)
        provider = get_provider(inst.reviewer.provider)

        # Run AI review on each chunk with timeout and retry
        all_ai_comments: list[InlineComment] = []
        summaries: list[str] = []
        scores: list[int] = []

        for i, chunk in enumerate(chunks):
            for attempt in range(MAX_RETRIES + 1):
                try:
                    result = await asyncio.wait_for(
                        provider.review(chunk, inst.reviewer),
                        timeout=REVIEW_TIMEOUT,
                    )
                    all_ai_comments.extend(result.inline_comments)
                    if result.summary:
                        summaries.append(result.summary)
                    scores.append(result.score)
                    break
                except asyncio.TimeoutError:
                    log.warning("ai_review_timeout", chunk=i, attempt=attempt)
                    if attempt == MAX_RETRIES:
                        summaries.append(f"Chunk {i + 1}: Review timed out.")
                except Exception as e:
                    log.error("ai_review_error", chunk=i, attempt=attempt, error=str(e))
                    if attempt == MAX_RETRIES:
                        summaries.append(f"Chunk {i + 1}: Review failed - {e}")

        # Merge results
        all_comments = static_comments + all_ai_comments
        avg_score = int(sum(scores) / len(scores)) if scores else 50
        combined_summary = "\n\n".join(summaries) if summaries else "Review completed."

        final_result = ReviewResult(
            summary=combined_summary,
            inline_comments=all_comments,
            score=avg_score,
            issues_found=len(all_comments),
        )

        # Post to GitHub
        if all_comments:
            await post_review_comments(
                installation_id, owner, repo, pull_number, head_sha, all_comments
            )

        await post_summary_comment(
            installation_id,
            owner,
            repo,
            pull_number,
            combined_summary,
            avg_score,
            len(all_comments),
        )

        # Save result
        await update_review_status(
            installation_id,
            repo_full_name,
            pull_number,
            head_sha,
            "completed",
            result=final_result.model_dump(),
        )

        log.info(
            "review_completed",
            score=avg_score,
            issues=len(all_comments),
        )
        return final_result

    except Exception as e:
        log.error("review_failed", error=str(e))
        await update_review_status(
            installation_id,
            repo_full_name,
            pull_number,
            head_sha,
            "failed",
            error=str(e),
        )
        raise
