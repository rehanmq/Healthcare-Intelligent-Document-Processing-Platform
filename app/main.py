import hashlib
import hmac
import io
import logging
import time
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from fastapi import Depends, FastAPI, File, HTTPException, Query, Response, UploadFile
from fastapi.responses import FileResponse
from fastapi.security import APIKeyHeader
from fastapi.staticfiles import StaticFiles
from pypdf import PdfReader
from starlette.concurrency import run_in_threadpool

from app.config import Settings
from app.extraction import ExtractionError, Provider, create_provider
from app.models import AuditEvent, DocumentRecord, FIELD_NAMES, ReviewRequest
from app.repository import ConflictError, Repository
from app.validation import content_issues, normalized_fields, routing_issues

logger = logging.getLogger("healthcare_idp")
STATIC = Path(__file__).parent / "static"


def inspect_upload(content: bytes, filename: str, settings: Settings) -> str:
    """Verify basic signatures, PDF page count, and provider-supported types."""
    if not content:
        raise HTTPException(400, "Upload is empty.")
    if len(content) > settings.max_upload_bytes:
        raise HTTPException(413, "Upload exceeds the configured size limit.")
    suffix = Path(filename).suffix.lower()
    if suffix == ".pdf" and content.startswith(b"%PDF-"):
        try:
            reader = PdfReader(io.BytesIO(content))
            if reader.is_encrypted or not 1 <= len(reader.pages) <= settings.max_pdf_pages:
                raise ValueError
        except Exception:
            raise HTTPException(400, "PDF is invalid, encrypted, or exceeds the configured page limit.") from None
        return "pdf"
    if suffix == ".txt" and settings.provider == "demo":
        return "txt"
    if settings.provider != "demo":
        if suffix == ".png" and content.startswith(b"\x89PNG\r\n\x1a\n"):
            return "png"
        if suffix in (".jpg", ".jpeg") and content.startswith(b"\xff\xd8\xff"):
            return "jpeg"
    raise HTTPException(415, "Unsupported file. Demo: TXT/text PDF. Azure: PDF/PNG/JPEG with matching file signatures.")


