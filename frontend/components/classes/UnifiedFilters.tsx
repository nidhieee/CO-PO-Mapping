"use client";

import { useState, useRef, useEffect } from "react";
import { Filter } from "lucide-react";
import { cn } from "@/lib/utils";
import { CustomSelect } from "@/components/shared/CustomSelect";

interface UnifiedFiltersProps {
  yearFilter: string;
  setYearFilter: (val: string) => void;
  streamFilter: string;
  setStreamFilter: (val: string) => void;
}

const YEAR_OPTIONS = [
  { value: "All Years", label: "All Years" },
  { value: "2024-25", label: "2024-25" },
  { value: "2023-24", label: "2023-24" },
  { value: "2025-26", label: "2025-26" },
];

const STREAM_OPTIONS = [
  { value: "All Streams", label: "All Streams" },
  { value: "BTech CE", label: "BTech CE" },
  { value: "BTech AIDS", label: "BTech AIDS" },
  { value: "MBA Tech", label: "MBA Tech" },
];

export function UnifiedFilters({
  yearFilter,
  setYearFilter,
  streamFilter,
  setStreamFilter,
}: UnifiedFiltersProps) {
  const [open, setOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const handleOutsideClick = (e: MouseEvent) => {
      if (open && menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    const handleEscape = (e: KeyboardEvent) => {
      if (open && e.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", handleOutsideClick);
    document.addEventListener("keydown", handleEscape);
    return () => {
      document.removeEventListener("mousedown", handleOutsideClick);
      document.removeEventListener("keydown", handleEscape);
    };
  }, [open]);

  const hasActiveFilters =
    yearFilter !== "All Years" || streamFilter !== "All Streams";

  return (
    <div className="relative" ref={menuRef}>
      <button
        onClick={() => setOpen(!open)}
        className={cn(
          "inline-flex items-center gap-2 rounded-lg border px-4 py-2 text-sm font-medium transition-colors duration-200 min-h-[44px]",
          open
            ? "border-[#890000]/40 bg-[#890000]/5 text-[#890000]"
            : "border-[#890000]/40 bg-white text-gray-700 hover:bg-gray-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#890000]"
        )}
        aria-expanded={open}
      >
        <Filter className="h-4 w-4" />
        Filters
        {hasActiveFilters && (
          <span className="flex h-4 w-4 items-center justify-center rounded-full bg-[#890000] text-[9px] font-bold text-white">
            {[yearFilter !== "All Years", streamFilter !== "All Streams"].filter(Boolean).length}
          </span>
        )}
      </button>

      {open && (
        <div className="absolute right-0 top-full z-50 mt-2 w-64 rounded-xl border border-border/40 bg-white p-4 shadow-xl animate-fade-in font-body">
          <div className="space-y-4">
            <div>
              <label className="mb-1.5 block text-xs font-semibold uppercase tracking-wider text-gray-500">
                Academic Year
              </label>
              <CustomSelect
                value={yearFilter || "All Years"}
                onChange={setYearFilter}
                options={YEAR_OPTIONS}
              />
            </div>

            <div>
              <label className="mb-1.5 block text-xs font-semibold uppercase tracking-wider text-gray-500">
                Stream
              </label>
              <CustomSelect
                value={streamFilter || "All Streams"}
                onChange={setStreamFilter}
                options={STREAM_OPTIONS}
              />
            </div>
          </div>

          <div className="mt-4 pt-4 border-t border-border/40">
            <button
              onClick={() => {
                setYearFilter("All Years");
                setStreamFilter("All Streams");
              }}
              className="w-full rounded-lg border border-[#890000]/20 bg-[#890000]/5 px-4 py-2 text-sm font-medium text-[#890000] transition-colors hover:bg-[#890000] hover:text-white hover:border-[#890000] cursor-pointer"
            >
              Clear Filters
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
