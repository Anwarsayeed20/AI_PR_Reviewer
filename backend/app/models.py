from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


class AIProvider(str, Enum):
    OPENROUTER = "openrouter"
    GROQ = "groq"
    HUGGINGFACE = "huggingface"
    CEREBRAS = "cerebras"


class ReviewerConfig(BaseModel):
    provider: AIProvider = AIProvider.OPENROUTER
    model: str = "meta-llama/llama-3.1-8b-instruct"
    temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    max_tokens: int = Field(default=4096, ge=256, le=16384)
    enabled: bool = True


class RepoSettings(BaseModel):
    repo_name: str
    enabled: bool = True
    branch_filters: list[str] = Field(default_factory=lambda: ["main", "master"])
    ignore_patterns: list[str] = Field(default_factory=list)


class Installation(BaseModel):
    installation_id: int
    account_login: str = ""
    selected_repos: list[str] = Field(default_factory=list)
    reviewer: ReviewerConfig = Field(default_factory=ReviewerConfig)
    repo_settings: list[RepoSettings] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class InstallationUpdate(BaseModel):
    selected_repos: list[str] | None = None
    reviewer: ReviewerConfig | None = None
    repo_settings: list[RepoSettings] | None = None


class ReviewSeverity(str, Enum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class InlineComment(BaseModel):
    path: str
    line: int
    side: str = "RIGHT"
    body: str
    severity: ReviewSeverity = ReviewSeverity.WARNING


class ReviewResult(BaseModel):
    summary: str = ""
    inline_comments: list[InlineComment] = Field(default_factory=list)
    score: int = Field(default=0, ge=0, le=100)
    issues_found: int = 0


class FileChange(BaseModel):
    filename: str
    status: str  # added, modified, removed, renamed
    patch: str = ""
    additions: int = 0
    deletions: int = 0


class ReviewRecord(BaseModel):
    installation_id: int
    repo_full_name: str
    pull_number: int
    head_sha: str
    status: str = "pending"  # pending, processing, completed, failed
    result: ReviewResult | None = None
    error: str | None = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    completed_at: datetime | None = None
