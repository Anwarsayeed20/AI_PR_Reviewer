import json
from abc import ABC, abstractmethod

import structlog

from app.models import (
    FileChange,
    InlineComment,
    ReviewerConfig,
    ReviewResult,
    ReviewSeverity,
)

logger = structlog.get_logger()

REVIEW_SYSTEM_PROMPT = """You are an expert code reviewer. Analyze the provided code changes and produce a structured review.

Return ONLY valid JSON with this exact structure:
{
  "summary": "Brief overall assessment of the changes",
  "score": 75,
  "issues": [
    {
      "path": "file.py",
      "line": 10,
      "severity": "warning",
      "message": "Description of the issue"
    }
  ]
}

Severity levels: info, warning, error, critical

Focus on:
- Bugs and logic errors
- Security vulnerabilities
- Performance issues
- Code style and best practices
- Missing error handling

Be concise. Only flag real issues. Do NOT invent line numbers - only reference lines present in the diff."""


def build_review_prompt(changes: list[FileChange]) -> str:
    parts = ["Review the following code changes:\n"]
    for change in changes:
        if not change.patch:
            continue
        parts.append(f"### File: {change.filename} ({change.status})")
        parts.append(f"```diff\n{change.patch}\n```\n")
    return "\n".join(parts)


def parse_review_response(raw: str) -> ReviewResult:
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        lines = cleaned.split("\n")
        lines = lines[1:]  # remove ```json
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines)

    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        start = cleaned.find("{")
        end = cleaned.rfind("}") + 1
        if start >= 0 and end > start:
            try:
                data = json.loads(cleaned[start:end])
            except json.JSONDecodeError:
                logger.warning("ai_response_parse_failed", raw=raw[:200])
                return ReviewResult(
                    summary="AI response could not be parsed.",
                    score=50,
                    issues_found=0,
                )
        else:
            return ReviewResult(
                summary="AI response could not be parsed.",
                score=50,
                issues_found=0,
            )

    severity_map = {
        "info": ReviewSeverity.INFO,
        "warning": ReviewSeverity.WARNING,
        "error": ReviewSeverity.ERROR,
        "critical": ReviewSeverity.CRITICAL,
    }

    comments = []
    for issue in data.get("issues", []):
        sev = severity_map.get(issue.get("severity", "warning"), ReviewSeverity.WARNING)
        comments.append(
            InlineComment(
                path=issue.get("path", ""),
                line=max(1, issue.get("line", 1)),
                body=issue.get("message", ""),
                severity=sev,
            )
        )

    return ReviewResult(
        summary=data.get("summary", ""),
        inline_comments=comments,
        score=min(100, max(0, data.get("score", 50))),
        issues_found=len(comments),
    )


class AIProviderBase(ABC):
    @abstractmethod
    async def call_llm(
        self, system_prompt: str, user_prompt: str, config: ReviewerConfig
    ) -> str:
        ...

    async def review(
        self, changes: list[FileChange], config: ReviewerConfig
    ) -> ReviewResult:
        user_prompt = build_review_prompt(changes)
        raw = await self.call_llm(REVIEW_SYSTEM_PROMPT, user_prompt, config)
        return parse_review_response(raw)
