# Design and scope

## Current implementation

The FastAPI process handles one synchronous upload request through file inspection, provider extraction, validation, and persistence. The Azure SDK performs polling for its analysis operation. SDK work runs in a threadpool so it does not block FastAPI's event loop. A request can still take a long time; this is not a durable background-job system.

The browser consumes the same authenticated REST endpoints as any downstream client. The review screen shows extracted source text rather than a pixel-aligned PDF viewer. Reviewers should inspect the original sample file when checking visual content.

Machine extraction is immutable. A document also stores effective fields, effective type, routing issues, a status, and a record version. A human acceptance/rejection uses the version last read. A conditional SQL update ensures that only one concurrent reviewer can finish that version. Processing/review metadata is committed in the same database transaction as the corresponding state change.

Deduplication uses the file-content hash and a pipeline-configuration fingerprint. Re-uploading the same content under the same configuration returns the existing record, including any review. Changing provider/model IDs/thresholds creates a new identity. Two simultaneous first uploads can both incur extraction costs before database insertion; the unique key prevents duplicate stored records. A future queue/claiming mechanism would address duplicate compute.

The pipeline fingerprint includes resource endpoint, selected provider/model identifiers, thresholds, and code/schema version. Increase the pipeline version when changing extraction or validation semantics. This SQLite demonstration does not ship a schema migration framework.

## Validation and routing

Document types have different required fields. Business validation checks presence, ISO dates, positive monetary values, and NPI digit format. NPI registry lookup, payer eligibility, coding rules, coverage, and adjudication are outside scope.

The local parser and Azure-layout-plus-rules mode have no semantic field confidence. Both require review. Custom-model confidence is preserved for class and fields. Unknown/missing/low-confidence results and warnings require review. An accepted human review attests verification and bypasses confidence uncertainty, while content validation remains mandatory.

Only accepted documents can be exported. Rejected documents remain in local history and cannot be exported. There is no downstream network delivery or automated claim approval.

## Migration exercise

The reconciliation CLI joins baseline and target exports by stable `case_id`. It detects missing documents, differing classes, and differing fields. It normalizes conventional monetary representation. Duplicate identifiers fail explicitly. It does not ignore unmatched documents.

The sample baseline is synthetic and contains one known error. A real Appian migration would additionally require workflow discovery with SMEs, mapping legacy process states and exception paths, contract compatibility, shadow processing, signed-off reconciliation gates, phased traffic cutover, and a rollback mechanism. None of those organizational activities is claimed by the sample.

## Production-oriented extension plan

| Concern | Current | Possible next implementation |
|---|---|---|
| Processing | Request/response plus SDK polling | Intake returns a job ID; Service Bus queue and retry/dead-letter handling |
| Documents | Original files discarded after request | Private Blob Storage with controlled retention |
| State | Local SQLite | Managed transactional database with migrations and backup policy |
| Review access | Shared key, self-declared reviewer ID | Entra ID and per-document role authorization |
| Secrets | Local environment / optional Azure credential chain | Managed identity and Key Vault as appropriate |
| Monitoring | Structured metadata logs, health endpoint, per-record processing time | Azure Monitor telemetry, alerting, dashboards |
| LLM use | None | Grounded exception summaries with explicit source references and evaluation |
| Deployment | Local server and Dockerfile | Validated cloud deployment with IaC and a release pipeline |

These are planned changes, not capabilities demonstrated by the current repository.
