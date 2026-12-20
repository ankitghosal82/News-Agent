from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

ResearchDepth = Literal["quick", "standard", "deep"]
NewsletterType = Literal["daily", "weekly", "topic", "report"]
ResearchStatus = Literal["queued", "running", "completed", "failed"]
EvidenceStatus = Literal[
    "Supported", "Partially supported", "Contradicted", "Insufficient evidence"
]


class ResearchCreate(BaseModel):
    topic: str = Field(min_length=3, max_length=240)
    depth: ResearchDepth = "standard"
    newsletter_type: NewsletterType = "topic"

    @field_validator("topic")
    @classmethod
    def clean_topic(cls, value: str) -> str:
        cleaned = " ".join(value.split())
        if len(cleaned) < 3:
            raise ValueError("Enter a research topic with at least three characters.")
        return cleaned


class SourceRead(BaseModel):
    id: str
    title: str
    url: str
    domain: str
    snippet: str
    content: str = ""
    content_status: str = "snippet only"
    published_at: str | None = None
    source_kind: str
    quality_score: float = Field(ge=0, le=1)
    quality_reason: str
    relevance_score: float = Field(ge=0, le=1)
    possible_duplicate_of: str | None = None


class ClaimRead(BaseModel):
    text: str
    status: EvidenceStatus
    evidence_source_ids: list[str]
    explanation: str


class ResearchEvent(BaseModel):
    at: datetime
    stage: str
    detail: str


class MessageRead(BaseModel):
    role: Literal["user", "assistant"]
    content: str
    created_at: datetime


class ResearchRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    topic: str
    depth: ResearchDepth
    newsletter_type: NewsletterType
    status: ResearchStatus
    stage: str
    newsletter: str | None
    executive_summary: str | None
    key_takeaways: list[str]
    sources: list[SourceRead]
    claims: list[ClaimRead]
    events: list[ResearchEvent]
    messages: list[MessageRead]
    errors: list[str]
    audit: dict
    created_at: datetime
    updated_at: datetime


class ResearchList(BaseModel):
    items: list[ResearchRead]
    total: int


class LoginRequest(BaseModel):
    password: str = Field(min_length=1, max_length=512)


class AuthStatus(BaseModel):
    auth_required: bool
    authenticated: bool


class QuestionRequest(BaseModel):
    question: str = Field(min_length=3, max_length=1200)

    @field_validator("question")
    @classmethod
    def clean_question(cls, value: str) -> str:
        return " ".join(value.split())


class QuestionResponse(BaseModel):
    answer: str
    sources: list[SourceRead]
