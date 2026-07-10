"use client";

import { useState, useRef, useEffect } from "react";
import { Filter } from "lucide-react";
import { cn } from "@/lib/utils";

interface UnifiedFiltersProps {
  yearFilter: string;
  setYearFilter: (val: string) => void;
  streamFilter: string;
  setStreamFilter: (val: string) => void;
}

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
      </button>

      {open && (
        <div className="absolute right-0 top-full z-50 mt-2 w-64 rounded-xl border border-border/40 bg-white p-4 shadow-xl animate-fade-in font-body">
          <div className="space-y-4">
            <div>
              <label className="mb-1.5 block text-xs font-semibold uppercase tracking-wider text-gray-500">
                Academic Year
              </label>
              <select
                value={yearFilter || ""}
                onChange={(e) => setYearFilter(e.target.value)}
                className="w-full rounded-lg border border-[#890000]/20 bg-white px-3 py-2 text-sm text-foreground focus:border-[#890000] focus:ring-0 focus:outline-none appearance-none cursor-pointer bg-[url('data:image/svg+xml;charset=US-ASCII,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20width%3D%2216%22%20height%3D%2216%22%20viewBox%3D%220%200%2024%2024%22%20fill%3D%22none%22%20stroke%3D%22%23b1abab%22%20stroke-width%3D%222%22%3E%3Cpath%20d%3D%22m6%209%206%206%206-6%22%2F%3E%3C%2Fsvg%3E')] bg-[length:16px] bg-[right_12px_center] bg-no-repeat pr-10"
              >
                <option value="All Years">All Years</option>
                <option value="2024-25">2024-25</option>
                <option value="2023-24">2023-24</option>
                <option value="2025-26">2025-26</option>
              </select>
            </div>
            
            <div>
              <label className="mb-1.5 block text-xs font-semibold uppercase tracking-wider text-gray-500">
                Stream
              </label>
              <select
                value={streamFilter || ""}
                onChange={(e) => setStreamFilter(e.target.value)}
                className="w-full rounded-lg border border-[#890000]/20 bg-white px-3 py-2 text-sm text-foreground focus:border-[#890000] focus:ring-0 focus:outline-none appearance-none cursor-pointer bg-[url('data:image/svg+xml;charset=US-ASCII,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20width%3D%2216%22%20height%3D%2216%22%20viewBox%3D%220%200%2024%2024%22%20fill%3D%22none%22%20stroke%3D%22%23b1abab%22%20stroke-width%3D%222%22%3E%3Cpath%20d%3D%22m6%209%206%206%206-6%22%2F%3E%3C%2Fsvg%3E')] bg-[length:16px] bg-[right_12px_center] bg-no-repeat pr-10"
              >
                <option value="All Streams">All Streams</option>
                <option value="BTech CE">BTech CE</option>
                <option value="BTech AIDS">BTech AIDS</option>
                <option value="MBA Tech">MBA Tech</option>
              </select>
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
