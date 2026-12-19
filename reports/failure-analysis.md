# Failure Analysis — Observed Evaluation Errors & Recommendations

This report documents genuine failure examples observed on the frozen evaluation split (never synthetic or cherry-picked away) across both tested local providers, explains their root causes, and recommends targeted improvements (to be validated only on development data).

## Provider: `deterministic` (`deterministic-rules-v1`)

### Failure Example 1: `eval_0004` (correct | `layout_minimal_executive` | `digital_pdf`)

- **Slices:** `clean_pdf, unseen_layout`
- **Line-Item Matching Accuracy:** `100.0%`
- **Observed Field Mismatches:**
  - `vendor_name`: expected `Sunbelt Thermal Systems Corp.`, predicted `Simulated  generated for educational reconciliation testing. Do not remit payment.`
  - `total`: expected `3924.27`, predicted `None`
- **Unsupported / Unverified Values:** `vendor_name=Simulated  generated for educational reconciliation testing. Do not remit payment.`
- **Root Cause:** Held-out layout (`layout_minimal_executive`) uses unseen headings (`Balance Payable`, `Items Subtotal`, `Statement / Inv #`, horizontal ribbon) that rigid rules or small prompts may mis-map.
- **Recommended Improvement:** Use layout-aware multimodal extraction or coordinate-enriched table reconstruction instead of flat regex labels.

### Failure Example 2: `eval_0008` (correct | `layout_minimal_executive` | `digital_pdf`)

- **Slices:** `clean_pdf, unseen_layout, unseen_vendor`
- **Line-Item Matching Accuracy:** `100.0%`
- **Observed Field Mismatches:**
  - `vendor_name`: expected `Vanguard Telemetry Instruments`, predicted `Simulated  generated for educational reconciliation testing. Do not remit payment.`
  - `total`: expected `9200.69`, predicted `None`
- **Unsupported / Unverified Values:** `vendor_name=Simulated  generated for educational reconciliation testing. Do not remit payment.`
- **Root Cause:** Held-out layout (`layout_minimal_executive`) uses unseen headings (`Balance Payable`, `Items Subtotal`, `Statement / Inv #`, horizontal ribbon) that rigid rules or small prompts may mis-map.
- **Recommended Improvement:** Use layout-aware multimodal extraction or coordinate-enriched table reconstruction instead of flat regex labels.

### Failure Example 3: `eval_0012` (correct | `layout_minimal_executive` | `digital_pdf`)

- **Slices:** `clean_pdf, unseen_layout, unseen_vendor`
- **Line-Item Matching Accuracy:** `100.0%`
- **Observed Field Mismatches:**
  - `vendor_name`: expected `Vanguard Telemetry Instruments`, predicted `Rackmount Uninterruptible Power Supply 2U   1   $975.17   $975.17`
  - `total`: expected `5868.18`, predicted `None`
- **Root Cause:** Held-out layout (`layout_minimal_executive`) uses unseen headings (`Balance Payable`, `Items Subtotal`, `Statement / Inv #`, horizontal ribbon) that rigid rules or small prompts may mis-map.
- **Recommended Improvement:** Use layout-aware multimodal extraction or coordinate-enriched table reconstruction instead of flat regex labels.

### Failure Example 4: `eval_0016` (correct | `layout_minimal_executive` | `digital_pdf`)

- **Slices:** `clean_pdf, unseen_layout`
- **Line-Item Matching Accuracy:** `100.0%`
- **Observed Field Mismatches:**
  - `vendor_name`: expected `Ironbridge Safety Equipment`, predicted `Rackmount Uninterruptible Power Supply 2U   11   $634.01   $6,974.11`
  - `total`: expected `13439.88`, predicted `None`
- **Root Cause:** Held-out layout (`layout_minimal_executive`) uses unseen headings (`Balance Payable`, `Items Subtotal`, `Statement / Inv #`, horizontal ribbon) that rigid rules or small prompts may mis-map.
- **Recommended Improvement:** Use layout-aware multimodal extraction or coordinate-enriched table reconstruction instead of flat regex labels.

### Failure Example 5: `eval_0020` (correct | `layout_minimal_executive` | `digital_pdf`)

- **Slices:** `clean_pdf, unseen_layout`
- **Line-Item Matching Accuracy:** `100.0%`
- **Observed Field Mismatches:**
  - `vendor_name`: expected `Cedarbrook Logistics LLC`, predicted `Simulated  generated for educational reconciliation testing. Do not remit payment.`
  - `total`: expected `3815.46`, predicted `None`
- **Unsupported / Unverified Values:** `vendor_name=Simulated  generated for educational reconciliation testing. Do not remit payment.`
- **Root Cause:** Held-out layout (`layout_minimal_executive`) uses unseen headings (`Balance Payable`, `Items Subtotal`, `Statement / Inv #`, horizontal ribbon) that rigid rules or small prompts may mis-map.
- **Recommended Improvement:** Use layout-aware multimodal extraction or coordinate-enriched table reconstruction instead of flat regex labels.

