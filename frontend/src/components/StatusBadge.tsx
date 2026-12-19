import clsx from "clsx";

const STATUS_STYLES: Record<string, string> = {
  APPROVED: "bg-emerald-50 text-emerald-800 border-emerald-200",
  READY_FOR_APPROVAL: "bg-teal-50 text-teal-800 border-teal-200",
  NEEDS_HUMAN_REVIEW: "bg-amber-50 text-amber-800 border-amber-200",
  REJECTED: "bg-rose-50 text-rose-800 border-rose-200",
  FAILED: "bg-red-100 text-red-900 border-red-300",
  PROCESSING: "bg-blue-50 text-blue-800 border-blue-200",
};

const SEVERITY_STYLES: Record<string, string> = {
  NONE: "bg-slate-100 text-slate-600 border-slate-200",
  LOW: "bg-sky-50 text-sky-800 border-sky-200",
  MEDIUM: "bg-amber-50 text-amber-800 border-amber-200",
  HIGH: "bg-orange-50 text-orange-800 border-orange-200",
  CRITICAL: "bg-rose-100 text-rose-900 border-rose-300",
};

const STATUS_LABELS: Record<string, string> = {
  APPROVED: "Approved (Simulated)",
  READY_FOR_APPROVAL: "Ready for Approval",
  NEEDS_HUMAN_REVIEW: "Needs Review",
  REJECTED: "Rejected",
  FAILED: "Failed",
  PROCESSING: "Processing",
};

export function StatusBadge({ status }: { status: string }) {
  return (
    <span
      className={clsx(
        "inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium whitespace-nowrap",
        STATUS_STYLES[status] || "bg-slate-100 text-slate-700 border-slate-200"
      )}
    >
      {STATUS_LABELS[status] || status.replace(/_/g, " ")}
    </span>
  );
}

export function SeverityBadge({ severity }: { severity: string }) {
  return (
    <span
      className={clsx(
        "inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-semibold tracking-wide whitespace-nowrap",
        SEVERITY_STYLES[severity] || SEVERITY_STYLES.NONE
      )}
    >
      {severity}
    </span>
  );
}

export function formatMoney(amount: string | null | undefined, currency?: string | null): string {
  if (!amount) return "—";
  const num = Number(amount);
  if (Number.isNaN(num)) return `${currency ? `${currency} ` : ""}${amount}`;
  const formatted = num.toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  return `${currency || "USD"} ${formatted}`;
}
