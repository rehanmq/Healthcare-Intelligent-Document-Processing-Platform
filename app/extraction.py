"""Real Azure adapters and a deliberately unscored local text baseline."""
import io
import re
from typing import Protocol

from pypdf import PdfReader

from app.config import Settings
from app.models import Extraction, ExtractedField, FIELD_NAMES


class ExtractionError(Exception):
    """Safe, fixed messages only; never return raw cloud exceptions/document contents."""


class Provider(Protocol):
    def extract(self, content: bytes, file_kind: str) -> Extraction: ...


LABELS = {
    "member_id": ("Member ID", "Member Number"),
    "patient_name": ("Patient Name", "Member Name"),
    "provider_npi": ("Provider NPI", "NPI"),
    "service_date": ("Service Date", "Date of Service"),
    "billed_amount": ("Billed Amount", "Total Charges"),
    "plan_id": ("Plan ID",), "effective_date": ("Effective Date",), "subject": ("Subject",),
}


def rule_extract(text: str, provider: str) -> Extraction:
    """A transparent baseline for controlled, labeled templates. No invented probability scores."""
    markers = {
        "claim": r"(?im)^\s*(?:HEALTHCARE\s+)?CLAIM\s+FORM\s*$",
        "enrollment": r"(?im)^\s*(?:MEMBER\s+)?ENROLLMENT\s+FORM\s*$",
        "correspondence": r"(?im)^\s*PROVIDER\s+CORRESPONDENCE\s*$",
    }
    matches = [kind for kind, pattern in markers.items() if re.search(pattern, text)]
    kind = matches[0] if len(matches) == 1 else "unknown"
    fields = {}
    warnings = []
    if len(matches) > 1:
        warnings.append("Multiple document types found. Split the upload before review.")
    for name, aliases in LABELS.items():
        pattern = r"(?im)^\s*(?:" + "|".join(re.escape(x) for x in aliases) + r")[ \t]*:[ \t]*([^\r\n]*)"
        found = list(re.finditer(pattern, text))
        if found:
            match = found[0]
            value = match.group(1).strip() or None
            fields[name] = ExtractedField(value=value, source_text=match.group(0).strip())
            if len(found) > 1:
                warnings.append(f"Repeated label for {name}. Verify the intended value.")
    return Extraction(document_type=kind, provider=provider, fields=fields,
                      text_preview=text[:12000], warnings=warnings)


class DemoProvider:
    def extract(self, content: bytes, file_kind: str) -> Extraction:
        try:
            if file_kind == "txt":
                text = content.decode("utf-8")
            elif file_kind == "pdf":
                reader = PdfReader(io.BytesIO(content))
                text = "\n".join(page.extract_text() or "" for page in reader.pages)
            else:
                raise ExtractionError("Demo mode accepts UTF-8 text or text-based PDF files. Use Azure for scanned documents/images.")
        except (UnicodeDecodeError, ValueError) as exc:
            raise ExtractionError("The document could not be read.") from exc
        if not text.strip():
            raise ExtractionError("No embedded text found. Use Azure OCR for scanned PDFs.")
        return rule_extract(text, "demo")


class AzureProvider:
    def __init__(self, settings: Settings, client=None):
        self.settings = settings
        self.client = client  # Injection allows SDK contract tests without credentials/network calls.

    def _create_client(self):
        from azure.ai.documentintelligence import DocumentIntelligenceClient
        from azure.core.credentials import AzureKeyCredential
        from azure.identity import DefaultAzureCredential

        key = self.settings.azure_document_key.get_secret_value()
        credential = AzureKeyCredential(key) if key else DefaultAzureCredential()
        return DocumentIntelligenceClient(
            self.settings.azure_document_endpoint, credential, api_version="2024-11-30",
            connection_timeout=10, read_timeout=30, retry_total=2,
        )

    def extract(self, content: bytes, file_kind: str) -> Extraction:
        client = self.client or self._create_client()
        try:
            if self.settings.provider == "azure_layout":
                result = client.begin_analyze_document(
                    "prebuilt-layout", body=io.BytesIO(content),
                ).result(timeout=self.settings.azure_poll_timeout_seconds)
                # OCR confidence is not the same as semantic field confidence.
                # Regex matches remain unscored and go to human review.
                return rule_extract(result.content or "", "azure_layout")
            return self._custom(client, content)
        except ExtractionError:
            raise
        except Exception as exc:
            raise ExtractionError("Azure processing failed or timed out. Check resource access, configuration, and service health.") from exc
        finally:
            if self.client is None:
                client.close()

    def _custom(self, client, content: bytes) -> Extraction:
        classified = client.begin_classify_document(
            self.settings.azure_classifier_id, body=io.BytesIO(content), split="none",
        ).result(timeout=self.settings.azure_poll_timeout_seconds)
        documents = classified.documents or []
        if len(documents) != 1:
            return Extraction(document_type="unknown", provider="azure_custom",
                              warnings=["Expected one document per upload. Split document packets before processing."])
        classification = documents[0]
        kind = classification.doc_type
        if kind not in self.settings.azure_extraction_models:
            return Extraction(document_type="unknown", provider="azure_custom",
                              warnings=["Classifier returned an unsupported document class."])
        # Do not invoke an expensive extraction model for an uncertain classification.
        if classification.confidence is None or classification.confidence < self.settings.classification_threshold:
            return Extraction(document_type=kind, provider="azure_custom",
                              classification_confidence=classification.confidence,
                              warnings=["Classification is uncertain. Reject and re-upload an unambiguous document, or enter verified fields manually."])
        result = client.begin_analyze_document(
            self.settings.azure_extraction_models[kind], body=io.BytesIO(content),
        ).result(timeout=self.settings.azure_poll_timeout_seconds)
        if len(result.documents or []) != 1:
            return Extraction(document_type=kind, provider="azure_custom",
                              classification_confidence=classification.confidence,
                              warnings=["Custom extraction did not return exactly one document."])
        fields = {}
        warnings = []
        for name, field in (result.documents[0].fields or {}).items():
            if name not in FIELD_NAMES:
                warnings.append("Custom extraction contains an unmapped field. Check the configured field schema.")
                continue
            # The training guide specifies string fields so IDs retain leading zeros.
            value = field.value_string if field.type == "string" else field.content
            regions = field.bounding_regions or []
            fields[name] = ExtractedField(value=value, confidence=field.confidence,
                                          source_text=field.content,
                                          page=regions[0].page_number if regions else None)
        return Extraction(document_type=kind, provider="azure_custom", fields=fields,
                          classification_confidence=classification.confidence,
                          text_preview=(result.content or "")[:12000], warnings=warnings)


def create_provider(settings: Settings) -> Provider:
    return DemoProvider() if settings.provider == "demo" else AzureProvider(settings)
