# Verification record

Prepared on November 29, 2026 (America/Chicago).

| Check | Result |
|---|---|
| Python automated tests | 38 passed on Python 3.12 |
| Covered workflows | Upload/authentication, confidence routing, required-field validation, correction, acceptance/rejection, blocked export, concurrent review, deduplication, immutable original extraction |
| Azure adapter checks | Mocked SDK contract tests using `azure-ai-documentintelligence` 1.0.2 model objects; no live cloud requests |
| Local evaluation | All seven fictional PDF samples processed; 28 populated labeled fields compared; demo routing sends all documents to review |
| Reconciliation | One expected amount mismatch detected in `claim_02`; six documents matched |
| Running HTTP server | Upload, missing-field rejection, correction/acceptance, accepted JSON export, UI assets, Swagger, and OpenAPI returned expected responses |
| JavaScript | `node --check app/static/app.js` passed |
| Python source compilation | Passed |
| Installed dependency consistency | `pip check` passed in the test environment |
| Browser visual/end-to-end check | Not completed: browser binary unavailable and browser download blocked in the preparation environment |
| Live Azure OCR/custom models | Not tested; user resource, credentials, and custom model training required |
| Docker image build/cloud deployment | Not tested |
| Python 3.11 | Included in the GitHub Actions matrix; not executed in the preparation environment |

The seven clean templates are workflow fixtures, not evidence of production OCR accuracy. Latency depends on environment and provider. Re-run the evaluation script on a separately labeled set before adding accuracy or latency results to a resume.

The test run emitted dependency deprecation warnings for pytest plugin/HTTPX TestClient compatibility; there were no failed tests.
