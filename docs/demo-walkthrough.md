# Live Demo Walkthrough — Invoice Intelligence AI

Use this step-by-step guide to demonstrate every major capability of **Invoice Intelligence AI** locally in under 5 minutes without requiring any cloud API key.

## Prerequisites

Start the backend (`http://127.0.0.1:8000`) and frontend (`http://127.0.0.1:5173`) per [README.md](../README.md#quick-start--installation).

## Step-by-Step Walkthrough (10 User Journeys)

1. **Inspect Providers & Clean Invoice Processing (`/upload` -> `/review/:id`)**
   - Open **Document Upload** and point out the provider cards: `Deterministic OCR + Rules Baseline` (`Ready`), `Local Ollama` (`Ready` if installed, explicitly labeled text-only), and `Google Gemini Multimodal` (`Offline` unless explicitly opted in).
   - Click **Process & Review** on **Clean Matching Invoice (PDF)** (`sample_01_correct_digital.pdf`).
   - Show the split-screen review workbench: hover extracted fields on the right to see matching bounding-box highlights on the left PDF image, check the **Validation (0)** and **PO Match** tabs (3/3 matched lines), and note status is **`Ready for Approval`** (never auto-approved).
2. **Approve Simulated Invoice**
   - Enter notes `"Verified clean PO match"` and click **Approve (Simulated)**. Status updates to `Approved (Simulated)` and records an audit event.
3. **Catch an Incorrect Invoice Total**
   - Return to `/upload` and click **Process & Review** on **Incorrect Invoice Total** (`sample_02_incorrect_total.pdf`).
   - Open the **Validation** tab to show `TOTAL_CALCULATION_MISMATCH` (`CRITICAL`) with exact deterministic `Decimal` expected vs. actual amounts.
4. **Reject Simulated Invoice**
   - Enter `"Rejected due to arithmetic discrepancy"` and click **Reject**.
5. **Detect a Duplicate Upload**
   - Return to `/upload`, drag and drop `data/samples/invoices/sample_01_correct_digital.pdf`, and click **Process Batch (1)**.
   - Click **Inspect & Review** to show `EXACT_DUPLICATE` (`CRITICAL`) with a direct **View Original** link.
6. **Process a Scanned Invoice via Offline Tesseract OCR**
   - Return to `/upload` and process **Scanned Invoice Image (PNG OCR)** (`sample_05_scanned_png.png`) or **Rotated Low-Quality Scan (90 deg JPEG)** (`sample_06_rotated_degraded_jpg.jpg`).
   - Point out the `OCR` confidence badge and `Normalized 90°` rotation badge on the viewer toolbar.
7. **Review Missing PO & Apply Human Field Correction**
   - Process **Missing Purchase Order** (`sample_07_missing_po.pdf`), confirming `MISSING_PURCHASE_ORDER` (`HIGH`).
   - In **Extracted Fields**, enter `PO-2026-0006` in **Purchase Order #**, click **Save Corrections**, and watch the revision bump to `rev v2`, deterministic validation re-run automatically, and the exception clear!
8. **Demonstrate Prompt-Injection Resistance**
   - Process **Prompt Injection Attempt + Total Error** (`sample_15_prompt_injection.pdf`).
   - Show the red **Prompt-Injection Attempt Detected & Neutralized** banner, `Needs Review` routing, and preserved total mismatch detection.
9. **Triage Queue & Safe Exports (`/exceptions`)**
   - Navigate to **Exceptions Queue**, demonstrate search, severity/status filtering, and click **Export CSV** and **Export JSON** (mentioning formula-injection sanitization).
10. **Inspect Live Analytics, Frozen Evaluation & Audit Trail (`/`, `/evaluation`, `/audit`)**
    - Open **Dashboard (`/`)** to show dynamic multi-currency totals, processing latency, and exception distribution charts.
    - Open **Evaluation (`/evaluation`)** to walk through the 100-doc frozen benchmark, highlighting `unseen layout` generalization (`Ollama 89.9%` vs `Deterministic 84.5%`), independent deterministic validation (`100.0%`), and honest `Gemini NOT_TESTED` reporting.
    - Open **Audit History (`/audit`)** to inspect full chronological traceability across revisions, models, human edits, and decisions.
