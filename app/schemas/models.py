from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Role(StrEnum):
    client = "client"
    agent = "agent"


class Category(StrEnum):
    account = "account"
    billing = "billing"
    bug = "bug"
    feature = "feature"
    security = "security"
    other = "other"


class Priority(StrEnum):
    low = "low"
    normal = "normal"
    high = "high"
    critical = "critical"


class TicketStatus(StrEnum):
    open = "open"
    in_progress = "in_progress"
    resolved = "resolved"


class ProviderKind(StrEnum):
    main = "main"
    fallback = "fallback"
    cache = "cache"
    mock = "mock"
    recorded = "recorded"


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=128)


class RegistrationRequest(BaseModel):
    username: str = Field(min_length=3, max_length=32, pattern=r"^[a-zA-Z0-9_.-]+$")
    password: str = Field(min_length=8, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: Role


class TicketCreate(BaseModel):
    title: str = Field(min_length=3, max_length=160)
    description: str = Field(min_length=10, max_length=5000)

    @field_validator("title", "description")
    @classmethod
    def no_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be blank")
        return value.strip()


class TriageOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category: Category
    priority: Priority
    summary: str = Field(min_length=4, max_length=500)
    suggested_reply: str = Field(min_length=8, max_length=2000)
    confidence: float = Field(ge=0, le=1)
    missing_info: bool
    provider_kind: ProviderKind


class CommentCreate(BaseModel):
    body: str = Field(min_length=1, max_length=3000)

    @field_validator("body")
    @classmethod
    def no_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be blank")
        return value.strip()


class TicketUpdate(BaseModel):
    status: TicketStatus | None = None
    suggested_reply: str | None = Field(default=None, min_length=8, max_length=2000)


class UserSummary(BaseModel):
    id: int
    username: str
    role: Role


class CommentOut(BaseModel):
    id: int
    author: str
    body: str
    created_at: datetime


class ReplyVersionOut(BaseModel):
    id: int
    body: str
    edited: bool
    approved: bool
    created_at: datetime


class TicketOut(BaseModel):
    id: int
    owner_id: int
    title: str
    description: str
    status: TicketStatus
    triage: TriageOutput
    comments: list[CommentOut] = Field(default_factory=list)
    reply_versions: list[ReplyVersionOut] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class StatsOut(BaseModel):
    statuses: dict[str, int]
    categories: dict[str, int]
    critical_priority: int
