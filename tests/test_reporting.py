import pytest

from app.config import Settings
from scripts.evaluate import evaluate, macro_f1
from scripts.reconcile import reconcile
from tests.conftest import ROOT


def test_evaluation_is_pre_review_and_marks_demo_limitations():
    report, predictions = evaluate(Settings(_env_file=None), ROOT / "samples/manifest.json")
    assert report["dataset_size"] == 7
    assert report["successful_documents"] == 7
    assert report["classification_macro_f1"] == 1.0
    assert report["manual_review_rate"] == 1.0
    assert len(predictions) == 7
    assert "not image OCR" in str(report["limitations"])


def test_f1_penalizes_misclassification():
    assert 0 < macro_f1(["claim", "claim", "enrollment"], ["claim", "enrollment", "enrollment"]) < 1


def test_reconciliation_includes_missing_documents_and_field_mismatches():
    before = [{"case_id": "one", "document_type": "claim", "fields": {"billed_amount": "100.00"}},
              {"case_id": "missing", "document_type": "claim", "fields": {}}]
    after = [{"case_id": "one", "document_type": "claim", "fields": {"billed_amount": "101.00"}}]
    report = reconcile(before, after)
    assert report["mismatch_count"] == 2
    assert {row["issue"] for row in report["mismatches"]} == {"value_mismatch", "missing_in_target"}


def test_reconciliation_rejects_duplicate_case_ids():
    row = {"case_id": "same", "document_type": "claim", "fields": {}}
    with pytest.raises(ValueError):
        reconcile([row, row], [row])
