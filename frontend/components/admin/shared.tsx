"use client";

import { useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { AlertCircle, Check, Copy, KeyRound, Loader2, MoreVertical } from "lucide-react";
import { Button } from "@/components/shared/Button";
import { InfoBadge } from "@/components/shared/InfoBadge";
import { cn } from "@/lib/utils";
import { useFloatingPanel } from "@/hooks/useFloatingPanel";
import { ROLE_LABELS, type UserRole } from "@/services/me";

/** Table styling shared by the admin tabs (same look as the workspace tables). */
export const TABLE_CLASS = "w-full text-left border-collapse";
export const THEAD_CLASS = "text-xs text-muted-foreground uppercase bg-gray-50/50";
export const TH_CLASS = "px-4 py-3 font-semibold border-b border-border/40 whitespace-nowrap";
export const TD_CLASS = "px-4 py-3 text-sm align-middle";
export const ROW_CLASS = "hover:bg-gray-50/50 transition-colors";

export function RoleBadge({ role }: { role: UserRole }) {
  return (
    <InfoBadge className={role === "ADMIN" ? undefined : "bg-slate-100 text-slate-700"}>
      {ROLE_LABELS[role] || role}
    </InfoBadge>
  );
}

export function StatusBadge({ active }: { active: boolean }) {
  return (
    <InfoBadge className={active ? "bg-verified-bg text-verified" : "bg-unverified-bg text-unverified"}>
      {active ? "Active" : "Deactivated"}
    </InfoBadge>
  );
}

export function LoadingRow({ label }: { label: string }) {
  return (
    <div className="flex items-center gap-3 p-6 text-slate-500">
      <Loader2 className="h-5 w-5 animate-spin motion-reduce:animate-none" />
      <span className="text-sm">{label}</span>
    </div>
  );
}

export function ErrorBanner({ children }: { children: ReactNode }) {
  return (
    <div role="alert" className="flex items-center gap-2 rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700">
      <AlertCircle className="h-4 w-4 shrink-0" />
      <span>{children}</span>
    </div>
  );
}

/** "12 Oct 2026, 14:05", or a dash. */
export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "—";
  return date.toLocaleString(undefined, {
    year: "numeric", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit",
  });
}

/**
 * A temporary password, shown once: after "Add faculty" and "Reset
 * password". It exists only in this dialog — closing it loses it for good.
 */
export function TemporaryPassword({ email, password }: { email: string; password: string }) {
  const [copied, setCopied] = useState(false);
  const [copyFailed, setCopyFailed] = useState(false);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(password);
      setCopied(true);
      setCopyFailed(false);
    } catch {
      setCopyFailed(true);
    }
  };

  return (
    <div className="space-y-3">
      <div className="flex items-start gap-3">
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-primary/10 text-primary">
          <KeyRound className="h-5 w-5" />
        </div>
        <p className="text-sm text-gray-600">
          Temporary password for <span className="font-semibold text-foreground">{email}</span>. It is
          shown only now and cannot be shown again.
        </p>
      </div>

      <div className="flex items-center gap-2 rounded-xl border border-border/60 bg-slate-50 p-3">
        <code className="min-w-0 flex-1 select-all break-all font-mono text-base text-foreground">
          {password}
        </code>
        <Button type="button" variant="outline" size="sm" onClick={copy} className="shrink-0 bg-white">
          {copied ? <Check className="h-4 w-4" /> : <Copy className="h-4 w-4" />}
          {copied ? "Copied" : "Copy"}
        </Button>
      </div>
      {copyFailed && (
        <p className="text-xs text-red-600">Could not copy. Select the password and copy it by hand.</p>
      )}

      <p className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs font-medium text-amber-700">
        Share it securely; they must change it on first login.
      </p>
    </div>
  );
}

export interface RowMenuItem {
  label: string;
  icon: ReactNode;
  onSelect: () => void;
  /** Shown as a tooltip; a disabled item needs one to say why */
  disabledReason?: string;
  danger?: boolean;
}

const MENU_ITEM_HEIGHT = 40;

/** The ⋮ menu of a table row. Portalled to <body>, so the table's
 * horizontal scrolling never clips it. */
export function RowMenu({ label, items }: { label: string; items: RowMenuItem[] }) {
  const { triggerRef, panelRef, open, style, toggle, close } = useFloatingPanel({
    panelHeight: items.length * MENU_ITEM_HEIGHT + 10,
    panelWidth: 200,
  });

  return (
    <>
      <button
        ref={triggerRef}
        type="button"
        onClick={toggle}
        onKeyDown={(e) => {
          if (e.key === "Escape" && open) {
            e.preventDefault();
            close();
          }
        }}
        aria-label={label}
        aria-haspopup="menu"
        aria-expanded={open}
        className={cn(
          "rounded-md p-1.5 text-gray-500 transition-colors hover:bg-gray-100 hover:text-foreground cursor-pointer",
          "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
          open && "bg-gray-100 text-foreground"
        )}
      >
        <MoreVertical className="h-4 w-4" />
      </button>

      {open &&
        createPortal(
          <div
            ref={panelRef}
            role="menu"
            style={style}
            className="z-[70] overflow-auto rounded-lg border border-gray-200 bg-white py-1 font-body shadow-xl animate-fade-in"
          >
            {items.map((item) => (
              <button
                key={item.label}
                type="button"
                role="menuitem"
                // aria-disabled, not disabled: a disabled button shows no tooltip
                aria-disabled={Boolean(item.disabledReason)}
                title={item.disabledReason}
                onClick={() => {
                  if (item.disabledReason) return;
                  close();
                  item.onSelect();
                }}
                className={cn(
                  "flex w-full items-center gap-2.5 px-3 py-2 text-left text-sm transition-colors",
                  item.disabledReason
                    ? "cursor-not-allowed text-gray-400"
                    : item.danger
                      ? "cursor-pointer text-red-600 hover:bg-red-50"
                      : "cursor-pointer text-foreground hover:bg-secondary-bg"
                )}
              >
                {item.icon}
                {item.label}
              </button>
            ))}
          </div>,
          document.body
        )}
    </>
  );
}
