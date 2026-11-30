"""SQLite storage with atomic review updates and immutable machine extraction."""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from app.models import AuditEvent, DocumentRecord, Extraction, Issue


class ConflictError(Exception):
    pass


def timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


class Repository:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS documents (
                    id TEXT PRIMARY KEY, dedup_key TEXT UNIQUE NOT NULL,
                    status TEXT NOT NULL, created_at TEXT NOT NULL,
                    version INTEGER NOT NULL, payload TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS audit (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    document_id TEXT NOT NULL REFERENCES documents(id),
                    payload TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS documents_status ON documents(status, created_at);
            """)

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.execute("PRAGMA foreign_keys = ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    def by_dedup_key(self, key: str) -> DocumentRecord | None:
        with self.connection() as db:
            row = db.execute("SELECT payload FROM documents WHERE dedup_key = ?", (key,)).fetchone()
        return DocumentRecord.model_validate_json(row[0]) if row else None

    def get(self, document_id: str) -> DocumentRecord | None:
        with self.connection() as db:
            row = db.execute("SELECT payload FROM documents WHERE id = ?", (document_id,)).fetchone()
        return DocumentRecord.model_validate_json(row[0]) if row else None

    def create(self, key: str, content_hash: str, extraction: Extraction,
               issues: list[Issue], processing_ms: float) -> tuple[DocumentRecord, bool]:
        now = timestamp()
        record = DocumentRecord(
            id=str(uuid4()), created_at=now, updated_at=now, version=1,
            status="needs_review" if issues else "accepted", content_sha256=content_hash,
            processing_ms=processing_ms, extraction=extraction,
            effective_document_type=extraction.document_type,
            effective_fields={name: field.value for name, field in extraction.fields.items()},
            validation_issues=issues,
        )
        with self.connection() as db:
            cursor = db.execute(
                "INSERT OR IGNORE INTO documents VALUES (?, ?, ?, ?, ?, ?)",
                (record.id, key, record.status, now, 1, record.model_dump_json()),
            )
            created = cursor.rowcount == 1
            if created:
                event = AuditEvent(action="processed", timestamp=now, actor="pipeline",
                                   version=1, changed_fields=[])
                db.execute("INSERT INTO audit(document_id, payload) VALUES (?, ?)",
                           (record.id, event.model_dump_json()))
            else:
                payload = db.execute("SELECT payload FROM documents WHERE dedup_key = ?", (key,)).fetchone()[0]
                record = DocumentRecord.model_validate_json(payload)
        return record, created

    def list(self, status: str | None = None, limit: int = 50, offset: int = 0) -> list[DocumentRecord]:
        with self.connection() as db:
            if status:
                rows = db.execute(
                    "SELECT payload FROM documents WHERE status = ? ORDER BY created_at DESC LIMIT ? OFFSET ?",
                    (status, limit, offset),
                ).fetchall()
            else:
                rows = db.execute("SELECT payload FROM documents ORDER BY created_at DESC LIMIT ? OFFSET ?", (limit, offset)).fetchall()
        return [DocumentRecord.model_validate_json(row[0]) for row in rows]

    def save_review(self, record: DocumentRecord, expected_version: int,
                    actor: str, changed_fields: list[str]) -> DocumentRecord:
        record.version = expected_version + 1
        record.updated_at = timestamp()
        with self.connection() as db:
            cursor = db.execute(
                "UPDATE documents SET status = ?, version = ?, payload = ? "
                "WHERE id = ? AND version = ? AND status = 'needs_review'",
                (record.status, record.version, record.model_dump_json(), record.id, expected_version),
            )
            if cursor.rowcount != 1:
                raise ConflictError("Document changed or was already reviewed. Refresh before reviewing.")
            event = AuditEvent(action=f"review_{record.status}", timestamp=record.updated_at,
                               actor=actor, version=record.version, changed_fields=changed_fields)
            db.execute("INSERT INTO audit(document_id, payload) VALUES (?, ?)",
                       (record.id, event.model_dump_json()))
        return record

    def audit(self, document_id: str) -> list[AuditEvent]:
        with self.connection() as db:
            rows = db.execute("SELECT payload FROM audit WHERE document_id = ? ORDER BY id", (document_id,)).fetchall()
        return [AuditEvent.model_validate_json(row[0]) for row in rows]
