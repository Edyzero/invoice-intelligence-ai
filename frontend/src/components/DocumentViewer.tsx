import { useEffect, useState } from "react";
import clsx from "clsx";
import { ChevronLeft, ChevronRight, Eye, EyeOff, RotateCcw, ZoomIn, ZoomOut } from "lucide-react";
import { apiUrl } from "../api/client";
import type { DocumentPage, FieldEvidence } from "../types/api";

interface DocumentViewerProps {
  pages: DocumentPage[];
  evidence: FieldEvidence[];
  activeField: string | null;
  onSelectField?: (field: string) => void;
}

export function DocumentViewer({
  pages,
  evidence,
  activeField,
  onSelectField,
}: DocumentViewerProps) {
  const [pageIndex, setPageIndex] = useState(0);
  const [zoom, setZoom] = useState(100);
  const [showOverlay, setShowOverlay] = useState(true);

  // Jump automatically to the page containing the active field's evidence
  useEffect(() => {
    if (!activeField) return;
    const match = evidence.find((e) => e.field === activeField && e.bbox);
    if (match && match.page_number >= 1 && match.page_number <= pages.length) {
      setPageIndex(match.page_number - 1);
    }
  }, [activeField, evidence, pages.length]);

  const currentPage = pages[pageIndex];
  if (!currentPage) {
    return (
      <div className="flex h-96 items-center justify-center rounded-lg border border-dashed border-slate-300 bg-white text-sm text-slate-500">
        No rendered document pages available.
      </div>
    );
  }

  const pageEvidence = evidence.filter(
    (e) => e.page_number === currentPage.page_number && Array.isArray(e.bbox) && e.bbox.length === 4
  );

  return (
    <div className="flex h-full flex-col overflow-hidden rounded-lg border border-slate-200 bg-white">
      {/* Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-slate-50 px-3 py-2 text-xs">
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => setPageIndex((i) => Math.max(0, i - 1))}
            disabled={pageIndex === 0}
            className="rounded border border-slate-200 bg-white p-1 text-slate-700 hover:bg-slate-100 disabled:opacity-40"
            aria-label="Previous page"
          >
            <ChevronLeft className="h-4 w-4" />
          </button>
          <span className="px-1.5 font-medium text-slate-700 tabular-nums">
            Page {currentPage.page_number} / {pages.length}
          </span>
          <button
            type="button"
            onClick={() => setPageIndex((i) => Math.min(pages.length - 1, i + 1))}
            disabled={pageIndex >= pages.length - 1}
            className="rounded border border-slate-200 bg-white p-1 text-slate-700 hover:bg-slate-100 disabled:opacity-40"
            aria-label="Next page"
          >
            <ChevronRight className="h-4 w-4" />
          </button>

          {currentPage.ocr_used && (
            <span className="ml-2 rounded bg-blue-50 px-2 py-0.5 text-[11px] font-medium text-blue-700">
              OCR{currentPage.ocr_confidence != null ? ` ${currentPage.ocr_confidence.toFixed(0)}%` : ""}
            </span>
          )}
          {currentPage.rotation_applied !== 0 && (
            <span className="rounded bg-teal-50 px-2 py-0.5 text-[11px] font-medium text-teal-700">
              Normalized {currentPage.rotation_applied}°
            </span>
          )}
        </div>

        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => setZoom((z) => Math.max(50, z - 20))}
            className="rounded border border-slate-200 bg-white p-1 text-slate-700 hover:bg-slate-100"
            aria-label="Zoom out"
          >
            <ZoomOut className="h-3.5 w-3.5" />
          </button>
          <span className="w-11 text-center font-medium text-slate-700 tabular-nums">{zoom}%</span>
          <button
            type="button"
            onClick={() => setZoom((z) => Math.min(200, z + 20))}
            className="rounded border border-slate-200 bg-white p-1 text-slate-700 hover:bg-slate-100"
            aria-label="Zoom in"
          >
            <ZoomIn className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            onClick={() => setZoom(100)}
            className="rounded border border-slate-200 bg-white p-1 text-slate-700 hover:bg-slate-100"
            aria-label="Reset zoom"
            title="Reset zoom"
          >
            <RotateCcw className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            onClick={() => setShowOverlay((s) => !s)}
            className={clsx(
              "ml-1 inline-flex items-center gap-1 rounded border px-2 py-1 font-medium transition-colors",
              showOverlay
                ? "border-teal-600 bg-teal-50 text-teal-800"
                : "border-slate-200 bg-white text-slate-600 hover:bg-slate-100"
            )}
          >
            {showOverlay ? <Eye className="h-3.5 w-3.5" /> : <EyeOff className="h-3.5 w-3.5" />}
            <span>Evidence ({pageEvidence.length})</span>
          </button>
        </div>
      </div>

      {/* Document Canvas */}
      <div className="flex-1 overflow-auto bg-slate-100 p-4">
        <div
          className="relative mx-auto bg-white shadow-sm ring-1 ring-slate-200 transition-all"
          style={{ width: `${zoom}%`, maxWidth: zoom <= 100 ? "100%" : "none" }}
        >
          <img
            src={apiUrl(currentPage.image_url)}
            alt={`Invoice page ${currentPage.page_number}`}
            className="block h-auto w-full select-none"
          />

          {showOverlay &&
            pageEvidence.map((ev) => {
              const [x0, y0, x1, y1] = ev.bbox!;
              const isActive = activeField === ev.field;
              return (
                <button
                  key={`${ev.field}-${ev.page_number}`}
                  type="button"
                  onClick={() => onSelectField?.(ev.field)}
                  title={`${ev.field}: ${ev.source_text || ev.value || ""}`}
                  style={{
                    left: `${x0 * 100}%`,
                    top: `${y0 * 100}%`,
                    width: `${Math.max(0.02, x1 - x0) * 100}%`,
                    height: `${Math.max(0.015, y1 - y0) * 100}%`,
                  }}
                  className={clsx(
                    "absolute rounded-sm border transition-all focus:outline-none focus:ring-2 focus:ring-blue-600",
                    isActive
                      ? "z-20 border-2 border-blue-600 bg-blue-500/20 shadow-sm"
                      : "z-10 border-teal-500/70 bg-teal-400/10 hover:border-blue-600 hover:bg-blue-400/20"
                  )}
                >
                  <span className="sr-only">{ev.field}</span>
                  {isActive && (
                    <span className="pointer-events-none absolute -top-5 left-0 whitespace-nowrap rounded bg-blue-700 px-1.5 py-0.5 text-[10px] font-medium text-white shadow">
                      {ev.field}
                    </span>
                  )}
                </button>
              );
            })}
        </div>
      </div>
    </div>
  );
}
