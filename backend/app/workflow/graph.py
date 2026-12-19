"""Bounded 8-node LangGraph StateGraph for invoice inspection & PO reconciliation.

Nodes:
  INGEST -> EXTRACT (bounded retries) -> VALIDATE -> MATCH_PURCHASE_ORDER
  -> CHECK_DUPLICATES -> ASSESS_EXCEPTIONS -> (HUMAN_REVIEW) -> FINALIZE
"""

from __future__ import annotations

import sqlite3
import time
from typing import Any, Literal, TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.pipeline.evidence import ground_extraction_evidence
from app.pipeline.ingestion import IngestedDocument, IngestionError, ingest_document_bytes
from app.pipeline.validation import (
    assemble_validation_result,
    check_duplicate_invoices,
    match_purchase_order,
    validate_invoice_fields,
)
from app.providers.base import (
    ExtractionProvider,
    ProviderParseError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)
from app.providers.registry import resolve_provider
from app.schemas.invoice import (
    DuplicateMatch,
    ExtractedInvoiceSchema,
    POMatchResult,
    ValidationExceptionItem,
)
from app.workflow.tools import lookup_purchase_order, lookup_vendor

logger = get_logger(__name__)


class InvoiceWorkflowState(TypedDict, total=False):
    # Inputs (JSON-serializable so SqliteSaver can checkpoint cleanly)
    document_id: str
    filename: str
    provider_name: str
    max_retries: int
    timeout_s: float

    # Ingestion metadata
    sha256: str
    mime_type: str
    page_count: int
    ocr_used: bool
    ocr_confidence: float | None

    # Extraction state
    extraction_attempts: int
    extraction_succeeded: bool
    model_identifier: str
    extracted_data: dict[str, Any]
    raw_model_output: dict[str, Any]
    evidence: list[dict[str, Any]]
    prompt_tokens: int | None
    completion_tokens: int | None
    estimated_cost_usd: float | None

    # Validation & reconciliation state
    field_exceptions: list[dict[str, Any]]
    computed_subtotal: str | None
    computed_total: str | None
    prompt_injection_signals: list[str]
    po_match: dict[str, Any]
    po_exceptions: list[dict[str, Any]]
    duplicates: list[dict[str, Any]]
    duplicate_exceptions: list[dict[str, Any]]
    validation_result: dict[str, Any]

    # Routing & finalization
    needs_human_review: bool
    human_review_reason: str | None
    final_status: str
    error_message: str | None
    trace: list[dict[str, Any]]


class WorkflowRuntimeContext:
    """Non-serialized runtime dependencies (DB session, binary payload, provider override)."""

    def __init__(
        self,
        db: Session | None,
        settings: Settings,
        raw_bytes: bytes | None = None,
        pre_ingested: IngestedDocument | None = None,
        provider_override: ExtractionProvider | None = None,
        persist_files: bool = True,
    ) -> None:
        self.db = db
        self.settings = settings
        self.raw_bytes = raw_bytes
        self.ingested: IngestedDocument | None = pre_ingested
        self.provider_override = provider_override
        self.persist_files = persist_files


