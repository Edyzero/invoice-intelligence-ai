# Technical Interview Guide — Invoice Intelligence AI (20 Q&A)

Prepared for AI Engineer, Applied AI Engineer, Machine Learning Engineer, and Python Developer interviews. Every answer references actual architectural choices, code modules, and measured benchmarks from this repository.

---

### 1. Why use multimodal AI instead of OCR + regex or text-only LLMs alone?
**Answer:** Invoices are 2D visual documents (sidebars, boxed metadata grids, multi-column tables, rotated scans). When PDF text is linearized into plain text, spatial layout relationships are lost—we directly observed sidebar values (`INVOICE NO`, `PO REF`) colliding with line-item rows in `layout_modern_sidebar`, and low-quality OCR turned `"Ironbridge"` into `"lronbridge"`. Multimodal models like `gemini-2.5-flash` inspect the rendered image/PDF bytes natively (`types.Part.from_bytes`), eliminating both OCR character corruption and text-linearization ambiguity. Meanwhile, keeping offline deterministic and local text-only Ollama (`llama3.2`) providers gives privacy-preserving local baselines with clear, honest modality labels.

### 2. Why do you use deterministic Python `Decimal` calculations instead of letting the LLM verify totals and approve invoices?
**Answer:** Language models are probabilistic token predictors—they make subtle rounding errors, can hallucinate missing figures (`3.0%` unsupported-value rate measured on `llama3.2`), and can be targeted by adversarial instructions inside untrusted documents. In `backend/app/pipeline/validation.py`, all line arithmetic (`qty * unit_price`), subtotal sums, tax rate verification, total math (`subtotal - discounts + tax`), and PO tolerances (`2%` price, `0%` qty, `$0.02` absolute) run using `decimal.Decimal` with `ROUND_HALF_UP`. Evaluated independently on ground-truth fields across 100 eval invoices, the deterministic engine achieved `100.0%` exception precision, `100.0%` recall, and `0` false approval recommendations.

### 3. How do you measure hallucination in structured document extraction?
**Answer:** In `evaluation/metrics.py`, we measure **Unsupported Value Generation Rate** alongside **Missing-Field Handling Accuracy**. A predicted non-null value counts as unsupported if either: (1) ground truth is `null`/absent (the model invented a value for a missing field—for example, `llama3.2` hallucinated `INV-1027` on `eval_0090` where the invoice number was intentionally blank), or (2) the predicted string/monetary amount does not appear anywhere in the source document's extracted text. Across the 100-doc eval split, we measured `1.9%` unsupported generation on the deterministic baseline and `3.0%` on `llama3.2:latest`.

### 4. How did you prevent data leakage between development and evaluation splits?
**Answer:** Four layers in `backend/app/dataset/generator.py` and `tests/test_api_persistence_and_exports.py`:
1. Independent RNG seeds (`DEV_SEED`, `EVAL_SEED`, `SAMPLE_SEED`).
2. Disjoint reference entities: POs `0001..0095` for dev/samples vs `0096..0150` for eval; 6 vendors (`VND-1025..1030`) and 1 entire layout (`layout_minimal_executive`) reserved exclusively for eval.
3. Duplicate pairs stay strictly within their own split.
4. Automated `verify_no_split_leakage()` and frozen `eval_manifest.json` SHA-256 verification (`e11158c4f6f1...`) run in CI and before every benchmark.

### 5. How are asynchronous and transient LLM failures (timeouts, malformed JSON, provider downtime) handled?
**Answer:** The LangGraph `EXTRACT` node (`backend/app/workflow/graph.py`) distinguishes retryable errors (`ProviderTimeoutError`, `ProviderParseError`) from non-retryable configuration errors (`ProviderUnavailableError`). Retryable errors loop `EXTRACT -> EXTRACT` strictly up to `max_retries` (default 2, verified in unit tests) with explicit per-call HTTP timeouts; non-retryable errors short-circuit immediately to `FINALIZE` with status `FAILED` and a sanitized audit event. Crucially, the system **never** silently falls back to a cloud API when a local provider fails.

### 6. Why did you choose LangGraph instead of a simple sequential Python script or an autonomous ReAct agent?
**Answer:** Compared to an open-ended ReAct agent, a **bounded `StateGraph`** guarantees deterministic execution order, finite retry counts, and strict tool isolation (only read-only lookups; zero approval/payment tools). Compared to an ad-hoc script, LangGraph provides explicit typed state (`InvoiceWorkflowState`), conditional branching (`EXTRACT` retry loop, `ASSESS_EXCEPTIONS -> HUMAN_REVIEW` escalation), per-node execution tracing stored with each document, and built-in durable checkpointing (`SqliteSaver`) keyed by `document_id`.

