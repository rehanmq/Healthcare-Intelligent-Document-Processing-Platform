import pytest

from app.config import Settings
from app.extraction import rule_extract
from app.models import Extraction, ExtractedField
from app.validation import content_issues, routing_issues

VALID = {"member_id": "DEMO-X", "provider_npi": "1234567893", "service_date": "2025-01-01", "billed_amount": "100.00"}


@pytest.mark.parametrize("field,value,code", [
    ("member_id", "", "required"), ("service_date", "2025-02-30", "invalid_date"),
    ("service_date", "01/01/2025", "invalid_date"), ("provider_npi", "123", "invalid_npi_format"),
    ("billed_amount", "-1", "invalid_amount"), ("billed_amount", "NaN", "invalid_amount"),
    ("billed_amount", "Infinity", "invalid_amount"), ("billed_amount", "0", "invalid_amount"),
    ("billed_amount", "1,2,3", "invalid_amount"),
])
def test_invalid_critical_values_are_blocked(field, value, code):
    fields = {**VALID, field: value}
    assert any(issue.code == code for issue in content_issues("claim", fields))


def test_currency_and_valid_leap_date_pass():
    assert content_issues("claim", {**VALID, "service_date": "2024-02-29", "billed_amount": "$1,234.50"}) == []


def test_low_confidence_critical_field_requires_review():
    extraction = Extraction(document_type="claim", provider="azure_custom", classification_confidence=0.99,
        fields={name: ExtractedField(value=value, confidence=0.99) for name, value in VALID.items()})
    extraction.fields["billed_amount"].confidence = 0.5
    assert any(issue.code == "low_field_confidence" for issue in routing_issues(extraction, Settings(_env_file=None)))


def test_low_classification_confidence_requires_review():
    extraction = Extraction(document_type="claim", provider="azure_custom", classification_confidence=0.5,
        fields={name: ExtractedField(value=value, confidence=0.99) for name, value in VALID.items()})
    assert any(issue.code == "low_classification_confidence" for issue in routing_issues(extraction, Settings(_env_file=None)))


def test_duplicate_labels_are_flagged_not_silently_auto_accepted():
    extraction = rule_extract("HEALTHCARE CLAIM FORM\nMember ID: DEMO-A\nMember ID: DEMO-B\n", "demo")
    assert extraction.warnings
    assert any(issue.code == "extraction_warning" for issue in routing_issues(extraction, Settings(_env_file=None)))


def test_empty_label_does_not_capture_next_field():
    extraction = rule_extract("HEALTHCARE CLAIM FORM\nMember ID:\nProvider NPI: 1234567893\n", "demo")
    assert extraction.fields["member_id"].value is None
    assert extraction.fields["provider_npi"].value == "1234567893"
