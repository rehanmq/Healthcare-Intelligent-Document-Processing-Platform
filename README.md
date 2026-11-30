# Healthcare Intelligent Document Processing Platform

**Azure AI Document Intelligence · Python · FastAPI · Human review**

A portfolio implementation of a healthcare document intake workflow: upload a fictional document, identify its type, extract fields, validate the results, review exceptions, and export accepted data as structured JSON.

Built around claims forms, member enrollment forms, and provider correspondence. Includes a small labeled sample dataset and a simulated legacy-output reconciliation exercise.

## Run locally

Requires Python 3.11 or 3.12. Run these commands from this repository's root folder.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
cp .env.example .env
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000**. The local demo key is `local-demo-key`. Upload `samples/claim_01.pdf`, inspect the fields, confirm verification, and select **Accept verified data**. Then select **View JSON export**.

For the exception path, upload `samples/claim_missing_amount.pdf`. Acceptance fails until the missing amount is entered. Use a fictional amount such as `90.00`, verify the original sample, and accept.

For Windows PowerShell, activate with `.venv\Scripts\Activate.ps1` and copy the configuration with `Copy-Item .env.example .env`. Use `python` in place of `python3` where appropriate.

Detailed walkthrough: [START_HERE.md](START_HERE.md).

## Processing modes

| Mode | Document reading | Classification and extraction | Review behavior |
|---|---|---|---|
| `demo` — default | Embedded PDF text / UTF-8 text, locally | Header/label rules for the included sample templates | Always requires human review, confidence is `null` |
| `azure_layout` | Real Azure `prebuilt-layout` OCR | Header/label rules applied to Azure OCR output | Always requires human review, OCR word confidence is not represented as field confidence |
| `azure_custom` | Azure custom models | Trained Azure classifier followed by a class-specific extraction model | Confidence thresholds plus business validation determine routing |

**Azure integration status:** SDK adapters and mocked SDK contract tests are included. No live Azure request or deployment was performed during preparation of this repository. The custom mode requires your own trained classifier and extraction models. [Connect Azure](docs/azure-setup.md).

## What is implemented

- File upload with signature, size, encryption, and PDF page-count checks.
- Three document classes and explicit required-field schemas.
- Missing-field, date, NPI-format, and positive monetary-value checks.
- Configurable classification and field-confidence thresholds.
- A human-review screen with source text, editable fields, accept/reject actions, and JSON/audit views.
- Version checks so concurrent reviews cannot overwrite an earlier decision.
- Immutable original extraction alongside the reviewed effective values.
- Duplicate detection for the same content and pipeline configuration.
- SQLite persistence for document records and audit metadata. Raw uploaded files are not retained by this application.
- Shared API-key authentication on document, review, export, and audit endpoints.
- Evaluation and legacy/target reconciliation scripts.
- Unit/integration tests and a GitHub Actions workflow.

## Architecture

```mermaid
flowchart TD
    A["Upload API"] --> B["Validate file"]
    B --> C{"Configured provider"}
    C --> D["Local text baseline"]
    C --> E["Azure layout OCR + rules"]
    C --> F["Azure classifier + extraction models"]
    D --> G["Business validation and confidence checks"]
    E --> G
    F --> G
    G --> H{"Review required?"}
    H -->|Yes| I["Human review and correction"]
    H -->|No| J["Accepted record"]
    I -->|Verified| J
    I -->|Rejected| K["Rejected record"]
    J --> L["JSON export"]
```

SQLite stores records and review history. For a production-oriented Azure architecture and the boundary between implemented and planned work, see [architecture.md](docs/architecture.md).

## Local Testing with a Fictional Healthcare Claim PDF

<img width="1920" height="1080" alt="Screenshot 2026-11-30 at 12 37 16 AM" src="https://github.com/user-attachments/assets/b3d94d85-fcca-4261-80c5-59e62abe8cf4" />


## API

Interactive documentation: **http://127.0.0.1:8000/docs**. Select **Authorize** and enter the configured API key.

| Method | Route | Purpose |
|---|---|---|
| GET | `/health` | Provider and service status |
| POST | `/documents` | Upload and process one document |
| GET | `/documents?status=needs_review` | Review queue |
| GET | `/documents/{id}` | Original extraction and effective reviewed values |
| POST | `/documents/{id}/review` | Accept/correct or reject with an expected record version |
| GET | `/documents/{id}/export` | Structured JSON for accepted records only |
| GET | `/documents/{id}/audit` | Processing/review metadata |

