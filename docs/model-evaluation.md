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
- **Local Ollama (`llama3.2:latest`, text-only on RTX 3090):** `88.9%` overall F1, `83.9%` monetary accuracy, `1,212.9 ms` p50 latency, `3.0%` unsupported-value rate—**outperforming deterministic rules on the unseen layout at `89.9%` F1 / `83.8%` monetary accuracy (+16.2 pts monetary)** and achieving `100.0%` prompt-injection resistance.
- **Google Gemini (`gemini-2.5-flash`):** `NOT_TESTED` (explicit cloud opt-in disabled and `GEMINI_API_KEY` unset).