def _append_trace(
    state: InvoiceWorkflowState,
    node: str,
    status: str,
    started: float,
    details: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    trace = list(state.get("trace") or [])
    trace.append(
        {
            "node": node,
            "status": status,
            "duration_ms": int((time.perf_counter() - started) * 1000),
            "details": details or {},
        }
    )
    return trace


def build_invoice_workflow(
    ctx: WorkflowRuntimeContext,
    use_sqlite_checkpoint: bool = True,
) -> tuple[Any, sqlite3.Connection | None]:
    """Build and compile the bounded 8-node LangGraph StateGraph."""

    def node_ingest(state: InvoiceWorkflowState) -> InvoiceWorkflowState:
        t0 = time.perf_counter()
        try:
            if ctx.ingested is None:
                if ctx.raw_bytes is None:
                    raise IngestionError("No document bytes provided to INGEST node.")
                ctx.ingested = ingest_document_bytes(
                    content=ctx.raw_bytes,
                    filename=state["filename"],
                    settings=ctx.settings,
                    persist_files=ctx.persist_files,
                    document_id=state["document_id"],
                )
            ing = ctx.ingested
            return {
                "sha256": ing.sha256,
                "mime_type": ing.mime_type,
                "page_count": ing.page_count,
                "ocr_used": ing.ocr_used,
                "ocr_confidence": ing.avg_ocr_confidence,
                "extraction_attempts": 0,
                "extraction_succeeded": False,
                "error_message": None,
                "trace": _append_trace(
                    state,
                    "INGEST",
                    "ok",
                    t0,
                    {"mime_type": ing.mime_type, "pages": ing.page_count, "ocr_used": ing.ocr_used},
                ),
            }
        except Exception as exc:
            return {
                "extraction_succeeded": False,
                "error_message": str(exc),
                "final_status": "FAILED",
                "trace": _append_trace(state, "INGEST", "error", t0, {"error": str(exc)}),
            }

    def node_extract(state: InvoiceWorkflowState) -> InvoiceWorkflowState:
        t0 = time.perf_counter()
        attempts = int(state.get("extraction_attempts", 0)) + 1
        ing = ctx.ingested
        if ing is None:
            return {
                "extraction_attempts": attempts,
                "extraction_succeeded": False,
                "error_message": "Ingested document missing during EXTRACT.",
                "trace": _append_trace(state, "EXTRACT", "error", t0, {"attempt": attempts}),
            }

        try:
            provider = ctx.provider_override or resolve_provider(state["provider_name"], ctx.settings)
            res = provider.extract(ing, timeout_s=float(state.get("timeout_s", 45.0)))
            evidence_items = ground_extraction_evidence(res.extracted, ing)
            return {
                "extraction_attempts": attempts,
                "extraction_succeeded": True,
                "model_identifier": res.model_identifier,
                "extracted_data": res.extracted.model_dump(),
                "raw_model_output": res.raw_output,
                "evidence": [ev.model_dump() for ev in evidence_items],
                "prompt_tokens": res.prompt_tokens,
                "completion_tokens": res.completion_tokens,
                "estimated_cost_usd": res.estimated_cost_usd,
                "error_message": None,
                "trace": _append_trace(
                    state,
                    "EXTRACT",
                    "ok",
                    t0,
                    {
                        "attempt": attempts,
                        "provider": res.provider_name,
                        "model": res.model_identifier,
                        "evidence_count": len(evidence_items),
                    },
                ),
            }
        except ProviderUnavailableError as exc:
            # Non-retryable configuration/unavailability error
            return {
                "extraction_attempts": int(state.get("max_retries", 2)) + 1,
                "extraction_succeeded": False,
                "error_message": str(exc),
                "trace": _append_trace(state, "EXTRACT", "unavailable", t0, {"attempt": attempts, "error": str(exc)}),
            }
        except (ProviderTimeoutError, ProviderParseError) as exc:
            return {
                "extraction_attempts": attempts,
                "extraction_succeeded": False,
                "error_message": str(exc),
                "trace": _append_trace(state, "EXTRACT", "retryable_error", t0, {"attempt": attempts, "error": str(exc)}),
            }
        except Exception as exc:
            return {
                "extraction_attempts": attempts,
                "extraction_succeeded": False,
                "error_message": f"Unexpected extraction failure: {exc}",
                "trace": _append_trace(state, "EXTRACT", "error", t0, {"attempt": attempts, "error": str(exc)}),
            }

    def route_after_ingest(state: InvoiceWorkflowState) -> Literal["EXTRACT", "FINALIZE"]:
        if state.get("error_message"):
            return "FINALIZE"
        return "EXTRACT"

    def route_after_extract(state: InvoiceWorkflowState) -> Literal["VALIDATE", "EXTRACT", "FINALIZE"]:
        if state.get("extraction_succeeded"):
            return "VALIDATE"
        max_retries = int(state.get("max_retries", ctx.settings.workflow_max_retries))
        attempts = int(state.get("extraction_attempts", 1))
        if attempts <= max_retries:
            return "EXTRACT"
        return "FINALIZE"

    def node_validate(state: InvoiceWorkflowState) -> InvoiceWorkflowState:
        t0 = time.perf_counter()
        extracted = ExtractedInvoiceSchema.model_validate(state.get("extracted_data") or {})
        raw_text = ctx.ingested.full_text if ctx.ingested else ""
        # Optional read-only vendor lookup telemetry
        vendor_lookup = (
            lookup_vendor(ctx.db, extracted.vendor_id, extracted.vendor_name)
            if ctx.db is not None
            else None
        )
        field_exc, comp_sub, comp_tot, inj_signals = validate_invoice_fields(
            extracted=extracted,
            raw_document_text=raw_text,
            db=ctx.db,
            settings=ctx.settings,
            ocr_confidence=state.get("ocr_confidence"),
        )
        return {
            "field_exceptions": [e.model_dump() for e in field_exc],
            "computed_subtotal": str(comp_sub) if comp_sub is not None else None,
            "computed_total": str(comp_tot) if comp_tot is not None else None,
            "prompt_injection_signals": inj_signals,
            "trace": _append_trace(
                state,
                "VALIDATE",
                "ok",
                t0,
                {
                    "field_exception_count": len(field_exc),
                    "vendor_found": vendor_lookup is not None,
                    "injection_signals": len(inj_signals),
                },
            ),
        }

    def node_match_po(state: InvoiceWorkflowState) -> InvoiceWorkflowState:
        t0 = time.perf_counter()
        extracted = ExtractedInvoiceSchema.model_validate(state.get("extracted_data") or {})
        # Read-only PO lookup tool telemetry
        po_preview = (
            lookup_purchase_order(ctx.db, extracted.po_number)
            if ctx.db is not None and extracted.po_number
            else None
        )
        po_match, po_exc = match_purchase_order(extracted=extracted, db=ctx.db, settings=ctx.settings)
        return {
            "po_match": po_match.model_dump(),
            "po_exceptions": [e.model_dump() for e in po_exc],
            "trace": _append_trace(
                state,
                "MATCH_PURCHASE_ORDER",
                "ok",
                t0,
                {"po_found": po_preview is not None, "po_exception_count": len(po_exc)},
            ),
        }

    def node_check_duplicates(state: InvoiceWorkflowState) -> InvoiceWorkflowState:
        t0 = time.perf_counter()
        extracted = ExtractedInvoiceSchema.model_validate(state.get("extracted_data") or {})
        dups, dup_exc = check_duplicate_invoices(
            current_document_id=state["document_id"],
            sha256=state.get("sha256", ""),
            extracted=extracted,
            db=ctx.db,
        )
        return {
            "duplicates": [d.model_dump() for d in dups],
            "duplicate_exceptions": [e.model_dump() for e in dup_exc],
            "trace": _append_trace(
                state,
                "CHECK_DUPLICATES",
                "ok",
                t0,
                {"duplicate_matches": len(dups)},
            ),
        }

    def node_assess_exceptions(state: InvoiceWorkflowState) -> InvoiceWorkflowState:
        t0 = time.perf_counter()
        field_exc = [ValidationExceptionItem.model_validate(e) for e in state.get("field_exceptions") or []]
        po_exc = [ValidationExceptionItem.model_validate(e) for e in state.get("po_exceptions") or []]
        dup_exc = [ValidationExceptionItem.model_validate(e) for e in state.get("duplicate_exceptions") or []]
        po_match = POMatchResult.model_validate(state.get("po_match") or {})
        dups = [DuplicateMatch.model_validate(d) for d in state.get("duplicates") or []]

        from decimal import Decimal

        sub_val = state.get("computed_subtotal")
        tot_val = state.get("computed_total")
        comp_sub = Decimal(sub_val) if sub_val is not None else None
        comp_tot = Decimal(tot_val) if tot_val is not None else None

        validation = assemble_validation_result(
            field_exceptions=field_exc,
            po_match=po_match,
            po_exceptions=po_exc,
            duplicates=dups,
            dup_exceptions=dup_exc,
            computed_subtotal=comp_sub,
            computed_total=comp_tot,
            injection_signals=list(state.get("prompt_injection_signals") or []),
        )
        needs_review = validation.recommended_action != "READY_FOR_APPROVAL"
        reason = None
        if needs_review:
            codes = ", ".join(sorted({e.code for e in validation.exceptions}))
            reason = f"Routed to human review due to: {codes or 'uncertain extraction'}."
        return {
            "validation_result": validation.model_dump(),
            "needs_human_review": needs_review,
            "human_review_reason": reason,
            "trace": _append_trace(
                state,
                "ASSESS_EXCEPTIONS",
                "ok",
                t0,
                {
                    "is_valid": validation.is_valid,
                    "highest_severity": validation.highest_severity,
                    "recommended_action": validation.recommended_action,
                    "needs_human_review": needs_review,
                },
            ),
        }

    def route_after_assess(state: InvoiceWorkflowState) -> Literal["HUMAN_REVIEW", "FINALIZE"]:
        if state.get("needs_human_review", True):
            return "HUMAN_REVIEW"
        return "FINALIZE"

    def node_human_review(state: InvoiceWorkflowState) -> InvoiceWorkflowState:
        """Explicit human-review routing node. Never auto-approves or executes payments."""
        t0 = time.perf_counter()
        return {
            "final_status": "NEEDS_HUMAN_REVIEW",
            "trace": _append_trace(
                state,
                "HUMAN_REVIEW",
                "routed",
                t0,
                {"reason": state.get("human_review_reason", "Requires human verification")},
            ),
        }

    def node_finalize(state: InvoiceWorkflowState) -> InvoiceWorkflowState:
        """Finalize workflow run. Clean invoices await human approval; AI never approves."""
        t0 = time.perf_counter()
        if state.get("error_message") and not state.get("extraction_succeeded"):
            status = "FAILED"
        elif state.get("needs_human_review"):
            status = "NEEDS_HUMAN_REVIEW"
        else:
            # Even zero-exception invoices require explicit human sign-off — never auto-approved!
            status = "READY_FOR_APPROVAL"

        return {
            "final_status": status,
            "trace": _append_trace(state, "FINALIZE", "ok", t0, {"final_status": status}),
        }

    builder: StateGraph[InvoiceWorkflowState] = StateGraph(InvoiceWorkflowState)
    builder.add_node("INGEST", node_ingest)
    builder.add_node("EXTRACT", node_extract)
    builder.add_node("VALIDATE", node_validate)
    builder.add_node("MATCH_PURCHASE_ORDER", node_match_po)
    builder.add_node("CHECK_DUPLICATES", node_check_duplicates)
    builder.add_node("ASSESS_EXCEPTIONS", node_assess_exceptions)
    builder.add_node("HUMAN_REVIEW", node_human_review)
    builder.add_node("FINALIZE", node_finalize)

    builder.add_edge(START, "INGEST")
    builder.add_conditional_edges("INGEST", route_after_ingest, {"EXTRACT": "EXTRACT", "FINALIZE": "FINALIZE"})
    builder.add_conditional_edges(
        "EXTRACT",
        route_after_extract,
        {"VALIDATE": "VALIDATE", "EXTRACT": "EXTRACT", "FINALIZE": "FINALIZE"},
    )
    builder.add_edge("VALIDATE", "MATCH_PURCHASE_ORDER")
    builder.add_edge("MATCH_PURCHASE_ORDER", "CHECK_DUPLICATES")
    builder.add_edge("CHECK_DUPLICATES", "ASSESS_EXCEPTIONS")
    builder.add_conditional_edges(
        "ASSESS_EXCEPTIONS",
        route_after_assess,
        {"HUMAN_REVIEW": "HUMAN_REVIEW", "FINALIZE": "FINALIZE"},
    )
    builder.add_edge("HUMAN_REVIEW", "FINALIZE")
    builder.add_edge("FINALIZE", END)

    sqlite_conn: sqlite3.Connection | None = None
    if use_sqlite_checkpoint:
        cp_path = ctx.settings.checkpoint_path
        cp_path.parent.mkdir(parents=True, exist_ok=True)
        sqlite_conn = sqlite3.connect(str(cp_path), check_same_thread=False)
        checkpointer: Any = SqliteSaver(sqlite_conn)
        checkpointer.setup()
    else:
        checkpointer = MemorySaver()

    graph = builder.compile(checkpointer=checkpointer)
    return graph, sqlite_conn


def run_invoice_workflow(
    document_id: str,
    filename: str,
    provider_name: str,
    db: Session | None,
    settings: Settings | None = None,
    raw_bytes: bytes | None = None,
    pre_ingested: IngestedDocument | None = None,
    provider_override: ExtractionProvider | None = None,
    persist_files: bool = True,
    use_sqlite_checkpoint: bool = True,
    max_retries: int | None = None,
    timeout_s: float = 45.0,
) -> tuple[InvoiceWorkflowState, IngestedDocument | None]:
    """Execute the complete bounded LangGraph workflow and return final state + ingested doc."""
    cfg = settings or get_settings()
    ctx = WorkflowRuntimeContext(
        db=db,
        settings=cfg,
        raw_bytes=raw_bytes,
        pre_ingested=pre_ingested,
        provider_override=provider_override,
        persist_files=persist_files,
    )
    graph, sqlite_conn = build_invoice_workflow(ctx, use_sqlite_checkpoint=use_sqlite_checkpoint)
    try:
        initial: InvoiceWorkflowState = {
            "document_id": document_id,
            "filename": filename,
            "provider_name": provider_name,
            "max_retries": cfg.workflow_max_retries if max_retries is None else max_retries,
            "timeout_s": timeout_s,
            "trace": [],
        }
        config = {"configurable": {"thread_id": document_id}}
        final_state: InvoiceWorkflowState = graph.invoke(initial, config=config)
        return final_state, ctx.ingested
    finally:
        if sqlite_conn is not None:
            sqlite_conn.close()
