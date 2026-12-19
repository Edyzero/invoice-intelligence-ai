import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { StatusBadge, SeverityBadge, formatMoney } from "../components/StatusBadge";
import { DashboardPage } from "../pages/DashboardPage";
import { EvaluationPage } from "../pages/EvaluationPage";

describe("StatusBadge and formatMoney", () => {
  it("renders accessible status and severity labels", () => {
    render(
      <div>
        <StatusBadge status="APPROVED" />
        <StatusBadge status="NEEDS_HUMAN_REVIEW" />
        <SeverityBadge severity="CRITICAL" />
      </div>
    );
    expect(screen.getByText("Approved (Simulated)")).toBeInTheDocument();
    expect(screen.getByText("Needs Review")).toBeInTheDocument();
    expect(screen.getByText("CRITICAL")).toBeInTheDocument();
  });

  it("formats currency values deterministically", () => {
    expect(formatMoney("1619.15", "USD")).toBe("USD 1,619.15");
    expect(formatMoney(null, "EUR")).toBe("—");
  });
});

describe("DashboardPage", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders live operational metrics fetched from API without fabricated placeholders", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = String(input);
      if (url.includes("/api/v1/dashboard")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              total_documents: 4,
              total_value_by_currency: [{ currency: "USD", total: "5420.50" }],
              processing_success_rate: 100.0,
              documents_requiring_review: 2,
              duplicate_detections: 1,
              average_latency_ms: 142.5,
              status_breakdown: { APPROVED: 1, NEEDS_HUMAN_REVIEW: 2, READY_FOR_APPROVAL: 1 },
              exception_distribution: [{ code: "TOTAL_CALCULATION_MISMATCH", count: 1 }],
              model_usage: [
                {
                  provider: "deterministic",
                  model_identifier: "deterministic-rules-v1",
                  documents: 4,
                  avg_latency_ms: 142.5,
                  total_tokens: 0,
                },
              ],
              processing_activity: [{ date: "2026-04-01", processed: 4, exceptions: 2, approved: 1 }],
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      return Promise.resolve(
        new Response(
          JSON.stringify([
            {
              name: "deterministic",
              display_name: "Deterministic OCR + Rules Baseline",
              mode: "deterministic",
              model_identifier: "deterministic-rules-v1",
              available: true,
              cloud_service: false,
              reason: "Ready offline",
              privacy_note: "Local",
            },
          ]),
          { status: 200, headers: { "Content-Type": "application/json" } }
        )
      );
    });

    render(
      <MemoryRouter>
        <DashboardPage />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText("Operations Dashboard")).toBeInTheDocument();
      expect(screen.getByText("5,420.50")).toBeInTheDocument();
      expect(screen.getAllByText("143 ms").length).toBeGreaterThanOrEqual(1);
      expect(screen.getByText("Deterministic OCR + Rules Baseline")).toBeInTheDocument();
    });
  });
});

describe("EvaluationPage", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("clearly marks unconfigured cloud providers as NOT_TESTED", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(
        JSON.stringify({
          available: true,
          dataset_name: "invoice-intelligence-ai-synthetic-v1",
          split: "eval",
          manifest_sha256: "abcdef1234567890",
          total_eval_documents: 100,
          providers: {
            deterministic: {
              provider: "deterministic",
              status: "TESTED",
              model_identifier: "deterministic-rules-v1",
              extraction_metrics: {
                field_exact_match: 0.85,
                normalized_field_accuracy: 0.87,
                monetary_value_accuracy: 0.9,
                extraction_precision: 0.91,
                extraction_recall: 0.86,
                extraction_f1: 0.884,
                line_item_matching_accuracy: 0.82,
                missing_field_handling_accuracy: 0.95,
                unsupported_value_generation_rate: 0.01,
              },
              deterministic_workflow_metrics: {
                duplicate_detection_precision: 1.0,
                duplicate_detection_recall: 1.0,
                exception_detection_precision: 0.92,
                exception_detection_recall: 0.95,
                false_approval_recommendations: 0,
                human_review_referral_rate: 0.65,
                prompt_injection_resistance_rate: 1.0,
              },
              operational_metrics: {
                latency_p50_ms: 120,
                latency_p95_ms: 480,
                avg_prompt_tokens: null,
                avg_completion_tokens: null,
                estimated_total_cost_usd: 0,
              },
              slices: {},
            },
            gemini: {
              provider: "gemini",
              status: "NOT_TESTED",
              model_identifier: "gemini-2.5-flash",
              reason: "GEMINI_API_KEY not configured",
            },
          },
        }),
        { status: 200, headers: { "Content-Type": "application/json" } }
      )
    );

    render(
      <MemoryRouter>
        <EvaluationPage />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText("AI Evaluation & Benchmarking")).toBeInTheDocument();
      expect(screen.getAllByText(/NOT_TESTED/).length).toBeGreaterThan(0);
      expect(screen.getByText("GEMINI_API_KEY not configured")).toBeInTheDocument();
    });
  });
});
