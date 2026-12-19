# System Architecture — Invoice Intelligence AI

## 1. High-Level System Overview

Invoice Intelligence AI separates **probabilistic document extraction** from **deterministic financial validation** and **explicit human decision-making**.

```mermaid
flowchart LR
    U["User / Operations Analyst"] --> FE["React + TypeScript Dashboard (Vite / Tailwind / Recharts)"]
    FE -->|"REST API (/api/v1)"| API["FastAPI Backend (Rate Limit, Validation, Exports)"]
    API --> SVC["Document Service (ACID Transactions & Revisions)"]
    SVC --> WF["Bounded 8-Node LangGraph Workflow (SqliteSaver Checkpoints)"]

    WF --> ING["Stage 1: Ingestion & OCR (PyMuPDF + Tesseract + Rotation Fix)"]
    WF --> PROV["Stage 2: Extraction Provider Interface"]
    PROV --> P1["Deterministic OCR + Rules (Offline)"]
    PROV --> P2["Local Ollama llama3.2 (Text-Only Local)"]
    PROV --> P3["Google Gemini 2.5 Flash (Opt-In Multimodal Cloud)"]
    WF --> VAL["Stage 3: Deterministic Python Decimal Validator & PO Matcher"]
    WF --> TOOLS["Approved Read-Only Lookup Tools"]

    SVC --> DB[("SQLite / PostgreSQL (SQLAlchemy 2 + Alembic)")]
    TOOLS --> DB
    ING --> FS[("Local Storage (UUID Uploads & Page PNGs)")]
```

## 2. Bounded 8-Node LangGraph Workflow

Every invoice executes through an explicit typed `StateGraph` (`InvoiceWorkflowState`) persisted via `SqliteSaver` keyed by `document_id`:

```mermaid
flowchart TD
    START(("START")) --> INGEST["1. INGEST<br/>Magic bytes, limits, SHA-256,<br/>orientation fix, PDF text / OCR"]
    INGEST -->|"Invalid file / limit error"| FINALIZE
    INGEST -->|"OK"| EXTRACT["2. EXTRACT<br/>Schema-constrained provider call<br/>+ evidence bbox grounding"]
    EXTRACT -->|"Transient timeout / invalid JSON<br/>(attempts <= max_retries)"| EXTRACT
    EXTRACT -->|"Retries exhausted / unavailable"| FINALIZE
    EXTRACT -->|"Valid schema"| VALIDATE["3. VALIDATE<br/>Decimal arithmetic, tax, currency,<br/>dates, vendor, injection signals"]
    VALIDATE --> MATCH_PO["4. MATCH_PURCHASE_ORDER<br/>Read-only PO lookup, line matching,<br/>qty & price tolerances"]
    MATCH_PO --> CHECK_DUP["5. CHECK_DUPLICATES<br/>Exact SHA-256 + semantic<br/>vendor/invoice # check"]
    CHECK_DUP --> ASSESS["6. ASSESS_EXCEPTIONS<br/>Severity rollup & routing policy"]
    ASSESS -->|"Exceptions / low OCR /<br/>duplicates / injection"| HUMAN["7. HUMAN_REVIEW<br/>Status: NEEDS_HUMAN_REVIEW"]
    ASSESS -->|"Zero exceptions"| FINALIZE["8. FINALIZE<br/>Status: READY_FOR_APPROVAL<br/>(Never auto-approved)"]
    HUMAN --> FINALIZE
    FINALIZE --> END_NODE(("END"))
```

### Key Safety Invariants
1. **No Autonomous Approval:** Even zero-exception invoices terminate at `READY_FOR_APPROVAL`. Only an explicit human `POST /api/v1/documents/{id}/review` action can mark a simulated invoice `APPROVED` or `REJECTED`.
2. **Read-Only Tool Boundary:** The workflow exposes only read-only lookup tools (`lookup_purchase_order`, `lookup_vendor`, `search_prior_invoices`). No tool can alter POs, bypass exceptions, or execute payments.
3. **Raw vs. Validated Data Separation:** Every `Extraction` row stores `raw_output_json` verbatim alongside schema-validated `extracted_data_json` and page-grounded `evidence_json`. Human edits create a new numbered `revision` without overwriting prior revisions.

## 3. Data Model

- `vendors`: 30 fictional suppliers with normalized names, default currencies, expected tax rates, and synthetic tax IDs.
- `purchase_orders`: 150 fictional purchase orders with itemized quantities, unit prices, and totals.
- `documents`: Top-level document metadata, SHA-256 hash, status, active provider/model, latency, token counts, revision number, and LangGraph execution trace.
- `document_pages`: Rendered page PNG paths, dimensions, applied rotation degrees, OCR usage/confidence, raw text, and normalized word bounding boxes.
- `extractions`: Revisioned raw provider outputs, validated `ExtractedInvoiceSchema` JSON, and grounded field evidence boxes.
- `validation_results`: Revisioned deterministic findings, computed `Decimal` totals, PO line comparisons, and duplicate matches.
- `review_decisions`: Human corrections (with field diffs), approvals, and rejections.
- `audit_events`: Chronological operational audit trail across all system and reviewer actions.

## 4. Evidence Grounding Pipeline

Both deterministic rules and text/multimodal LLMs benefit from visual verification in the split-screen UI:
1. During `INGEST`, PyMuPDF (`page.get_text("words")`) or Tesseract (`image_to_data`) records normalized `[x0, y0, x1, y1]` bounding boxes (`0.0–1.0`) for every word on every page.
2. Immediately after `EXTRACT`, `ground_extraction_evidence()` aligns each extracted scalar value back to matching token sequences (scanning bottom-up for totals/subtotals so summary rows take precedence over line items).
3. The React `DocumentViewer` renders interactive highlight boxes over each page PNG; clicking or hovering any editable field automatically focuses its page and bounding box.
