import re
from datetime import date
from decimal import Decimal, InvalidOperation

from app.config import Settings
from app.models import Extraction, Issue, REQUIRED_FIELDS


def content_issues(document_type: str, fields: dict[str, str | None]) -> list[Issue]:
    """Business validation stays independent from model confidence and human approval."""
    issues = []
    if document_type not in REQUIRED_FIELDS:
        return [Issue(code="unknown_document", message="Select a supported document type.")]
    for name in REQUIRED_FIELDS[document_type]:
        if not (fields.get(name) or "").strip():
            issues.append(Issue(code="required", field=name, message="Required field is missing."))
    for name in ("service_date", "effective_date"):
        value = fields.get(name)
        if value:
            try:
                if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
                    raise ValueError
                date.fromisoformat(value)
            except ValueError:
                issues.append(Issue(code="invalid_date", field=name, message="Use a valid YYYY-MM-DD date."))
    if fields.get("provider_npi") and not re.fullmatch(r"\d{10}", fields["provider_npi"]):
        issues.append(Issue(code="invalid_npi_format", field="provider_npi", message="NPI must contain 10 digits; registry verification is outside this demo."))
    if fields.get("billed_amount"):
        value = fields["billed_amount"]
        try:
            # Require conventional US money formatting before removing separators.
            if not re.fullmatch(r"\$?(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d{1,2})?", value):
                raise InvalidOperation
            amount = Decimal(value.replace("$", "").replace(",", ""))
            if not amount.is_finite() or amount <= 0:
                raise InvalidOperation
        except InvalidOperation:
            issues.append(Issue(code="invalid_amount", field="billed_amount", message="Amount must be a positive monetary value."))
    return issues


def routing_issues(extraction: Extraction, settings: Settings) -> list[Issue]:
    fields = {name: field.value for name, field in extraction.fields.items()}
    issues = content_issues(extraction.document_type, fields)
    if extraction.classification_confidence is None:
        issues.append(Issue(code="unscored_classification", message="Rule-based classification requires human verification."))
    elif extraction.classification_confidence < settings.classification_threshold:
        issues.append(Issue(code="low_classification_confidence", message="Document classification needs verification."))
    for name in REQUIRED_FIELDS.get(extraction.document_type, ()):
        field = extraction.fields.get(name)
        if field and field.value:
            if field.confidence is None:
                issues.append(Issue(code="unscored_field", field=name, message="Extraction has no model field confidence; verify against source."))
            elif field.confidence < settings.field_threshold:
                issues.append(Issue(code="low_field_confidence", field=name, message="Field confidence is below the configured threshold."))
    # Unknown custom fields or ambiguous batches must never silently pass automation.
    for warning in extraction.warnings:
        issues.append(Issue(code="extraction_warning", message=warning))
    return issues


def normalized_fields(fields: dict[str, str | None]) -> dict[str, str | None]:
    result = {key: value.strip() if value is not None else None for key, value in fields.items()}
    amount = result.get("billed_amount")
    if amount:
        try:
            number = Decimal(amount.replace("$", "").replace(",", ""))
            if number.is_finite():
                result["billed_amount"] = str(number.quantize(Decimal("0.01")))
        except InvalidOperation:
            pass
    return result
