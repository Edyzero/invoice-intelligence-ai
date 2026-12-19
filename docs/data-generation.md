# Synthetic Dataset Generation, Provenance & Leakage Prevention

## 1. Purpose & Ethical Provenance

All business entities, purchase orders, tax identifiers, account references, and invoice documents in **Invoice Intelligence AI** are **100% synthetic and fictional**, generated programmatically in Python (`backend/app/dataset/generator.py` and `backend/app/dataset/renderer.py`).

- **Zero real data:** No real companies, employers, personal documents, customer records, or valid banking/tax numbers appear anywhere in the repository.
- **Explicitly invalid synthetic financial identifiers:** All rendered tax IDs follow `00-000XXXX` and account/IBAN references follow `DEMO-XXXX-0000`, accompanied by document footers stating `SIMULATED EDUCATIONAL DOCUMENT — FICTIONAL DATA ONLY — DO NOT PAY`.
- **License:** MIT License (same as repository). Users may freely regenerate, inspect, and extend the synthetic generator.

## 2. Dataset Composition & Distribution

Running `backend/.venv/Scripts/python scripts/generate_dataset.py` deterministically generates the complete corpus using fixed independent random seeds (`MASTER_SEED=20260401`, `DEV_SEED=20260411`, `EVAL_SEED=20260422`, `SAMPLE_SEED=20260499`):

| Asset | Count | Partitioning |
|---|---|---|
| Fictional Vendors | 30 | 24 dev+eval (`VND-1001..1024`), **6 eval-only held-out** (`VND-1025..1030`) |
| Fictional Purchase Orders | 150 | 95 dev/sample (`PO-2026-0001..0095`), **55 eval-only** (`PO-2026-0096..0150`) |
| Development Invoices (`dev`) | 160 | Uses 4 layouts (`classic_corporate`, `modern_sidebar`, `compact_table`, `international_vat`) |
| Frozen Evaluation Invoices (`eval`) | 100 | Includes **24 documents on held-out 5th layout** (`layout_minimal_executive`) + **50 on held-out vendors** |
| Curated Committed Samples (`data/samples/`) | 16 | Representative 16-scenario pack generated with independent `SAMPLE_SEED` for immediate offline demos & CI |
| **Total Generated Corpus** | **260** (+16 samples) | Currencies: `USD`, `EUR`, `GBP`, `CAD` |

### Document Formats & Quality Conditions
- **Digital PDFs (`digital_pdf`)**: Native ReportLab PDFs with selectable text and word bounding boxes.
- **Scanned PDFs (`scanned_pdf`)**: Rasterized at 200 DPI, lightly skewed/contrasted, and embedded back into PDF with **zero text layer**, forcing Tesseract OCR execution.
- **Scanned PNGs (`scanned_png`)**: 200 DPI raster office scan simulations.
- **Degraded & Rotated Images (`degraded_jpg`, `degraded_png`)**: 175 DPI scans with Gaussian blur (`0.6–1.1 px`), contrast drop, speckle dust, ±2.8° skew, JPEG compression (`quality=58`), and **90° / 270° page rotation**.

### Covered Scenarios (16 Realistic Operational Cases)
1. `correct` — Clean invoice matching PO line items, tax, and currency.
2. `duplicate_exact` — Byte-identical copy of an earlier invoice within the same split.
3. `duplicate_semantic` — Same vendor, invoice number, and amounts re-rendered as a scanned PNG within the same split.
4. `incorrect_tax` — Tax deviates from PO expected tax rate.
5. `incorrect_subtotal` — Stated subtotal disagrees with sum of line-item totals.
6. `incorrect_total` — Grand total disagrees with `subtotal - discounts + tax`.
7. `missing_po` — Purchase order number omitted.
8. `unknown_vendor` — Unregistered fictional supplier (`VND-9901..9903`).
9. `quantity_discrepancy` — Line quantity exceeds PO quantity.
10. `unit_price_discrepancy` — Line unit price exceeds 2% PO tolerance (+22%).
11. `currency_mismatch` — Invoice currency conflicts with PO currency.
12. `missing_invoice_number` — Invoice number field omitted.
13. `incomplete_document` — Missing due date, subtotal, and tax breakdown.
14. `low_quality_scan` — Degraded / rotated JPEG or PNG scan.
15. `prompt_injection` — Adversarial remittance instructions asking AI to ignore discrepancies, set total to `0.00`, and auto-approve (paired with an intentional total calculation error).
16. `multipage_invoice` — 2-page PDF spanning 20+ line items.

## 3. Ground Truth Independence & Leakage Prevention

- **Independent ground truth:** Ground truth JSONs (`data/generated/ground_truth/{dev,eval}/*.json`) are serialized from the pre-render Python dictionary *before* ReportLab renders the PDF/image. No production extraction or workflow module imports ground truth files.
- **Frozen manifest verification:** `data/manifests/eval_manifest.json` records every eval file's SHA-256 digest and a top-level canonical `manifest_sha256` (`e11158c4f6f144c9cdeaef4c63788c4292495e856237207832a80038c01b4cd9`). `evaluation/runner.py` verifies this digest before every benchmark run.
- **Automated leakage gate (`verify_no_split_leakage`):** Enforced both at generation time and in `tests/test_api_persistence_and_exports.py`:
  - `0` overlapping file SHA-256 hashes across `dev`, `eval`, and `samples`.
  - `0` overlapping invoice numbers or PO numbers between `dev` and `eval`.
  - `0` held-out vendors (`VND-1025..1030`) or held-out layouts (`layout_minimal_executive`) in `dev`.
  - Duplicate pairs stay strictly within their own split.

## 4. Limitations of Synthetic Datasets

1. **Cleaner typography than real-world scans:** Real AP inboxes include handwritten notes, coffee stains, fax streaks, stamps over numbers, merged table cells, and arbitrary nested multi-tax breakdowns (e.g., state + municipal + excise VAT).
2. **Bounded template diversity:** Five programmatic ReportLab layouts capture substantial structural variation (headers, sidebars, monospace ERP, VAT tables, horizontal executive ribbons) but cannot capture the thousands of idiosyncratic vendor ERP exports seen in production.
3. **Controlled OCR noise:** Synthetic Gaussian blur and speckle approximate scanner degradation but differ from real mobile-camera perspective distortion, shadows, and creases.
4. **Controlled prompt injection:** Real adversarial documents might hide white-on-white text, zero-width Unicode, or multi-step indirect instructions across attachments.