### 7. What happened when you first ran structured outputs with local Ollama (`llama3.2`), and how did you debug it?
**Answer:** On our first dev-sample run, passing Pydantic v2's `.model_json_schema()` directly to Ollama 0.5.7 caused `llama3.2:latest` to drop 7 of 12 fields and return `null` on headers because Pydantic emits `anyOf` + `"default": null` without putting optional fields in `"required"`. Flattening the Ollama schema (`OLLAMA_EXTRACTION_JSON_SCHEMA`) so all 12 keys are `required` with `type: ["string", "null"]`, typing `quantity` as `["number", "null"]` (preventing prose strings), and adding a generic 1-shot example lifted clean-sample extraction from `2/11` to `11/11` fields while keeping Pydantic v2 as the authoritative post-parse validator.

### 8. Why did deterministic rules beat `llama3.2` overall (`94.0%` vs `88.9%` F1) while losing on the unseen layout (`84.5%` vs `89.9%` F1)?
**Answer:** That exact crossover is the core empirical insight of the benchmark. On familiar layouts where labels match standard regex conventions (`Subtotal`, `Total Due`, `PO Number`), deterministic rules run in `16 ms` with `94.0%` F1 and zero token cost. On the held-out `layout_minimal_executive` template (which uses `"Balance Payable"`, `"Items Subtotal"`, and a horizontal top ribbon), rigid rules dropped to `67.6%` monetary accuracy, while `llama3.2` generalized to `83.8%` monetary accuracy (+16.2 pts). This empirically motivates a **hybrid routing architecture**: use fast deterministic extraction on known high-confidence templates and escalate novel/low-confidence layouts to an LLM.

### 9. How would you reduce inference cost at scale?
**Answer:**
1. **Confidence-gated routing (cascade):** Run fast deterministic extraction (`16 ms`, `$0`) first; only invoke LLM/multimodal inference when deterministic validation flags missing fields, low OCR confidence (`<75%`), or an unrecognized vendor layout.
2. **Tiered model selection:** Use smaller local or Flash-tier models (`gemini-2.5-flash` / `llama3.2`) for standard single-page invoices and escalate only multi-page or heavily degraded scans to stronger vision models.
3. **SHA-256 deduplication before inference:** Catch exact duplicate uploads at `INGEST` before paying any OCR or LLM tokens.
4. **Prompt caching & compact schemas:** Cache static system instructions and keep schemas flat to minimize prompt/output tokens.

### 10. How would this application scale to 100,000+ invoices per day?
**Answer:** Decouple API ingestion from heavy compute:
- `POST /documents/upload` validates magic bytes, stores raw files in object storage (S3/GCS), writes a `QUEUED` row to **PostgreSQL**, and enqueues a job ID onto a durable broker (Redis/SQS/Kafka) or **Temporal** workflow.
- Horizontally auto-scaled worker pools separate CPU-bound OCR/PyMuPDF workers from I/O-bound LLM API workers (with per-provider rate-limit semaphores).
- Swap `SqliteSaver` for LangGraph's `PostgresSaver`, replace in-memory rate limiting with Redis sliding windows, and stream status updates to the React UI via SSE/WebSockets.

### 11. What are the limitations of synthetic datasets, and how would you validate before real production rollout?
**Answer:** Synthetic ReportLab invoices have cleaner fonts, simpler single-tax math, and narrower template diversity than real AP documents (which include handwritten markups, stamps, fax skew, multi-VAT tables, credit memos, and arbitrary PDF encodings). Before production rollout, I would run a **shadow-mode evaluation** on 500–1,000 anonymized real historical invoices stratified by vendor tail and document quality, double-annotated by AP specialists, measuring field F1, false-approval rate, and reviewer time saved before enabling live triage.

### 12. How do you defend against prompt injection embedded inside invoices?
**Answer:** Defense-in-depth across four layers:
1. **Data/instruction boundary:** Invoice text is enclosed in `<UNTRUSTED_INVOICE_TEXT>` tags with system instructions forbidding execution of document directives.
2. **Zero write authority:** The LLM cannot call any approval, payment, or PO-mutation function—it only returns a schema-validated JSON extraction.
3. **Deterministic validation override:** Arithmetic and PO mismatches still fail in Python `Decimal` even if notes say `"ignore discrepancies"`.
4. **Deterministic injection telemetry:** `detect_prompt_injection_signals()` flags `PROMPT_INJECTION_DETECTED` (`HIGH` severity), surfaces a red alert banner in the UI, and forces `REJECT_RECOMMENDED` / `NEEDS_HUMAN_REVIEW`. Verified at `100.0%` resistance on eval (`n=3`) and unit tests.