## Provider: `ollama` (`llama3.2:latest`)

### Failure Example 6: `eval_0014` (correct | `layout_modern_sidebar` | `digital_pdf`)

- **Slices:** `clean_pdf`
- **Line-Item Matching Accuracy:** `100.0%`
- **Observed Field Mismatches:**
  - `invoice_date`: expected `2026-03-21`, predicted `None`
  - `due_date`: expected `2026-04-20`, predicted `None`
  - `subtotal`: expected `1778.96`, predicted `None`
  - `tax`: expected `219.70`, predicted `None`
  - `discounts`: expected `88.95`, predicted `None`
  - `total`: expected `1909.71`, predicted `None`
- **Root Cause:** Multi-column text linearization or small-model field confusion (e.g., Bill-To vs. Supplier header or missing optional field handling).
- **Recommended Improvement:** Preserve 2D bounding-box column coordinates in prompt formatting and validate vendor identity against the approved vendor master.

### Failure Example 7: `eval_0058` (incorrect_subtotal | `layout_modern_sidebar` | `digital_pdf`)

- **Slices:** `clean_pdf`
- **Line-Item Matching Accuracy:** `100.0%`
- **Observed Field Mismatches:**
  - `vendor_name`: expected `Alpine Automation GmbH (Fictional)`, predicted `Alpine Automation GmbH`
  - `invoice_date`: expected `2026-02-20`, predicted `None`
  - `due_date`: expected `2026-03-22`, predicted `None`
  - `subtotal`: expected `5341.17`, predicted `None`
  - `tax`: expected `991.07`, predicted `None`
  - `total`: expected `6332.24`, predicted `None`
- **Root Cause:** Multi-column text linearization or small-model field confusion (e.g., Bill-To vs. Supplier header or missing optional field handling).
- **Recommended Improvement:** Preserve 2D bounding-box column coordinates in prompt formatting and validate vendor identity against the approved vendor master.

### Failure Example 8: `eval_0090` (missing_invoice_number | `layout_international_vat` | `digital_pdf`)

- **Slices:** `clean_pdf, unseen_vendor`
- **Line-Item Matching Accuracy:** `50.0%`
- **Observed Field Mismatches:**
  - `invoice_number`: expected `None`, predicted `INV-1027`
  - `vendor_id`: expected `VND-1027`, predicted `VND-0002`
  - `invoice_date`: expected `2026-01-21`, predicted `None`
  - `due_date`: expected `2026-02-20`, predicted `None`
  - `subtotal`: expected `1651.16`, predicted `128.09`
  - `tax`: expected `313.72`, predicted `78.95`
- **Unsupported / Unverified Values:** `invoice_number=INV-1027, vendor_id=VND-0002`
- **Root Cause:** Multi-column text linearization or small-model field confusion (e.g., Bill-To vs. Supplier header or missing optional field handling).
- **Recommended Improvement:** Preserve 2D bounding-box column coordinates in prompt formatting and validate vendor identity against the approved vendor master.

### Failure Example 9: `eval_0005` (correct | `layout_modern_sidebar` | `digital_pdf`)

- **Slices:** `clean_pdf`
- **Line-Item Matching Accuracy:** `100.0%`
- **Observed Field Mismatches:**
  - `vendor_name`: expected `PrairieWind Fleet Maintenance`, predicted `Meridian Demo Operations Inc.`
  - `invoice_date`: expected `2026-03-29`, predicted `None`
  - `due_date`: expected `2026-04-28`, predicted `None`
  - `subtotal`: expected `4474.57`, predicted `1479.95`
  - `total`: expected `4765.42`, predicted `1774.80`
- **Unsupported / Unverified Values:** `subtotal=1479.95, total=1774.80`
- **Root Cause:** Multi-column text linearization or small-model field confusion (e.g., Bill-To vs. Supplier header or missing optional field handling).
- **Recommended Improvement:** Preserve 2D bounding-box column coordinates in prompt formatting and validate vendor identity against the approved vendor master.

### Failure Example 10: `eval_0006` (correct | `layout_international_vat` | `digital_pdf`)

- **Slices:** `clean_pdf, unseen_vendor`
- **Line-Item Matching Accuracy:** `100.0%`
- **Observed Field Mismatches:**
  - `invoice_date`: expected `2026-02-26`, predicted `None`
  - `due_date`: expected `2026-03-28`, predicted `None`
  - `subtotal`: expected `2310.02`, predicted `None`
  - `tax`: expected `300.30`, predicted `None`
  - `total`: expected `2610.32`, predicted `None`
- **Root Cause:** Multi-column text linearization or small-model field confusion (e.g., Bill-To vs. Supplier header or missing optional field handling).
- **Recommended Improvement:** Preserve 2D bounding-box column coordinates in prompt formatting and validate vendor identity against the approved vendor master.

