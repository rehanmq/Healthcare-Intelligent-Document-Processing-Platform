from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

DocumentType = Literal["claim", "enrollment", "correspondence", "unknown"]

REQUIRED_FIELDS = {
    "claim": ("member_id", "provider_npi", "service_date", "billed_amount"),
    "enrollment": ("member_id", "plan_id", "effective_date"),
    "correspondence": ("member_id", "subject"),
}
FIELD_NAMES = {
    "member_id", "patient_name", "provider_npi", "service_date", "billed_amount",
    "plan_id", "effective_date", "subject",
}


class ExtractedField(BaseModel):
    value: str | None = None
    confidence: float | None = Field(default=None, ge=0, le=1)
    source_text: str | None = None
    page: int | None = None


class Extraction(BaseModel):
    document_type: DocumentType
    classification_confidence: float | None = Field(default=None, ge=0, le=1)
    provider: str
    fields: dict[str, ExtractedField] = Field(default_factory=dict)
    text_preview: str = ""
    warnings: list[str] = Field(default_factory=list)


class Issue(BaseModel):
    code: str
    field: str | None = None
    message: str


class ReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_version: int = Field(ge=1)
    decision: Literal["accept", "reject"]
    reviewer: str = Field(min_length=3, max_length=80, pattern=r"^[A-Za-z0-9_.@-]+$")
    document_type: DocumentType | None = None
    corrections: dict[str, str] = Field(default_factory=dict, max_length=20)


class DocumentRecord(BaseModel):
    id: str
    created_at: str
    updated_at: str
    version: int
    status: Literal["needs_review", "accepted", "rejected"]
    content_sha256: str
    processing_ms: float
    extraction: Extraction
    effective_document_type: DocumentType
    effective_fields: dict[str, str | None]
    validation_issues: list[Issue]


class AuditEvent(BaseModel):
    action: str
    timestamp: str
    actor: str
    version: int
    changed_fields: list[str]