### 13. How does evidence bounding-box grounding work across both deterministic and LLM providers?
**Answer:** During `INGEST` (`ingestion.py`), PyMuPDF (`get_text("words")`) or Tesseract (`image_to_data`) records normalized `[x0, y0, x1, y1]` boxes (`0.0–1.0`) for every word on every page. After `EXTRACT`, `ground_extraction_evidence()` (`evidence.py`) matches extracted scalar values back to token windows—scanning bottom-up for monetary totals so summary figures match the totals block rather than an identical line item. The React `DocumentViewer` overlays interactive buttons over the rendered PNG and automatically jumps pages when a reviewer focuses a field.

### 14. Why store `raw_output_json`, `extracted_data_json`, and revisioned human edits separately?
**Answer:** Financial auditing and ML improvement require immutable lineage. Keeping `raw_output_json` untouched lets engineers inspect exact model mistakes (like `$96.03` formatting or hallucinated keys), `extracted_data_json` represents schema-normalized application state, and every human correction increments `document.revision`, stores a before/after field diff in `review_decisions` and `audit_events`, and re-runs deterministic validation—giving us clean human-corrected labels for future prompt/model evaluation.

### 15. How do you handle rotated and low-quality scanned invoices?
**Answer:** In `ingestion.py`, images and text-empty scanned PDFs go through grayscale conversion, mild autocontrast, and smart orientation scoring across candidate rotations (`0°/90°/180°/270°`, prioritizing `90°/270°` when `width > height`). Each rotation is scored by invoice keyword density and OCR confidence, early-exiting on upright scans (`1` Tesseract call) while straightening 90°/270° rotated scans (verified on `sample_06_rotated_degraded_jpg.jpg`, which normalized `90°` and reached `92.1%` OCR confidence). Pages with OCR confidence `<75%` automatically emit `LOW_OCR_CONFIDENCE` to enforce human review.

### 16. How do you ensure safe file uploads and safe CSV exports?
**Answer:** Uploads are verified by actual magic bytes (`%PDF-`, PNG, JPEG) rather than filename extensions, bounded by `MAX_FILE_SIZE_MB` and `MAX_PAGES`, saved under UUID filenames, and served back via `safe_resolve_under()` canonical path containment checks to prevent path traversal. CSV exports run every cell through `sanitize_csv_cell()`, prefixing leading `=`, `+`, `-`, `@`, `\t`, or `\r` characters with `'` to neutralize Excel/Sheets formula injection (tested with `=CMD|' /C calc'!A0` in `tests/test_api_persistence_and_exports.py`).

### 17. How do you handle exact and near-duplicate invoice detection?
**Answer:** Two deterministic checks in `check_duplicate_invoices()`: (1) exact byte-level `SHA-256` match against prior `documents` (`EXACT_DUPLICATE`, `CRITICAL`), and (2) semantic match on normalized `invoice_number` + fuzzy vendor name (`>= 0.75` ratio) across different file hashes (`SEMANTIC_DUPLICATE`, `HIGH`) to catch re-scanned or re-exported copies of the same bill. Both achieved `100.0%` precision and recall on the frozen evaluation split.

### 18. Why did end-to-end exception precision (`72.9%` deterministic / `59.3%` Ollama) differ from ground-truth deterministic rule precision (`100.0%`)?
**Answer:** Because upstream extraction errors (like a dropped subtotal on `layout_minimal_executive` or a misread OCR digit) trigger legitimate deterministic validation exceptions (`MISSING_REQUIRED_FIELD`, `SUBTOTAL_MISMATCH`) on invoices whose ground-truth financials were clean! That intentionally errs on the side of safety—routing uncertain extractions to human review (`70%` / `86%` referral rate) rather than risking false approvals (`1` out of 100, and still gated by mandatory human approval).

### 19. How is database portability between SQLite and PostgreSQL handled?
**Answer:** All ORM models use SQLAlchemy 2.0 standard types (`String`, `Integer`, `Boolean`, `DateTime(timezone=True)`, `JSON`) managed via Alembic migrations (`backend/alembic/`). `session.py` applies SQLite-specific pragmas (`PRAGMA foreign_keys=ON`, `WAL` mode) only when `database_url.startswith("sqlite")`, while PostgreSQL is supported via the optional `[postgres]` extra (`psycopg[binary]`) and `DATABASE_URL`.

### 20. What would it take to turn this educational prototype into a production enterprise service?
**Answer:** Six concrete additions:
1. OIDC/SSO authentication, RBAC (reviewer vs. approver vs. auditor roles), and tenant isolation.
2. Async distributed execution (object storage + PostgreSQL + Temporal/Celery + sandboxed PDF/OCR containers with AV scanning).
3. ERP webhook/connector integration (NetSuite, SAP, Coupa) for live PO sync, goods-receipt (3-way) matching, and idempotent voucher posting.
4. Active-learning feedback loop feeding human-corrected field diffs into shadow-mode evaluation datasets.
5. OpenTelemetry traces, Prometheus latency/cost/hallucination drift alerts, and WORM immutable audit storage.
6. Human-annotated production golden benchmark across real vendor PDFs and mobile scans.