Upload example:

```bash
curl -X POST http://127.0.0.1:8000/documents \
  -H 'X-API-Key: local-demo-key' \
  -F 'file=@samples/claim_01.pdf'
```

Review body (replace the document ID in your request URL):

```json
{
  "expected_version": 1,
  "decision": "accept",
  "reviewer": "demo-reviewer",
  "corrections": {"billed_amount": "275.00"}
}
```

An `accept` request attests that the reviewer verified the document type and every required field. Business-validation failures still block acceptance. Original machine outputs remain unchanged. Reviewer IDs are self-declared labels in this local shared-key demo, not verified identities.

## Tests and evaluation

```bash
python -m pytest
python -m scripts.evaluate --provider demo --output reports/demo-evaluation.json
python -m scripts.reconcile \
  --baseline samples/legacy_baseline.json \
  --target reports/demo-evaluation-predictions.json \
  --output reports/reconciliation.json
```

The seven-document dataset is intentionally small and template-driven. Local metrics verify the demonstration workflow, they do not measure image OCR quality or establish healthcare production accuracy. Demo review rate is 100% because rule outputs carry no calibrated model confidence. Metrics use original extraction before human corrections. Failed documents are counted rather than excluded.

Preparation checks: **38 automated tests passed**, along with a running-server HTTP smoke check. Browser rendering, live Azure, and Docker/cloud deployment remain unverified. See the [verification record](docs/verification.md).

`samples/legacy_baseline.json` is a **simulated legacy export** containing one intentional amount mismatch in `claim_02`. It is not an Appian export. Reconciliation should report one mismatched document. Resolve differences against the labeled source, since agreement with a legacy system does not establish correctness.

## Repository map

| Path | Responsibility |
|---|---|
| `app/main.py` | HTTP endpoints, upload checks, review/export rules |
| `app/extraction.py` | Local baseline, Azure OCR, and custom-model adapters |
| `app/validation.py` | Business rules and confidence-based routing |
| `app/repository.py` | SQLite records, deduplication, optimistic concurrency, audit |
| `app/models.py` | Extraction, review, and document schemas |
| `app/config.py` | Environment configuration and pipeline identity |
| `app/static/` | Browser-based reviewer interface |
| `scripts/` | Sample generation, evaluation, and reconciliation |
| `samples/` | Fictional documents, expected labels, simulated legacy output |
| `tests/` | API workflow, business validation, Azure adapter, and reporting checks |
| `docs/` | Azure setup, architecture, and security boundaries |

## Docker

```bash
docker build -t healthcare-idp .
docker run --rm -p 127.0.0.1:8000:8000 --env-file .env healthcare-idp
```

The container can run the application, cloud deployment has not been verified. Container-local records disappear when the container is removed. Configure durable storage before relying on persistence outside local development.

## Data and security boundaries

This project uses fictional data and does not establish HIPAA compliance. Do not upload real patient records. Credentials belong in your local `.env` or an appropriate secret store, `.env`, runtime records, and reports are ignored by Git. Raw OCR/SDK responses and document field values are not written by application logging. Review records contain extracted content and source text and still require protection.

The default key is for a local, single-user demonstration. This repository does not implement per-user authorization, managed retention/deletion, encrypted application storage, a durable job queue, or a compliance program. See [security.md](docs/security.md).

## Extensions

Azure Blob Storage, Service Bus, Functions, Key Vault, Azure Monitor integration, IaC, verified user identities, and LLM-based exception summaries are future extensions. They are not part of the implemented runtime. No claim approval or coverage decision is made by this application.

## References

- [Microsoft: Document Intelligence Python SDK](https://learn.microsoft.com/en-us/python/api/overview/azure/ai-documentintelligence-readme?view=azure-python)
- [Microsoft: Custom classification models](https://learn.microsoft.com/en-us/azure/ai-services/document-intelligence/train/custom-classifier?view=doc-intel-4.0.0)
- [Microsoft: Custom extraction models](https://learn.microsoft.com/en-us/azure/ai-services/document-intelligence/train/custom-model?view=doc-intel-4.0.0)
- [Microsoft: Confidence and accuracy](https://learn.microsoft.com/en-us/azure/ai-services/document-intelligence/concept/accuracy-confidence?view=doc-intel-4.0)
- [FastAPI: File uploads](https://fastapi.tiangolo.com/tutorial/request-files/)
- [FastAPI: Testing](https://fastapi.tiangolo.com/tutorial/testing/)
