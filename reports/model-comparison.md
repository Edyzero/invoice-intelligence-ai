# Model Comparison — Deterministic Baseline vs. Local LLM vs. Multimodal Cloud

## Overview

| Dimension | Deterministic OCR + Rules | Local Ollama (`llama3.2:latest`) | Google Gemini (`gemini-2.5-flash`) |
|---|---|---|---|
| Modality | PDF text + Tesseract OCR + regex/table rules | Text-only LLM on PDF/OCR text (NOT vision) | Native multimodal PDF/image understanding |
| Network / Privacy | 100% offline, zero external traffic | 100% local via Ollama HTTP API | External cloud API (explicit opt-in only) |
| Benchmark Status | `TESTED` | `TESTED` | `NOT_TESTED` |
| Extraction F1 | 94.0% | 88.9% | **NOT_TESTED** |
| Unseen Layout F1 (`layout_minimal_executive`) | 84.5% | 89.9% | NOT_TESTED |
| Unseen Vendor F1 | 94.1% | 85.8% | NOT_TESTED |
| Degraded Scan F1 | 94.4% | 83.1% | NOT_TESTED |
| Latency p50 / p95 | 16 / 19 ms | 1213 / 1578 ms | NOT_TESTED |

## Key Engineering Takeaways

1. **Generalization vs. Speed Tradeoff:** The deterministic baseline runs in milliseconds and excels on familiar B2B label conventions, while degrading sharply when encountering unseen template phrasing (e.g., `layout_minimal_executive` labels like `Balance Payable` or `Items Subtotal`).
2. **Local Text-Only LLM Behavior (`llama3.2:latest`):** Structured JSON Schema decoding enables flexible interpretation of unseen layout labels locally without cloud API cost, but as a 3B text-only model operating downstream of Tesseract OCR, it inherits OCR character errors and can occasionally confuse buyer vs. supplier headers or skip items on dense multi-page invoices.
3. **Why Multimodal Cloud (`gemini-2.5-flash`) Remains Optional:** Marked `NOT_TESTED` in this offline evaluation because no `GEMINI_API_KEY` was supplied. In deployments permitting cloud inference, native visual layout understanding eliminates text-linearization ambiguities on sidebars, rotated scans, and multi-column tables.
4. **Why Deterministic Validation Is Non-Negotiable:** Across all providers, delegating arithmetic, PO matching, duplicate checks, and human-review escalation strictly to Python `Decimal` rules means a wrong extraction can cause a bad recommendation but never an approval. Each tested provider produced one such recommendation in 100 invoices, and a person still has to sign off.
