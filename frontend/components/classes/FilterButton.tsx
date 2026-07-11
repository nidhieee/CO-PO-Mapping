"use client";

import { useState, useRef, useEffect } from "react";
import { SlidersHorizontal, Check } from "lucide-react";
import { cn } from "@/lib/utils";
import type { SortOption, SortOptionItem } from "@/types/classes";

const SORT_OPTIONS: SortOptionItem[] = [
  { value: "updated-desc", label: "Recently Updated" },
  { value: "updated-asc", label: "Oldest Updated" },
  { value: "name-asc", label: "Name (A → Z)" },
  { value: "name-desc", label: "Name (Z → A)" },
  { value: "strength-desc", label: "Strength (High → Low)" },
  { value: "strength-asc", label: "Strength (Low → High)" },
];

interface FilterButtonProps {
  value: SortOption;
  onChange: (value: SortOption) => void;
}

export function FilterButton({ value, onChange }: FilterButtonProps) {
  const [open, setOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);

  // Close on outside click
  useEffect(() => {
    if (!open) return;
    function handleClick(e: MouseEvent) {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    }
    document.addEventListener("mousedown", handleClick);
    return () => document.removeEventListener("mousedown", handleClick);
  }, [open]);

  // Close on Escape
  useEffect(() => {
    if (!open) return;
    function handleKey(e: KeyboardEvent) {
      if (e.key === "Escape") setOpen(false);
    }
    document.addEventListener("keydown", handleKey);
    return () => document.removeEventListener("keydown", handleKey);
  }, [open]);

  const currentLabel = SORT_OPTIONS.find((o) => o.value === value)?.label ?? "Sort";

  return (
    <div className="relative" ref={containerRef}>
      <button
        onClick={() => setOpen(!open)}
        className={cn(
          "inline-flex items-center gap-2 rounded-full border px-3.5 py-2.5 text-sm font-medium transition-all duration-200",
          "min-h-[44px] min-w-[44px] cursor-pointer select-none",
          "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary",
          open
            ? "border-primary/40 bg-primary/5 text-primary"
            : "border-border/60 bg-white text-foreground hover:border-border hover:bg-secondary-bg"
        )}
        aria-label={`Sort by: ${currentLabel}`}
        aria-expanded={open}
        aria-haspopup="listbox"
      >
        <SlidersHorizontal className="h-4 w-4" />
        <span className="hidden sm:inline">{currentLabel}</span>
      </button>

      {/* Dropdown */}
      {open && (
        <div
          className="absolute right-0 top-full z-30 mt-2 w-56 origin-top-right rounded-xl border border-border/40 bg-white py-1.5 shadow-lg animate-fade-in"
          role="listbox"
          aria-label="Sort options"
        >
          {SORT_OPTIONS.map((option) => (
            <button
              key={option.value}
              role="option"
              aria-selected={value === option.value}
              className={cn(
                "flex w-full items-center justify-between px-4 py-2.5 text-left text-sm transition-colors cursor-pointer",
                value === option.value
                  ? "bg-primary/5 text-primary font-medium"
                  : "text-foreground hover:bg-secondary-bg"
              )}
              onClick={() => {
                onChange(option.value);
                setOpen(false);
              }}
            >
              <span>{option.label}</span>
              {value === option.value && (
                <Check className="h-4 w-4 text-primary" />
              )}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
