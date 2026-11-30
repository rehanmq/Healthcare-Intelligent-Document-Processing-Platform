from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from azure.ai.documentintelligence.models import AnalyzeResult, AnalyzedDocument, DocumentField

from app.config import Settings
from app.extraction import AzureProvider, ExtractionError


def settings(provider="azure_custom"):
    return Settings(_env_file=None, provider=provider, azure_document_endpoint="https://example.cognitiveservices.azure.com",
                    azure_classifier_id="classifier-id", azure_extraction_models={"claim": "claim-model", "enrollment": "enrollment-model", "correspondence": "correspondence-model"})


def custom_client(confidence=0.99):
    client = Mock()
    client.begin_classify_document.return_value.result.return_value = AnalyzeResult(
        documents=[AnalyzedDocument(doc_type="claim", confidence=confidence)],
    )
    client.begin_analyze_document.return_value.result.return_value = AnalyzeResult(
        content="Member ID: DEMO-X", documents=[AnalyzedDocument(doc_type="claim", fields={
            "member_id": DocumentField(type="string", value_string="DEMO-X", content="DEMO-X", confidence=0.97),
        })],
    )
    return client


def test_custom_adapter_uses_correct_sdk_contract_and_preserves_confidence():
    client = custom_client()
    extraction = AzureProvider(settings(), client).extract(b"fixture bytes", "pdf")
    assert extraction.document_type == "claim"
    assert extraction.classification_confidence == 0.99
    assert extraction.fields["member_id"].confidence == 0.97
    classify = client.begin_classify_document.call_args
    assert classify.args == ("classifier-id",)
    assert classify.kwargs["split"] == "none"
    assert classify.kwargs["body"].read() == b"fixture bytes"
    assert client.begin_analyze_document.call_args.args == ("claim-model",)


def test_low_classification_skips_extraction_model():
    client = custom_client(confidence=0.3)
    result = AzureProvider(settings(), client).extract(b"fixture", "pdf")
    client.begin_analyze_document.assert_not_called()
    assert result.classification_confidence == 0.3
    assert result.warnings


def test_layout_does_not_misrepresent_ocr_scores_as_field_scores():
    client = Mock()
    client.begin_analyze_document.return_value.result.return_value = SimpleNamespace(content="HEALTHCARE CLAIM FORM\nMember ID: DEMO-X\n")
    result = AzureProvider(settings("azure_layout"), client).extract(b"fixture", "pdf")
    assert client.begin_analyze_document.call_args.args == ("prebuilt-layout",)
    assert result.fields["member_id"].confidence is None
    assert result.provider == "azure_layout"


def test_azure_failure_message_does_not_echo_sensitive_error():
    client = Mock()
    client.begin_analyze_document.side_effect = RuntimeError("SECRET KEY AND PATIENT INFORMATION")
    with pytest.raises(ExtractionError) as error:
        AzureProvider(settings("azure_layout"), client).extract(b"fixture", "pdf")
    assert "SECRET" not in str(error.value)


def test_unsupported_document_class_is_flagged():
    client = custom_client()
    client.begin_classify_document.return_value.result.return_value = AnalyzeResult(documents=[AnalyzedDocument(doc_type="other", confidence=0.99)])
    result = AzureProvider(settings(), client).extract(b"fixture", "pdf")
    assert result.document_type == "unknown"
    client.begin_analyze_document.assert_not_called()


def test_missing_azure_configuration_fails_early():
    with pytest.raises(ValueError):
        Settings(_env_file=None, provider="azure_layout")
