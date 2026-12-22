# Invoice Intelligence AI

[![CI](https://github.com/Edyzero/invoice-intelligence-ai/actions/workflows/ci.yml/badge.svg)](https://github.com/Edyzero/invoice-intelligence-ai/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
[![License: MIT](https://img.shields.io/badge/License-MIT-slate)](LICENSE)

Reads an invoice, checks it against its purchase order, and shows a reviewer where every value came from. A language model may read the document. It never does the arithmetic and it cannot approve anything.

![Review screen. The invoice asks for EUR 9,720.25, its own figures add up to EUR 9,434.50, and the invoice is held for human review.](docs/screenshots/invoice-review-discrepancy.png)

*This invoice asks for €9,720.25. Its own subtotal and tax add up to €9,434.50, so it goes to a person.*

> All vendors, purchase orders and invoices are synthetic. Nothing here connects to a bank, an ERP or a payment system.

[Simulated customer engagement](docs/customer-delivery.md) · [Test the approval boundary](tests/test_delivery.py) · [Reproduce the hybrid run](scripts/evaluate_hybrid.py)

## Does a local model help after the rules run?

**17 more monetary values were correct, but both policies missed the same unsafe recommendation.** I kept rules as the default and a person responsible for every approval. The hybrid calls Llama 3.2 only when an amount is missing and the instruction scanner is clear. It accepts a proposed amount only if it occurs in the text.

| Same 100 synthetic invoices, including 25 requiring OCR | Rules v1.1 | Rules + local fallback |
|---|---:|---:|
| Extraction F1 | 96.12% | 96.92% |
| Correct monetary fields | 279 / 304 | 296 / 304 |
| Review / reject recommendations | 64 / 4 | 57 / 4 |
| Incorrect ready recommendations | 1 | 1 |
| Processing p50 / p95, excluding ingestion | 13.53 / 16.44 ms | 41.54 / 1,474.99 ms |

The fallback ran on 25 invoices. The [paired results](reports/hybrid.json) include per-document outcomes. This follow-up reuses known cases. [Reproduction notes](docs/model-evaluation.md#6-local-fallback) explain the re-rendered files and the remaining error.

## Original comparison on rules v1

I compared two extractors on 100 frozen invoices that were kept apart from development. One uses OCR and rules. The other is Llama 3.2 running locally on the extracted text.

| | OCR + rules | Llama 3.2 (local) |
|---|---:|---:|
| Extraction F1, all 100 invoices | **94.0%** | 88.9% |
| Extraction F1, a layout neither had seen (24) | 84.5% | **89.9%** |
| Correct money amounts on that layout | 67.6% | **83.8%** |
| Problem invoices flagged | 98.1% | 98.1% |
| Flagged invoices that really had a problem | 72.9% | 59.3% |
| Problem invoices wrongly recommended for approval | 1 | 1 |
| Values not supported by the document | 1.9% | 3.0% |
| Median time per invoice | 16 ms | 1,213 ms |

**Rules win until the layout changes.** They are faster and more accurate on familiar invoices, then lose the total when a supplier writes "Balance Payable" instead of "Amount Due". The model copes better with new wording. That points to a hybrid: rules first, with the model as a fallback for layouts the rules can't read.

The checks themselves were tested separately. Given correct fields, they found every planted error and duplicate in the 100 invoices and raised no false alarms. The errors above come from extraction.

**Read these numbers with care**

- [Rules v1.1](docs/model-evaluation.md#5-rules-v11) fixes two header bugs and a line-item bug found on the sample pack. On the 75 digital PDFs, extraction F1 rises from 93.9% to 96.1%. The unseen layout does not improve on this slice.
- All three prompt-injection invoices were caught. Three is too few to claim a rate.
- Gemini support is implemented but has not been benchmarked. The reports mark it `NOT_TESTED`.
- Synthetic invoices are cleaner than real ones.

[Full results](reports/evaluation.md) · [Ten failures, explained](reports/failure-analysis.md) · [Method and metric definitions](docs/model-evaluation.md)

## How it works

```mermaid
flowchart LR
    A[PDF, scan or photo] --> B[Read text and word positions]
    B --> C{Extractor}
    C --> C1[OCR + rules]
    C --> C2[Llama 3.2, local]
    C --> C3[Gemini, opt-in]
    C --> C4[Rules + local fallback]
    C1 & C2 & C3 & C4 --> D[Check in Python Decimal:<br/>math, tax, dates, PO, duplicates]
    D -->|Problem found| E[Needs human review]
    D -->|No problem found| F[Ready for approval]
    E & F --> G[A person approves or rejects]
```

- **Extraction proposes, code decides.** Totals, tolerances, purchase-order matching and duplicate checks run in Python `Decimal`. The raw model output is stored separately from the validated fields.
- **The workflow is bounded.** An eight-step LangGraph graph with limited retries and checkpoints. Its tools can only read.
- **Every value has a location.** Extracted fields link to a box on the page, so a reviewer can check the source at a glance.
- **Documents are untrusted.** Instructions hidden in an invoice are flagged and sent to review.

[Architecture and data model](docs/architecture.md) · [Engineering decisions](docs/engineering-decisions.md) · [Security notes](SECURITY.md)

## Run it

You need Python 3.12 with [uv](https://docs.astral.sh/uv/) and Node.js 20.19 or later. No API key is required. [Tesseract](https://github.com/tesseract-ocr/tesseract) is needed only for scans and photos, and [Ollama](https://ollama.com/) with `llama3.2` only for the local model.

**macOS and Linux**

```bash
git clone https://github.com/Edyzero/invoice-intelligence-ai.git
cd invoice-intelligence-ai && cp .env.example .env

# Terminal 1: API
cd backend && uv sync --python 3.12
.venv/bin/alembic upgrade head
.venv/bin/uvicorn app.main:app --port 8000

# Terminal 2: dashboard, from the repository root
cd frontend && npm ci && npm run dev
```

**Windows (PowerShell)**

```powershell
git clone https://github.com/Edyzero/invoice-intelligence-ai.git
cd invoice-intelligence-ai; Copy-Item .env.example .env

# Terminal 1: API
cd backend; uv sync --python 3.12
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\uvicorn.exe app.main:app --port 8000

# Terminal 2: dashboard, from the repository root
cd frontend; npm ci; npm run dev
```

Open <http://127.0.0.1:5173>, choose **Document Upload** and process **Incorrect Invoice Total** from the built-in samples. With Docker, run `docker compose up --build` and open <http://localhost:3000>.

The [demo walkthrough](docs/demo-walkthrough.md) covers duplicates, missing purchase orders, a hidden instruction and field corrections.

## Screens

| Review queue | Evaluation |
|---|---|
| ![Table of invoices with severity, detected exceptions and status](docs/screenshots/exceptions-queue.png) | ![Benchmark results by extractor and document type](docs/screenshots/evaluation-dashboard.png) |
| **Hidden instruction caught** | **Fields linked to the page** |
| ![A banner reports an instruction found inside the invoice text](docs/screenshots/prompt-injection.png) | ![Selecting the invoice total highlights it on the page](docs/screenshots/invoice-review-split.png) |

## Tests

CI lints, type-checks and tests both halves of the app, builds them, and builds the containers. Backend tests need no model or API key.

```bash
cd backend
.venv/bin/ruff check app ../tests ../evaluation ../scripts
.venv/bin/mypy app
.venv/bin/pytest -m "not integration_llm"

cd ../frontend
npm run lint && npm run typecheck && npm test && npm run build
```

To reproduce the benchmark, generate the invoices and run the evaluation. The second script covers only the digital PDFs, so it needs neither Tesseract nor Ollama.

```bash
backend/.venv/bin/python scripts/generate_dataset.py
backend/.venv/bin/python scripts/evaluate_digital_slice.py   # 75 digital PDFs, a few seconds
backend/.venv/bin/python scripts/run_evaluation.py           # all 100, rewrites reports/
```

## Limits

The local demo runs with unrestricted access by default. The [simulated pilot](docs/customer-delivery.md) enables named roles. Uploads use one SQL inbox worker, while sample processing remains synchronous. Audit events and simulated receipts live in ordinary database tables. [SECURITY.md](SECURITY.md) lists the gaps.

I built this with AI coding assistance. Benchmark figures come from the committed evaluation scripts and reports.

[MIT License](LICENSE) · [Contributing](CONTRIBUTING.md) · [More of my work](https://edyzero.github.io/)
