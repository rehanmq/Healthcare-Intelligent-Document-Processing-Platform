from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient

from app.config import Settings
from app.extraction import rule_extract
from app.main import create_app
from app.models import Extraction, ExtractedField
from tests.conftest import ROOT, upload_sample


def test_demo_upload_requires_review_and_prevents_export(client):
    response = upload_sample(client)
    assert response.status_code == 201
    record = response.json()
    assert record["status"] == "needs_review"
    assert record["extraction"]["fields"]["member_id"]["value"] == "DEMO-M1001"
    assert record["extraction"]["fields"]["member_id"]["confidence"] is None
    assert client.get(f"/documents/{record['id']}/export").status_code == 409


def test_accept_preserves_machine_value_and_records_correction(client):
    original = upload_sample(client).json()
    reviewed = client.post(f"/documents/{original['id']}/review", json={
        "expected_version": 1, "decision": "accept", "reviewer": "tester",
        "corrections": {"billed_amount": "275.00"},
    })
    assert reviewed.status_code == 200
    record = reviewed.json()
    assert record["version"] == 2
    assert record["extraction"]["fields"]["billed_amount"]["value"] == "250.00"
    assert record["effective_fields"]["billed_amount"] == "275.00"
    exported = client.get(f"/documents/{original['id']}/export").json()
    assert exported["fields"]["billed_amount"] == "275.00"
    assert exported["schema_version"] == "1.0"
    audit = client.get(f"/documents/{original['id']}/audit").json()
    assert audit[-1]["changed_fields"] == ["billed_amount"]
    assert "275.00" not in str(audit)  # Audit metadata excludes extracted/corrected values.


def test_missing_field_blocks_accept_until_corrected(client):
    original = upload_sample(client, "claim_missing_amount.pdf").json()
    path = f"/documents/{original['id']}/review"
    body = {"expected_version": 1, "decision": "accept", "reviewer": "tester"}
    assert client.post(path, json=body).status_code == 422
    assert client.get(f"/documents/{original['id']}").json()["version"] == 1
    body["corrections"] = {"billed_amount": "90.00"}
    assert client.post(path, json=body).json()["status"] == "accepted"


def test_review_concurrency_allows_only_one_decision(client):
    record = upload_sample(client).json()
    body = {"expected_version": 1, "decision": "accept", "reviewer": "tester"}
    def submit(_):
        return client.post(f"/documents/{record['id']}/review", json=body).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(submit, range(2))) == [200, 409]
    assert len(client.get(f"/documents/{record['id']}/audit").json()) == 2


def test_duplicate_upload_preserves_prior_review(client):
    record = upload_sample(client).json()
    client.post(f"/documents/{record['id']}/review", json={"expected_version": 1, "decision": "reject", "reviewer": "tester"})
    repeated = upload_sample(client)
    assert repeated.status_code == 200
    assert repeated.json()["id"] == record["id"]
    assert repeated.json()["status"] == "rejected"
    assert len(client.get("/documents").json()) == 1


def test_rejection_blocks_export(client):
    record = upload_sample(client).json()
    result = client.post(f"/documents/{record['id']}/review", json={"expected_version": 1, "decision": "reject", "reviewer": "tester"})
    assert result.json()["status"] == "rejected"
    assert client.get(f"/documents/{record['id']}/export").status_code == 409
    assert len(client.get("/documents?status=rejected").json()) == 1


def test_document_endpoints_require_key(client):
    client.headers.pop("X-API-Key")
    assert client.get("/documents").status_code == 401
    assert upload_sample(client).status_code == 401
    assert client.get("/health").status_code == 200


def test_file_signature_and_empty_files_are_rejected(client):
    assert client.post("/documents", files={"file": ("fake.pdf", b"not a pdf")}).status_code == 415
    assert client.post("/documents", files={"file": ("empty.txt", b"")}).status_code == 400
    assert client.post("/documents", files={"file": ("scan.png", (ROOT / "samples/claim_scan.png").read_bytes())}).status_code == 415


def test_size_limit_is_enforced(tmp_path):
    settings = Settings(_env_file=None, database_path=tmp_path / "small.db", max_upload_bytes=8)
    with TestClient(create_app(settings)) as client:
        response = client.post("/documents", headers={"X-API-Key": "local-demo-key"}, files={"file": ("sample.txt", b"x" * 9)})
        assert response.status_code == 413


def test_invalid_correction_does_not_update_record(client):
    record = upload_sample(client).json()
    response = client.post(f"/documents/{record['id']}/review", json={
        "expected_version": 1, "decision": "accept", "reviewer": "tester", "corrections": {"billed_amount": "NaN"},
    })
    assert response.status_code == 422
    assert client.get(f"/documents/{record['id']}").json()["effective_fields"]["billed_amount"] == "250.00"


def test_unknown_document_can_be_verified_with_type_and_fields(client):
    record = client.post("/documents", files={"file": ("unknown.txt", b"An unfamiliar fictional form.")}).json()
    response = client.post(f"/documents/{record['id']}/review", json={
        "expected_version": 1, "decision": "accept", "reviewer": "tester", "document_type": "correspondence",
        "corrections": {"member_id": "DEMO-X", "subject": "Verified fictional subject"},
    })
    assert response.status_code == 200
    assert response.json()["extraction"]["document_type"] == "unknown"
    assert response.json()["effective_document_type"] == "correspondence"


def test_healthy_high_confidence_custom_prediction_can_auto_accept(tmp_path):
    class CustomFixture:
        def extract(self, content, file_kind):
            return Extraction(document_type="claim", provider="azure_custom", classification_confidence=0.99,
                fields={name: ExtractedField(value=value, confidence=0.99) for name, value in {
                    "member_id": "DEMO-X", "provider_npi": "1234567893", "service_date": "2025-01-01", "billed_amount": "123.00",
                }.items()})
    settings = Settings(_env_file=None, database_path=tmp_path / "custom.db")
    with TestClient(create_app(settings, CustomFixture())) as client:
        client.headers["X-API-Key"] = "local-demo-key"
        assert upload_sample(client).json()["status"] == "accepted"


def test_public_ui_and_no_store_headers(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Healthcare IDP" in response.text
    assert response.headers["cache-control"] == "no-store"


def test_new_pipeline_config_creates_separate_ingestion_identity():
    a, b = Settings(_env_file=None), Settings(_env_file=None, field_threshold=0.95)
    assert a.pipeline_fingerprint() != b.pipeline_fingerprint()
