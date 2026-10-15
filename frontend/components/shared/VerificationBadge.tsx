import { BadgeAlert, BadgeCheck } from "lucide-react";
import { cn } from "@/lib/utils";

interface VerificationBadgeProps {
  /** True once a teacher has marked the course policy / question paper as verified. */
  verified: boolean;
  /** Who verified it. */
  name?: string | null;
  /** When it was verified (ISO timestamp). */
  date?: string | null;
  className?: string;
}

function formatDate(iso: string): string {
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) return iso.slice(0, 10);
  return parsed.toLocaleDateString("en-US", { year: "numeric", month: "short", day: "numeric" });
}

/**
 * The one "has a teacher checked this?" badge, used on the course policy
 * panel and the question paper card: green BadgeCheck = verified, grey
 * BadgeAlert = not verified.
 */
/** "Name, Oct 15, 2026": who verified it and when, as the badge shows it. */
export function verificationDetails(name?: string | null, date?: string | null): string {
  return [name, date ? formatDate(date) : null].filter(Boolean).join(", ");
}

export function VerificationBadge({ verified, name, date, className }: VerificationBadgeProps) {
  const details = verificationDetails(name, date);

  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold",
        verified ? "bg-verified-bg text-verified" : "bg-unverified-bg text-unverified",
        className
      )}
    >
      {verified ? (
        <BadgeCheck className="h-3.5 w-3.5 shrink-0" />
      ) : (
        <BadgeAlert className="h-3.5 w-3.5 shrink-0" />
      )}
      {verified ? (details ? `Verified · ${details}` : "Verified") : "Not verified"}
    </span>
  );
}
