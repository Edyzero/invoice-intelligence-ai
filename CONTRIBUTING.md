# Contributing to Invoice Intelligence AI

Thank you for your interest in contributing to **Invoice Intelligence AI** (`invoice-intelligence-ai`). This is an educational portfolio project demonstrating applied AI document processing, deterministic financial validation, and reproducible evaluation.

## Development Workflow

1. **Fork and create a feature branch** from `main`.
2. **Backend setup (Python 3.12 + `uv`)**:
   ```bash
   cd backend
   uv sync --python 3.12
   uv run ruff check app ../tests ../evaluation ../scripts
   uv run mypy app
   uv run pytest -m "not integration_llm" --cov=app
   ```
3. **Frontend setup (Node 20.19+)**:
   ```bash
   cd frontend
   npm ci
   npm run lint
   npm run typecheck
   npm test
   npm run build
   ```

## Core Engineering Rules

- **Never commit secrets or real data:** No API keys, `.env` files, private company documents, or real banking information.
- **Keep financial math deterministic:** All subtotal, discount, tax, total, tolerance, and PO reconciliation math must use Python `Decimal`—never delegate authoritative calculations or invoice approvals to an LLM.
- **Protect evaluation integrity:** Do **not** modify `data/manifests/eval_manifest.json` or tune prompts/rules by inspecting frozen evaluation ground truth. Iterate strictly on the `dev` split (`data/manifests/dev_manifest.json`) and re-run `scripts/run_evaluation.py` transparently.
- **Explicit cloud opt-in:** Never silently send uploaded documents to external APIs.
- **Honest reporting:** Never fabricate metrics or report fixture-mode tests as real AI accuracy.
