import type { ReactNode } from "react";
import { BadgeAlert, BadgeCheck, ChevronRight } from "lucide-react";
import { cn } from "@/lib/utils";

export interface ChecklistItem {
  key: string;
  label: string;
  verified: boolean;
  /** "Verified · name, date" details, when verified */
  detail?: string;
  /** The link or button to the item's review */
  action: ReactNode;
}

/**
 * "Course policy · Question paper · Marks" (T2.4): what must be verified, in
 * order, before attainment can be generated — each with its review.
 */
export function VerificationChecklist({ items }: { items: ChecklistItem[] }) {
  return (
    <ol aria-label="Verification checklist" className="flex flex-col gap-2 rounded-xl border border-border/40 bg-white p-3 sm:flex-row sm:items-stretch">
      {items.map((item, index) => (
        <li key={item.key} className="flex flex-1 items-center gap-3 rounded-lg px-3 py-2">
          {index > 0 && <ChevronRight aria-hidden className="hidden h-4 w-4 shrink-0 text-slate-300 sm:-ml-5 sm:mr-1 sm:block" />}
          <span
            className={cn(
              "flex h-8 w-8 shrink-0 items-center justify-center rounded-full",
              item.verified ? "bg-verified-bg text-verified" : "bg-unverified-bg text-unverified"
            )}
          >
            {item.verified ? <BadgeCheck className="h-4 w-4" /> : <BadgeAlert className="h-4 w-4" />}
          </span>
          <div className="min-w-0 flex-1">
            <p className="text-sm font-semibold text-foreground">{item.label}</p>
            <p className={cn("truncate text-xs", item.verified ? "text-verified" : "text-muted-foreground")}>
              {item.verified ? `Verified${item.detail ? ` · ${item.detail}` : ""}` : "Not verified"}
            </p>
          </div>
          <div className="shrink-0">{item.action}</div>
        </li>
      ))}
    </ol>
  );
}
