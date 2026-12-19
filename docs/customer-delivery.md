# Invoice Intelligence · simulated customer engagement

**Decision — keep a reviewer on every invoice.** The fallback recovered 17 additional monetary values across 100 synthetic invoices. Both policies still recommended approval for an invoice missing its number. The proposed trial stops at a local receipt.

This is a fictional accounts payable engagement. The software and the measurements are real. No customer interviews, deployment, payment, time savings or business outcomes are claimed.

## Discovery brief

Assume a distributor receives PDFs and scans in a shared mailbox. A clerk keys the header, total and purchase order into a spreadsheet. A reviewer compares those entries to the original and decides whether to enter the bill into an ERP. The proposed pilot starts with the file the clerk selects. Mailbox access, bank details, posting and payment are outside scope.

| Ask before a trial | Working assumption | Design consequence |
|---|---|---|
| Which errors would force us to stop? | A missing invoice ID or a duplicate could lead to a second payment. | Show the original beside the fields. Check the ID by eye even on a clean recommendation. |
| Who may correct or release an invoice? | Intake and review are separate duties. | Give operators upload rights and reviewers correction and approval rights. Attribute changes to the authenticated account. |
| Can scans leave the workstation? | No. | Run OCR locally, disable cloud providers and test the local model separately. |
| What if a supplier changes its labels? | A missing amount drives avoidable manual investigation. | Try filling only missing subtotal, tax and total from amounts present in the text. Keep arithmetic and PO checks in Python. |

## What the team would see

1. **Intake.** An operator uploads the [matching sample](../data/samples/invoices/sample_01_correct_digital.pdf). The UI submits `POST /api/v1/jobs` and follows `GET /api/v1/jobs/{job_id}`. Record the job and document IDs. A single worker resumes interrupted work after restart.
2. **Review.** The reviewer compares the PDF, supplier, invoice number, currency, amounts and PO. For **Incorrect Invoice Total**, the document asks for €9,720.25 while its figures sum to €9,434.50. Put it on hold and request a corrected invoice. Never silently change the supplier's total.
3. **Handoff.** For the matching sample, choose **Approve (Simulated)** and **Stage approved revision**. Inspect the receipt and the actor in **Audit History**. The [staging service](../backend/app/services/erp.py) records the invoice, PO, currency and amount locally. A repeated request for the same approved revision returns the same receipt. A different revision needs reconciliation.
4. **Challenge the controls.** Retry as an operator, request a stale revision and submit a duplicate. Expect a permission denial for the operator and conflicts for invalid staging. [API tests](../tests/test_delivery.py) also exercise a forged reviewer name and an interrupted job. The [browser test](../frontend/e2e/invoice-workflows.spec.ts) walks the happy path in demo mode.

## Proposed acceptance gates

These are illustrative decision criteria for the exercise. They were chosen with access to the benchmark.

| Gate | Observed evidence | Decision |
|---|---|---|
| Improve money accuracy without increasing referrals | 279 → 296 correct out of 304. Review or rejection recommendations fell from 68 to 61. | Try hybrid in shadow mode. |
| Zero incorrect ready recommendations before considering automation | Both missed [eval_0090](../reports/failure-analysis.md), a missing invoice number. | Failed. Keep manual verification on all 100. |
| Keep p95 processing under one second for interactive use | Rules took 16.44 ms and hybrid took 1,474.99 ms, excluding ingestion and queueing. | Keep rules as default. Run longer work in the inbox. |
| Block stale, duplicate and unauthorized handoffs | Automated tests exercise each refusal and check retry behavior. | Demonstrated for a single local workspace. Recheck against any future ERP sandbox. |

[Paired observations](../reports/hybrid.json) come from the same re-rendered synthetic documents. Fewer referrals do not establish minutes saved. A printed amount can still belong to the wrong field.

## Rehearsal and rollback

- **Prepare.** Copy `.env.example` to `.env`. Set `APP_ENV=pilot` and uncomment `INVOICE_USERS`, replacing both example passwords with different random ASCII secrets of at least 16 characters. Keep cloud providers disabled. Run `docker compose up --build` and open <http://localhost:3000> in separate browser profiles for intake and review. If prompted, authenticate with the corresponding Basic account. Use loopback and synthetic data only. The default development demo has unrestricted access.
- **Shadow.** The AP lead retains the manual ledger as the authority. Compare both policies offline using [the evaluation script](../scripts/evaluate_hybrid.py). For a future approved trial, log the case ID, layout, reviewer correction, reason, time spent and final disposition. Have a second reviewer adjudicate disagreements. Report misses and handling time by layout, including abstentions and scan failures.
- **Stop.** For an unexplained receipt, permission violation, missing job or unsafe recommendation, pause intake. Record pending IDs, preserve the database and audit export, reconcile receipts against the manual ledger and finish outstanding items manually. Stop the app with `docker compose stop`. Never replay staged items automatically.
- **Resume.** The engineering owner reproduces the defect and adds a regression test. The AP lead reviews outstanding discrepancies before resuming with rules only. Any real deployment would require a separate security review, approved data, monitoring, tested backups and an ERP sandbox with its own delivery guarantees.
