# Security Policy — Invoice Intelligence AI

## Scope & Disclaimer

**Invoice Intelligence AI** is an **educational simulation** built with fictional vendors, fictional purchase orders, and synthetic invoice documents. It **never** connects to financial accounts, initiates real payments, or processes live enterprise ERP data. It makes **no** claim of enterprise security certification (e.g., SOC 2, ISO 27001, PCI-DSS) or regulatory compliance.

## Implemented Defensive Controls

1. **File Ingestion Hardening**
   - Magic-byte file signature verification (`%PDF-`, PNG, JPEG) rather than trusting file extensions.
   - Configurable maximum file size (`MAX_FILE_SIZE_MB=15`) and PDF page limit (`MAX_PAGES=10`).
   - Safe UUID filenames on disk and strict canonical path verification (`safe_resolve_under`) to block path traversal.
2. **Untrusted Document Data & Prompt-Injection Defense**
   - All document text is wrapped inside `<UNTRUSTED_INVOICE_TEXT>` boundaries with explicit system instructions forbidding execution of embedded commands.
   - A deterministic signal scanner flags instruction-like directives (`PROMPT_INJECTION_DETECTED`, `HIGH` severity).
   - The language model has **zero** write, approval, payment, or PO-mutation tools; deterministic Python `Decimal` rules and explicit human review cannot be bypassed by document content.
3. **Privacy & Cloud Opt-In Controls**
   - Default operation is 100% local (`deterministic` baseline or local `ollama`).
   - Google Gemini cloud inference requires **both** `ENABLE_CLOUD_PROVIDERS=true` and `GEMINI_API_KEY` plus explicit per-request provider selection.
4. **API & Output Protections**
   - Per-IP sliding-window rate limiting (`InMemoryRateLimitMiddleware`).
   - Structured JSON logging with automatic redaction of keys/secrets and truncation of document text.
   - Safe CSV exports neutralizing spreadsheet formula injection (`=`, `+`, `-`, `@`, `\t`, `\r` prefixed with `'`).
   - Idempotent document processing support via `X-Idempotency-Key` and transactional SQLAlchemy persistence.

## Local access boundary

Development, testing and Docker demos grant administrator access when `INVOICE_USERS` is absent. Use only synthetic data on loopback. For the [simulated pilot](docs/customer-delivery.md) set `APP_ENV=pilot` and supply the account map. HTTP Basic accounts share read access to every invoice and export. Operators handle intake, reviewers correct, approve and stage, viewers only read and administrators have all privileges. The startup probe at `/api/v1/ready` is public. Basic credentials need TLS beyond loopback.

Queued file bytes remain in the database until a job finishes. Processed files and audit entries persist separately. Run one API worker per workspace. Restart recovery requeues running jobs and reuses their document idempotency keys.

## Known Limitations & Production Requirements

If evolving this prototype into a production service, additional controls would be required:
- Managed identity, session revocation and least-privilege access to individual records.
- Multi-tenant database isolation, encryption at rest (KMS), and TLS termination.
- External malware/AV scanning of uploaded PDFs and sandboxed PDF/OCR worker containers.
- Distributed rate limiting and isolated workers with leases, bounded queue capacity and monitoring.
- Immutable append-only audit log storage (WORM / S3 Object Lock).

## Reporting Issues

Please report security issues privately or open a GitHub issue describing the vulnerability without including real credentials or private data.
