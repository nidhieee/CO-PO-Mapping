"use client";

import { useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  BadgeCheck,
  Calculator,
  ChevronDown,
  Download,
  History,
  LockOpen,
  Loader2,
  Pencil,
  PencilLine,
  Plus,
  RefreshCw,
  RotateCcw,
  Trash2,
  Upload,
  type LucideIcon,
} from "lucide-react";
import { Card } from "@/components/shared/Card";
import { Button } from "@/components/shared/Button";
import { cn } from "@/lib/utils";
import { ApiError } from "@/services/apiClient";
import * as auditApi from "@/services/audit";
import type { AuditEntry } from "@/services/audit";

interface HistoryPanelProps {
  /** Whose history: a class (with everything in it) or one assessment. */
  scope: "class" | "assessment";
  /** The class / assessment UUID. */
  id: string;
  /** Change it after a change made on the page: an open panel reads the entries again */
  refreshKey?: number;
}

/** Icon and tint per kind of action, by the part after the dot. */
const ACTION_STYLES: Record<string, { icon: LucideIcon; className: string }> = {
  create: { icon: Plus, className: "bg-emerald-50 text-emerald-700" },
  update: { icon: Pencil, className: "bg-slate-100 text-slate-600" },
  delete: { icon: Trash2, className: "bg-red-50 text-red-600" },
  upload: { icon: Upload, className: "bg-blue-50 text-blue-700" },
  extract: { icon: Upload, className: "bg-blue-50 text-blue-700" },
  replace: { icon: RefreshCw, className: "bg-amber-50 text-amber-700" },
  verify: { icon: BadgeCheck, className: "bg-[#E6F4EA] text-[#216E39]" },
  reopen: { icon: RotateCcw, className: "bg-slate-100 text-slate-600" },
  unlock: { icon: LockOpen, className: "bg-amber-50 text-amber-700" },
  manual_create: { icon: PencilLine, className: "bg-emerald-50 text-emerald-700" },
  generate: { icon: Calculator, className: "bg-primary/10 text-primary" },
  download: { icon: Download, className: "bg-slate-100 text-slate-600" },
};
const DEFAULT_STYLE = { icon: History, className: "bg-slate-100 text-slate-600" };

function styleFor(action: string) {
  return ACTION_STYLES[action.split(".").pop() ?? ""] ?? DEFAULT_STYLE;
}

