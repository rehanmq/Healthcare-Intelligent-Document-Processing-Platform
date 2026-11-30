# Data handling and portfolio boundaries

This is a fictional-data portfolio application. Do not submit real patient records or claim HIPAA compliance from this repository.

Implemented application controls:

- Authentication using a shared `X-API-Key` on all document-data routes.
- Environment-based secrets; `.env` excluded from Git and Docker context.
- Basic file signatures, bounded file reads, encrypted-PDF rejection, and a page-count limit.
- Server-generated record IDs; uploaded filenames are not used as storage paths.
- No persistent original file uploads. Extracted fields and source text are retained in the local database.
- Original extraction retained separately from reviewer corrections.
- Audit metadata stores actor labels, actions, version, timestamps, and changed field names. It excludes field values.
- Fixed cloud error responses and metadata-only application logs.
- No browser local-storage token persistence, no third-party UI scripts, no permissive CORS configuration.
- No-store response headers and HTML injection avoidance through `textContent`/input values.

Limitations:

- The published default key is only suitable for a loopback-bound local demo. A shared key does not provide identity verification, roles, or document-level access control.
- The reviewer ID is self-declared, not an authenticated human identity.
- SQLite contents are not application-encrypted. Cloud service retention is separate from the application discarding local upload bytes.
- Runtime database, API responses, evaluation predictions, and source previews contain document content. They still require protection.
- Multipart parsing happens before the route's bounded read. An internet-facing service needs request limits at the ingress, rate limits, malware scanning, resource controls, and abuse handling.
- Retention/deletion policies, access reviews, tenant separation, compliance assessment, agreements, incident response, and restore testing are outside the implemented scope.
- No clinical, coverage, or claims-adjudication decision is made by the application.

Before any use with regulated data, the organization would need its own security, privacy, legal, and operational review. This document describes software scope; it does not provide a compliance determination.
