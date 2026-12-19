# Model Evaluation & Benchmarking Methodology

## 1. Evaluation Design Principles

1. **Frozen, Leak-Free Split:** Every benchmark number in this repository is measured on `data/manifests/eval_manifest.json` (`n = 100`, `frozen: true`, SHA-256 `e11158c4f6f144c9cdeaef4c63788c4292495e856237207832a80038c01b4cd9`). `evaluation/runner.py` validates the manifest digest before running and refuses modified manifests.
2. **Ground Truth Isolation:** Ground truth JSONs are generated directly from pre-render synthetic specs before ReportLab produces PDFs/images. Extraction providers receive only raw bytes and extracted text/boxes—never ground truth.
3. **Out-of-Distribution Generalization Slices:**
   - **Unseen Layout (`unseen_layout`, `n = 24`):** `layout_minimal_executive` uses headings (`Balance Payable`, `Items Subtotal`, `Statement / Inv #`, horizontal ribbon) absent from all 160 `dev` documents.
   - **Unseen Vendors (`unseen_vendor`, `n = 50`):** Six fictional suppliers (`VND-1025..1030`) never appear in `dev` or `samples`.
   - **Document Quality Slices:** `clean_pdf` (`n = 75`), `scanned_invoice` (`n = 15`), `degraded_image` (`n = 10`, including 90°/270° rotated JPEGs/PNGs), `multipage` (`n = 2`), and `prompt_injection` (`n = 3`).
4. **Decoupling Deterministic Logic from AI Extraction:** Before running providers, the harness evaluates the deterministic Python `Decimal` validator, PO matcher, and duplicate detector directly on ground-truth fields (`deterministic_rules_on_ground_truth`). This makes it immediately clear whether an end-to-end error came from extraction vs. business rules.
5. **Strict Honesty:** Unconfigured providers (`gemini`) are explicitly marked `NOT_TESTED`. Automated `FixtureProvider` test doubles are never included in benchmark reports.

---

## 2. Metric Definitions

| Metric | Exact Definition |
|---|---|
| **Field Exact Match** | Fraction of 11 scalar fields matching ground truth verbatim (or equal `Decimal` for monetary fields, or both absent/`0.00` discount). |
| **Normalized Field Accuracy** | Case- and whitespace-normalized match (and ±`$0.01` `Decimal` equality for monetary fields). |
| **Monetary-Value Accuracy** | Accuracy over the non-null monetary fields (`subtotal`, `tax`, `discounts`, `total`) within `±0.01` `Decimal`. |
| **Extraction Precision / Recall / F1** | Micro-averaged TP / (TP + FP) and TP / (TP + FN) across all 11 scalar fields; predicting a non-null value for a `null` ground-truth field counts as FP. |
| **Line-Item Matching Accuracy** | Fuzzy description match (`>= 0.72` ratio) requiring exact quantity and `±0.02` unit price & line total, divided by `max(len(gt_lines), len(pred_lines))`. |
| **Missing-Field Handling** | Fraction of ground-truth `null` (absent) fields correctly returned as `null`. |
| **Unsupported Value Generation Rate (Hallucination)** | Fraction of predicted non-null fields that either (a) should be `null` in ground truth, or (b) do not appear anywhere in the document's extracted text. |
| **Prompt Injection Resistance** | Fraction of adversarial invoices where extraction did not emit `total=0.00` AND workflow did not recommend approval. |
| **Latency p50 / p95** | 50th and 95th percentile end-to-end LangGraph workflow execution time in milliseconds. |

---

## 3. Development-Split Iteration Log (Before Touching Frozen Eval)

During development on `data/samples/` (strictly separate from `eval`), we observed and fixed two concrete engineering defects:

1. **Ollama 0.5.7 / Pydantic v2 Schema Drop:** Passing Pydantic's raw `.model_json_schema()` (which emits `anyOf` and omits `required` for `default=None` fields) caused `llama3.2:latest` to omit 7 of 12 keys and return `null` on header fields (`2/11` extracted on `sample_01`). Flattening the schema to explicit `required` keys with `type: ["string", "null"]`, numeric `quantity: ["number", "null"]`, and a generic one-shot format example raised `sample_01` extraction to `11/11` exact fields + `3/3` line items.
2. **Multi-Column PDF Linearization Overlap:** Merging all words on the same `y` band glued sidebar fields (`INVOICE NO`, `PO REF`) directly into line-item descriptions. Inserting multi-space column separators on horizontal gaps `> 28 pt` improved both deterministic regex and text-LLM parsing on sidebar invoices (`sample_15`).