/** "just now", "5 min ago", "2 h ago", "3 d ago", then the date. */
function relativeTime(iso: string, now: number): string {
  const then = new Date(iso).getTime();
  if (Number.isNaN(then)) return "";
  const seconds = Math.max(0, Math.floor((now - then) / 1000));
  if (seconds < 60) return "just now";
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours} h ago`;
  const days = Math.floor(hours / 24);
  if (days < 30) return `${days} d ago`;
  return new Date(then).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
}

function exactTime(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? iso : date.toLocaleString();
}

/**
 * "History": what was done to a class or an assessment, newest first, as a
 * compact timeline. Collapsed by default; the entries are read when it is
 * opened (and again each time, so it is never stale).
 */
export function HistoryPanel({ scope, id, refreshKey = 0 }: HistoryPanelProps) {
  const [open, setOpen] = useState(false);
  const [entries, setEntries] = useState<AuditEntry[]>([]);
  const [nextBefore, setNextBefore] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // "Now" as of the last load: what the relative times are measured from
  const [now, setNow] = useState(0);

  const fetchPage = (before?: string | null) =>
    scope === "class" ? auditApi.getClassAudit(id, before) : auditApi.getAssessmentAudit(id, before);

  const loadLatest = async () => {
    if (!id) return;
    setLoading(true);
    setError(null);
    try {
      const page = await fetchPage();
      setEntries(page.items);
      setNextBefore(page.next_before);
      setNow(Date.now());
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not load the history.");
    } finally {
      setLoading(false);
    }
  };

  const loadMore = async () => {
    if (!nextBefore) return;
    setLoadingMore(true);
    setError(null);
    try {
      const page = await fetchPage(nextBefore);
      setEntries((previous) => [...previous, ...page.items]);
      setNextBefore(page.next_before);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not load more of the history.");
    } finally {
      setLoadingMore(false);
    }
  };

  // An open panel follows changes made elsewhere on the page
  const reload = useRef(loadLatest);
  const isOpen = useRef(open);
  useEffect(() => {
    reload.current = loadLatest;
    isOpen.current = open;
  });
  useEffect(() => {
    if (refreshKey > 0 && isOpen.current) void reload.current();
  }, [refreshKey]);

  const toggle = () => {
    const opening = !open;
    setOpen(opening);
    if (opening) void loadLatest();
  };

  const panelId = `history-${scope}-${id}`;

  return (
    <Card className="overflow-hidden">
      <button
        type="button"
        onClick={toggle}
        aria-expanded={open}
        aria-controls={panelId}
        className="flex w-full items-center justify-between gap-4 p-6 text-left"
      >
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-primary/10 text-primary">
            <History className="h-5 w-5" />
          </div>
          <div>
            <h3 className="text-base font-semibold text-foreground">History</h3>
            <p className="text-xs text-muted-foreground">
              {scope === "class"
                ? "Who changed what in this class, and when"
                : "Who changed what in this assessment, and when"}
            </p>
          </div>
        </div>
        <ChevronDown
          className={cn(
            "h-5 w-5 shrink-0 text-muted-foreground transition-transform duration-200 motion-reduce:transition-none",
            open && "rotate-180"
          )}
        />
      </button>

      {open && (
        <div id={panelId} className="border-t border-border/20 px-6 pb-6 pt-4">
          {error && (
            <div className="mb-3 flex items-center gap-2 rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700">
              <AlertCircle className="h-4 w-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {loading && entries.length === 0 ? (
            <div className="flex items-center gap-3 py-2 text-slate-500">
              <Loader2 className="h-5 w-5 animate-spin motion-reduce:animate-none" />
              <span className="text-sm">Loading history...</span>
            </div>
          ) : entries.length === 0 && !error ? (
            <p className="py-2 text-sm text-slate-500">Nothing has been recorded yet.</p>
          ) : (
            <ol className="space-y-1">
              {entries.map((entry, index) => {
                const { icon: Icon, className } = styleFor(entry.action);
                const isLast = index === entries.length - 1;
                return (
                  <li key={entry.id} className="relative flex gap-3 pb-3">
                    {/* The line joining this entry to the next (older) one */}
                    {!isLast && (
                      <span aria-hidden className="absolute left-4 top-8 bottom-0 w-px -translate-x-1/2 bg-border/60" />
                    )}
                    <span
                      className={cn(
                        "relative flex h-8 w-8 shrink-0 items-center justify-center rounded-full",
                        className
                      )}
                    >
                      <Icon className="h-4 w-4" />
                    </span>
                    <div className="min-w-0 flex-1 pt-0.5">
                      <p className="text-sm text-foreground break-words">{entry.summary}</p>
                      <p className="text-xs text-muted-foreground">
                        {entry.actor_name || "System"}
                        {" · "}
                        <time dateTime={entry.occurred_at} title={exactTime(entry.occurred_at)}>
                          {relativeTime(entry.occurred_at, now)}
                        </time>
                      </p>
                    </div>
                  </li>
                );
              })}
            </ol>
          )}

          {nextBefore && (
            <div className="pt-1">
              <Button variant="outline" size="sm" onClick={loadMore} disabled={loadingMore} className="gap-2">
                {loadingMore && <Loader2 className="h-4 w-4 animate-spin motion-reduce:animate-none" />}
                Load more
              </Button>
            </div>
          )}
        </div>
      )}
    </Card>
  );
}
