# Engineering Decisions & Tradeoffs

This document records the core architectural decisions behind **Invoice Intelligence AI**, alternatives considered, and real debugging lessons encountered during implementation.

## ADR-01: Deterministic Python `Decimal` Validation vs. LLM-Based Arithmetic

- **Decision:** Language models (Ollama / Gemini) are restricted strictly to extracting candidate structured fields (`ExtractedInvoiceSchema`). Every monetary calculation, line-item check, subtotal/tax/total verification, tolerance comparison, PO reconciliation, and duplicate check runs in deterministic Python using `decimal.Decimal` with `ROUND_HALF_UP`.
- **Rationale:** LLMs frequently make floating-point or multi-step arithmetic errors and can be socially engineered by adversarial text. Using `Decimal` eliminates binary float drift (`0.1 + 0.2 != 0.3`) and guarantees 100.0% deterministic business-rule accuracy on exact inputs (verified on the 100-doc eval split).
- **Tradeoff:** Validation rules require explicit maintenance when new accounting policies (e.g., tiered discounts, shipping lines, multi-rate VAT) are added.

## ADR-02: Bounded 8-Node LangGraph Workflow with `SqliteSaver` Checkpointing

- **Decision:** Model the document lifecycle as an explicit `StateGraph` (`INGEST -> EXTRACT -> VALIDATE -> MATCH_PURCHASE_ORDER -> CHECK_DUPLICATES -> ASSESS_EXCEPTIONS -> HUMAN_REVIEW -> FINALIZE`) backed by `SqliteSaver` checkpoints keyed by `document_id`.
- **Rationale:** Provides typed state transitions, bounded retry loops (`max_retries=2`) on transient parse/timeout failures, per-node millisecond latency tracing, resumable checkpoints across process restarts, and hard architectural boundaries preventing autonomous approval.
- **Why not an open-ended ReAct agent?** Open-ended tool-calling loops increase latency, cost, and prompt-injection surface area without improving invoice reconciliation determinism. A bounded graph guarantees termination and predictable auditing.

## ADR-03: Flattening Pydantic v2 JSON Schema for Local Ollama Structured Outputs

- **Real Debugging Finding (Dev Split):** Pydantic v2 generates JSON schemas with `anyOf: [{"type": "string"}, {"type": "null"}]`, `"default": null`, and omitted `required` keys for optional fields. When passed directly to Ollama 0.5.7 (`llama3.2:latest`) via `/api/chat` `format`, the underlying `llama.cpp` GBNF sampler frequently dropped optional keys or emitted `null` for header fields and prose explanations for string-typed `quantity`.
- **Decision:** Define an explicit flat `OLLAMA_EXTRACTION_JSON_SCHEMA` marking all 12 invoice keys as `required` with `type: ["string", "null"]` (and `quantity: {"type": ["number", "null"]}`), plus a generic one-shot format example, while keeping Pydantic v2 `ExtractedInvoiceSchema.model_validate()` as the strict post-parse validator and storing raw model JSON verbatim in `raw_output_json`.
- **Measured Impact (Dev Samples):** Immediately raised `llama3.2:latest` extraction on dev digital/scanned samples from ~2/11 fields to 11/11 fields while preserving zero schema violations across 100/100 frozen eval runs.

## ADR-04: Visual Column-Gap Preservation in PDF Text Linearization

- **Real Debugging Finding (Dev Split):** Multi-column sidebar invoices (`layout_modern_sidebar`) place invoice metadata (`INVOICE NO`, `PO REF`, `ISSUED`) on the same vertical `y` coordinates as line-item table rows on the right. Naive `y`-row merging glued sidebar values directly onto line-item descriptions, confusing both regex parsers and text-only LLMs.
- **Decision:** Sort words by vertical midpoint buckets and insert explicit multi-space column separators whenever horizontal word gaps exceed `28 pt`, while retaining exact normalized word bounding boxes (`[x0, y0, x1, y1]`) for visual evidence grounding.

## ADR-05: Strict Separation of Modality & Cloud Opt-In

- **Decision:** Never represent local text-only `llama3.2` as a vision model; explicitly label it `text_llm` (operating on PyMuPDF/Tesseract text). Gate `GeminiMultimodalProvider` (`google-genai` SDK, `gemini-2.5-flash`) behind **both** `ENABLE_CLOUD_PROVIDERS=true` and `GEMINI_API_KEY`, plus explicit user selection.
- **Rationale:** Financial documents contain sensitive data; silent fallback to cloud APIs violates enterprise privacy expectations and confuses benchmark attribution.

## ADR-06: SQLite Default with Optional PostgreSQL + Alembic

- **Decision:** Default to file-backed SQLite (`WAL` mode + `PRAGMA foreign_keys=ON`) for zero-friction local demos and CI, while structuring SQLAlchemy 2.0 models and Alembic migrations to support PostgreSQL (`psycopg` optional extra) via `DATABASE_URL`.
- **Tradeoff:** In-process SQLite limits concurrent write throughput compared to PostgreSQL + Redis queues, which is documented as a clear production scaling path.