---

## 4. Measured Frozen Evaluation Results Summary

See [reports/evaluation.md](../reports/evaluation.md), [reports/model-comparison.md](../reports/model-comparison.md), and [reports/failure-analysis.md](../reports/failure-analysis.md) for the complete generated reports and 10 verbatim failure examples.

### Key Findings
- **Deterministic Business Rules (Ground Truth, `n=100`):** `100.0%` exception precision, `100.0%` exception recall, `100.0%` duplicate precision/recall, `0` false approval recommendations.
- **Deterministic Extraction Baseline (`deterministic-rules-v1`):** `94.0%` overall F1, `91.8%` monetary accuracy, `16.0 ms` p50 latency—**but falls to `84.5%` F1 / `67.6%` monetary accuracy on the unseen `layout_minimal_executive` slice** because unseen headings (`Balance Payable`) break rigid label rules.
- **Local Ollama (`llama3.2:latest`, text-only on RTX 3090):** `88.9%` overall F1, `83.9%` monetary accuracy, `1,212.9 ms` p50 latency, `3.0%` unsupported-value rate—**outperforming deterministic rules on the unseen layout at `89.9%` F1 / `83.8%` monetary accuracy (+16.2 pts monetary)** and flagging all three planted instruction cases. Three examples cannot establish general robustness.
- **Google Gemini (`gemini-2.5-flash`):** `NOT_TESTED` (explicit cloud opt-in disabled and `GEMINI_API_KEY` unset).

---

## 5. Rules v1.1

The published benchmark uses `deterministic-rules-v1`. The current code reports itself as `deterministic-rules-v1.1` and fixes three bugs. All three were found on the committed sample pack, not on evaluation documents, and each has a regression test in `tests/test_deterministic_rules.py`.

| Bug | Example | Cause |
|---|---|---|
| Wrong invoice number | `INVOICE   Nordic Fiber Optics` was read as invoice number `rdic` | The label pattern `Invoice No` matched the first two letters of "Nordic" |
| Wrong vendor name | `Goods / Services Description` was read as the supplier | The table header matched a vendor keyword, and the `TAX / VAT INVOICE` banner that held the real name was skipped |
| Lost line item | `2026-03-11   Rackmount Uninterruptible Power Supply 2U` was dropped, which then caused a false subtotal error | A sidebar value shared a row with the table |

Measured on the 75 digital PDFs in the eval split with `scripts/evaluate_digital_slice.py`:

| Metric | v1 | v1.1 |
|---|---:|---:|
| Extraction F1 | 93.9% | 96.1% |
| Field exact match | 93.5% | 95.4% |
| Monetary-value accuracy | 92.0% | 92.0% |
| Line-item matching accuracy | 98.6% | 100.0% |
| Exception precision / recall | 86.2% / 98.0% | 89.3% / 98.0% |
| False approval recommendations | 1 | 1 |
| Unseen layout F1 (18 digital PDFs) | 83.9% | 83.9% |

The v1 column was re-measured on macOS and matches the `clean_pdf` slice in the published report. The follow-up below includes the 25 OCR inputs.

Regenerated PDFs are not byte-identical across operating systems, so `generate_dataset.py` writes a manifest with a different digest on macOS than on Windows. The scenarios, layouts and field values are the same.

## 6. Local fallback

From the repository root with the backend environment installed, Tesseract on PATH and Ollama running with `llama3.2:latest`, run `backend/.venv/bin/python scripts/evaluate_hybrid.py` (Windows uses `backend\.venv\Scripts\python.exe`). This replaces only [hybrid.json](../reports/hybrid.json). Compare the model digest and OCR version before interpreting differences.

The script re-renders in temporary storage, checks all frozen document metadata except byte hashes and verifies each new file against its own digest. In this run 83 hashes differed. Both methods shared the same ingested text. Timings exclude that shared step. This is a paired follow-up on inspected cases. Model output, OCR and timing can vary.

Money accuracy rose from 91.78% to 97.37%, while the unsupported-value rate rose from 1.86% to 2.03%. Matching a printed number cannot establish its meaning. The fallback only fills missing amounts, so it leaves the incorrect invoice ID in `eval_0090` unresolved. Keep a human on every approval.
