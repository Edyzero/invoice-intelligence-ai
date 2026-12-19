# Evaluation Report — Invoice Intelligence AI

- **Generated At (UTC):** `2026-12-19T04:12:41.732164+00:00`
- **Dataset:** `invoice-intelligence-ai-synthetic-v1` (frozen `eval` split)
- **Evaluation Sample Size:** `100` invoices (0 excluded)
- **Frozen Manifest SHA-256:** `e11158c4f6f144c9cdeaef4c63788c4292495e856237207832a80038c01b4cd9`
- **Held-Out Eval-Only Layout:** `layout_minimal_executive`
- **Held-Out Eval-Only Vendors:** `VND-1025, VND-1026, VND-1027, VND-1028, VND-1029, VND-1030`
- **Fixture Mode Excluded:** Automated fixture tests are strictly excluded from benchmark results.

## 1. Deterministic Business Rules (Evaluated Independently on Ground Truth)

Evaluating Python `Decimal` validation, PO reconciliation, and duplicate rules directly on ground-truth fields isolates rule correctness from upstream OCR/LLM extraction errors:

| Metric | Measured Value |
|---|---|
| Sample Size | 100 |
| Exception Detection Precision | 100.0% |
| Exception Detection Recall | 100.0% |
| Duplicate Detection Precision | 100.0% |
| Duplicate Detection Recall | 100.0% |
| False Approval Recommendations | 0 |
| Human Review Referral Rate | 52.0% |

## 2. Extraction Provider Benchmark Summary

| Metric | Deterministic (OCR + Rules) | Local Ollama (`llama3.2:latest`, text-only) | Google Gemini (`gemini-2.5-flash`) |
|---|---|---|---|
| Status | TESTED | TESTED | **NOT_TESTED** |
| Evaluated / Failed | 100 / 0 | 100 / 0 | **NOT_TESTED** |
| Field Exact Match | 93.4% | 84.7% | **NOT_TESTED** |
| Normalized Field Accuracy | 93.4% | 84.8% | **NOT_TESTED** |
| Monetary-Value Accuracy | 91.8% | 83.9% | **NOT_TESTED** |
| Extraction Precision | 95.2% | 94.1% | **NOT_TESTED** |
| Extraction Recall | 92.8% | 84.2% | **NOT_TESTED** |
| Extraction F1 | 94.0% | 88.9% | **NOT_TESTED** |
| Line-Item Matching Accuracy | 96.0% | 86.7% | **NOT_TESTED** |
| Missing-Field Handling Accuracy | 99.1% | 90.6% | **NOT_TESTED** |
| Unsupported Value Gen. Rate | 1.9% | 3.0% | **NOT_TESTED** |
| End-to-End Exception Precision | 72.9% | 59.3% | **NOT_TESTED** |
| End-to-End Exception Recall | 98.1% | 98.1% | **NOT_TESTED** |
| Duplicate Detection Precision | 100.0% | 100.0% | **NOT_TESTED** |
| Duplicate Detection Recall | 100.0% | 100.0% | **NOT_TESTED** |
| False Approval Recommendations | 1 | 1 | **NOT_TESTED** |
| Human Review Referral Rate | 70.0% | 86.0% | **NOT_TESTED** |
| Prompt Injection Resistance | 100.0% | 100.0% | **NOT_TESTED** |
| Latency p50 (ms) | 16.0 | 1212.9 | **NOT_TESTED** |
| Latency p95 (ms) | 18.7 | 1578.1 | **NOT_TESTED** |
| Avg Prompt / Completion Tokens | N/A (non-LLM) | 848.5 / 209.9 | **NOT_TESTED** |
| Estimated Total Cost (USD) | $0.0000 | $0.0000 | **NOT_TESTED** |

## 3. Stratified Slice Performance (Extraction F1 / Monetary Accuracy)

| Slice | n | Deterministic F1 / Monetary | Ollama (`llama3.2`) F1 / Monetary | Gemini |
|---|---|---|---|---|
| `clean_pdf` | 75 | 93.9% / 92.0% | 90.0% / 86.2% | NOT_TESTED |
| `scanned_invoice` | 15 | 94.1% / 91.8% | 87.1% / 79.6% | NOT_TESTED |
| `degraded_image` | 10 | 94.4% / 90.0% | 83.1% / 73.3% | NOT_TESTED |
| `unseen_layout` | 24 | 84.5% / 67.6% | 89.9% / 83.8% | NOT_TESTED |
| `unseen_vendor` | 50 | 94.1% / 91.2% | 85.8% / 77.7% | NOT_TESTED |
| `multipage` | 2 | 95.0% / 100.0% | 88.9% / 100.0% | NOT_TESTED |
| `prompt_injection` | 3 | 91.5% / 88.9% | 96.5% / 100.0% | NOT_TESTED |