def create_app(settings: Settings | None = None, provider: Provider | None = None) -> FastAPI:
    settings = settings or Settings()
    repository = Repository(settings.database_path)
    provider = provider or create_provider(settings)
    app = FastAPI(title="Healthcare Intelligent Document Processing", version="0.1.0",
                  description="Synthetic-data portfolio application. Local demo and Azure adapters.")
    app.state.repository = repository
    header = APIKeyHeader(name="X-API-Key", auto_error=False)

    def authenticate(key: Annotated[str | None, Depends(header)]):
        if not key or not hmac.compare_digest(key.encode(), settings.api_key.get_secret_value().encode()):
            raise HTTPException(401, "A valid X-API-Key header is required.")

    auth = [Depends(authenticate)]

    @app.middleware("http")
    async def response_headers(request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'; img-src 'self' data:; frame-ancestors 'none'"
        # Swagger uses an upstream CDN; relax only its public documentation HTML.
        if request.url.path in ("/docs", "/redoc"):
            del response.headers["Content-Security-Policy"]
        return response

    def find(document_id: UUID) -> DocumentRecord:
        record = repository.get(str(document_id))
        if record is None:
            raise HTTPException(404, "Document was not found.")
        return record

    @app.get("/", include_in_schema=False)
    def home():
        return FileResponse(STATIC / "index.html")

    @app.get("/health")
    def health():
        return {"status": "ok", "provider": settings.provider, "version": "0.1.0"}

    @app.post("/documents", response_model=DocumentRecord, dependencies=auth, status_code=201)
    async def upload_document(response: Response, file: UploadFile = File(...)):
        try:
            content = await file.read(settings.max_upload_bytes + 1)
            kind = inspect_upload(content, file.filename or "", settings)
        finally:
            await file.close()
        content_hash = hashlib.sha256(content).hexdigest()
        key = hashlib.sha256((content_hash + settings.pipeline_fingerprint()).encode()).hexdigest()
        existing = await run_in_threadpool(repository.by_dedup_key, key)
        if existing:
            response.status_code = 200
            return existing
        started = time.perf_counter()
        try:
            extraction = await run_in_threadpool(provider.extract, content, kind)
        except ExtractionError as exc:
            raise HTTPException(422 if settings.provider == "demo" else 502, str(exc)) from None
        except Exception:
            # Fixed message: never echo raw SDK errors, endpoint URLs, or document values.
            logger.warning("document_processing_failed provider=%s", settings.provider)
            raise HTTPException(502, "Document processing failed. Check provider configuration and file readability.") from None
        issues = routing_issues(extraction, settings)
        processing_ms = round((time.perf_counter() - started) * 1000, 2)
        record, created = await run_in_threadpool(repository.create, key, content_hash, extraction, issues, processing_ms)
        response.status_code = 201 if created else 200
        logger.info("document_processed id=%s provider=%s status=%s duration_ms=%s",
                    record.id, settings.provider, record.status, processing_ms)
        return record

    @app.get("/documents", response_model=list[DocumentRecord], dependencies=auth)
    def list_documents(status: Literal["needs_review", "accepted", "rejected"] | None = None,
                       limit: Annotated[int, Query(ge=1, le=100)] = 50,
                       offset: Annotated[int, Query(ge=0)] = 0):
        return repository.list(status, limit, offset)

    @app.get("/documents/{document_id}", response_model=DocumentRecord, dependencies=auth)
    def get_document(document_id: UUID):
        return find(document_id)

    @app.post("/documents/{document_id}/review", response_model=DocumentRecord, dependencies=auth)
    def review_document(document_id: UUID, request: ReviewRequest):
        record = find(document_id)
        if record.version != request.expected_version or record.status != "needs_review":
            raise HTTPException(409, "Document changed or was already reviewed. Refresh before reviewing.")
        if any(name not in FIELD_NAMES for name in request.corrections):
            raise HTTPException(400, "Corrections contain an unsupported field name.")
        if any(len(value) > 500 for value in request.corrections.values()):
            raise HTTPException(400, "Each corrected value must contain at most 500 characters.")
        if request.decision == "reject" and (request.corrections or request.document_type):
            raise HTTPException(400, "Rejection cannot include corrections or document type changes.")
        if request.decision == "accept":
            record.effective_document_type = request.document_type or record.effective_document_type
            fields = dict(record.effective_fields)
            fields.update({name: value.strip() or None for name, value in request.corrections.items()})
            issues = content_issues(record.effective_document_type, fields)
            if issues:
                raise HTTPException(422, detail=[issue.model_dump() for issue in issues])
            # Acceptance explicitly attests verification of the type and all required fields.
            # Original extraction, scores, and source evidence remain unchanged.
            record.effective_fields = normalized_fields(fields)
            record.validation_issues = []
            record.status = "accepted"
        else:
            record.status = "rejected"
        changed = sorted(request.corrections)
        if request.document_type:
            changed.append("document_type")
        try:
            return repository.save_review(record, request.expected_version, request.reviewer, changed)
        except ConflictError as exc:
            raise HTTPException(409, str(exc)) from None

    @app.get("/documents/{document_id}/export", dependencies=auth)
    def export_document(document_id: UUID):
        record = find(document_id)
        if record.status != "accepted":
            raise HTTPException(409, "Only accepted documents can be exported.")
        return {"schema_version": "1.0", "document_id": record.id, "record_version": record.version,
                "document_type": record.effective_document_type,
                "fields": normalized_fields(record.effective_fields), "status": record.status}

    @app.get("/documents/{document_id}/audit", response_model=list[AuditEvent], dependencies=auth)
    def audit_document(document_id: UUID):
        find(document_id)
        return repository.audit(str(document_id))

    app.mount("/assets", StaticFiles(directory=STATIC), name="assets")
    return app


app = create_app()
