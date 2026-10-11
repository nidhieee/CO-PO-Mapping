"use client";

import { useState, useId } from "react";
import { createPortal } from "react-dom";
import { CalendarDays, ChevronLeft, ChevronRight } from "lucide-react";
import { cn } from "@/lib/utils";
import { useFloatingPanel } from "@/hooks/useFloatingPanel";

// Tallest calendar layout (6 week rows + header + "Today"), used to decide flipping
const PANEL_HEIGHT = 348;
const PANEL_WIDTH = 288;

interface CustomDatePickerProps {
  id?: string;
  name?: string;
  label?: string;
  required?: boolean;
  value?: string; // "YYYY-MM-DD"
  onChange?: (value: string) => void;
  placeholder?: string;
  error?: string;
  className?: string;
  min?: string; // "YYYY-MM-DD"
  max?: string; // "YYYY-MM-DD"
}

const MONTH_NAMES = [
  "January", "February", "March", "April", "May", "June",
  "July", "August", "September", "October", "November", "December",
];
const DAY_NAMES = ["Su", "Mo", "Tu", "We", "Th", "Fr", "Sa"];

function parseDate(dateStr: string | undefined): Date | null {
  if (!dateStr) return null;
  const d = new Date(dateStr + "T00:00:00");
  return isNaN(d.getTime()) ? null : d;
}

function formatDisplay(dateStr: string | undefined): string {
  const d = parseDate(dateStr);
  if (!d) return "";
  return d.toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" });
}

function toYYYYMMDD(d: Date): string {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

export function CustomDatePicker({
  id,
  name,
  label,
  required,
  value,
  onChange,
  placeholder = "Select a date",
  error,
  className,
  min,
  max,
}: CustomDatePickerProps) {
  const uid = useId();
  const pickerId = id ?? uid;

  const today = new Date();
  const selected = parseDate(value);
  const minDate = parseDate(min);
  const maxDate = parseDate(max);

  // Panel is portalled to <body> with fixed positioning (flips upward when
  // needed), so a scrolling modal body can never clip it
  const { triggerRef, panelRef, open, style: panelStyle, toggle, close } = useFloatingPanel({
    panelHeight: PANEL_HEIGHT,
    panelWidth: PANEL_WIDTH,
  });
  const [viewYear, setViewYear] = useState(selected?.getFullYear() ?? today.getFullYear());
  const [viewMonth, setViewMonth] = useState(selected?.getMonth() ?? today.getMonth());
  const [yearSelectMode, setYearSelectMode] = useState(false);
  const [prevValue, setPrevValue] = useState(value);

  // Sync view when value changes externally
  if (value !== prevValue) {
    setPrevValue(value);
    if (selected) {
      setViewYear(selected.getFullYear());
      setViewMonth(selected.getMonth());
    }
  }

  const closePanel = () => {
    close();
    setYearSelectMode(false);
  };

  // Escape closes the calendar (and only the calendar, not the surrounding modal)
  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Escape" && open) {
      e.preventDefault();
      closePanel();
    }
  };

  // Build calendar grid
  const firstDay = new Date(viewYear, viewMonth, 1).getDay();
  const daysInMonth = new Date(viewYear, viewMonth + 1, 0).getDate();

  const cells: (number | null)[] = [];
  for (let i = 0; i < firstDay; i++) cells.push(null);
  for (let d = 1; d <= daysInMonth; d++) cells.push(d);
  while (cells.length % 7 !== 0) cells.push(null);

  const isDisabled = (day: number) => {
    const d = new Date(viewYear, viewMonth, day);
    if (minDate && d < minDate) return true;
    if (maxDate && d > maxDate) return true;
    return false;
  };

  const isSelected = (day: number) => {
    if (!selected) return false;
    return (
      selected.getFullYear() === viewYear &&
      selected.getMonth() === viewMonth &&
      selected.getDate() === day
    );
  };

  const isToday = (day: number) => {
    return (
      today.getFullYear() === viewYear &&
      today.getMonth() === viewMonth &&
      today.getDate() === day
    );
  };

  const selectDay = (day: number) => {
    const d = new Date(viewYear, viewMonth, day);
    onChange?.(toYYYYMMDD(d));
    closePanel();
  };

  const prevMonth = () => {
    if (viewMonth === 0) { setViewMonth(11); setViewYear(y => y - 1); }
    else setViewMonth(m => m - 1);
  };

  const nextMonth = () => {
    if (viewMonth === 11) { setViewMonth(0); setViewYear(y => y + 1); }
    else setViewMonth(m => m + 1);
  };

  // Year range for year picker
  const yearRange: number[] = [];
  for (let y = viewYear - 6; y <= viewYear + 6; y++) yearRange.push(y);

  return (
    <div className={cn("relative w-full", className)} onKeyDown={handleKeyDown}>
      {/* Hidden native input for form submission */}
      <input type="hidden" name={name} value={value ?? ""} required={required} />

      {label && (
        <label htmlFor={pickerId} className="mb-1.5 block text-sm font-medium text-foreground">
          {label}
          {required && <span className="text-[#890000] ml-1 text-[13px] align-top">*</span>}
        </label>
      )}

      {/* Trigger */}
      <button
        ref={triggerRef}
        id={pickerId}
        type="button"
        onClick={() => {
          setYearSelectMode(false);
          toggle();
        }}
        aria-haspopup="dialog"
        aria-expanded={open}
        className={cn(
          "flex w-full items-center justify-between rounded-lg border bg-white px-3.5 py-2.5 text-sm transition-all duration-200 min-h-[44px] cursor-pointer",
          "focus:outline-none focus-visible:ring-2 focus-visible:ring-primary/20",
          open ? "border-primary/50 ring-2 ring-primary/20" : "border-border/60 hover:border-border",
          error ? "border-red-400 focus-visible:ring-red-200" : ""
        )}
      >
        <span className={cn(value ? "text-foreground" : "text-border/70")}>
          {value ? formatDisplay(value) : placeholder}
        </span>
        <CalendarDays className="h-4 w-4 shrink-0 text-border ml-2" />
      </button>

      {error && <p className="mt-1 text-xs text-red-500">{error}</p>}

      {/* Calendar panel */}
      {open &&
        createPortal(
        <div
          ref={panelRef}
          role="dialog"
          aria-label="Date picker"
          style={panelStyle}
          className={cn(
            "z-[1100] rounded-xl border border-border/40 bg-white shadow-xl overflow-y-auto overflow-x-hidden custom-scrollbar",
            "animate-[fade-in_0.15s_ease-out_forwards] motion-reduce:animate-none"
          )}
        >
          {/* Header */}
          <div className="flex items-center justify-between px-3 pt-3 pb-2">
            <button
              type="button"
              onClick={prevMonth}
              className="rounded-lg p-1.5 text-border hover:bg-secondary-bg hover:text-foreground transition-colors"
              aria-label="Previous month"
            >
              <ChevronLeft className="h-4 w-4" />
            </button>

            {/* Month / Year toggle */}
            <button
              type="button"
              onClick={() => setYearSelectMode(y => !y)}
              className="flex items-center gap-1 rounded-lg px-2 py-1 text-sm font-semibold text-foreground hover:bg-secondary-bg transition-colors"
            >
              {MONTH_NAMES[viewMonth]} {viewYear}
              <ChevronRight
                className={cn(
                  "h-3.5 w-3.5 text-border transition-transform duration-200",
                  yearSelectMode ? "-rotate-90" : "rotate-90"
                )}
              />
            </button>

            <button
              type="button"
              onClick={nextMonth}
              className="rounded-lg p-1.5 text-border hover:bg-secondary-bg hover:text-foreground transition-colors"
              aria-label="Next month"
            >
              <ChevronRight className="h-4 w-4" />
            </button>
          </div>

          {yearSelectMode ? (
            /* Year grid */
            <div className="grid grid-cols-4 gap-1 px-3 pb-3">
              {yearRange.map((yr) => (
                <button
                  key={yr}
                  type="button"
                  onClick={() => { setViewYear(yr); setYearSelectMode(false); }}
                  className={cn(
                    "rounded-lg py-1.5 text-xs font-medium transition-colors",
                    yr === viewYear
                      ? "bg-[#890000] text-white"
                      : yr === today.getFullYear()
                      ? "border border-[#890000]/40 text-[#890000]"
                      : "text-foreground hover:bg-[#890000]/8 hover:text-[#890000]"
                  )}
                >
                  {yr}
                </button>
              ))}
            </div>
          ) : (
            <>
              {/* Day names */}
              <div className="grid grid-cols-7 px-3 pb-1">
                {DAY_NAMES.map((d) => (
                  <div key={d} className="text-center text-[10px] font-semibold uppercase tracking-wider text-border py-1">
                    {d}
                  </div>
                ))}
              </div>

              {/* Day cells */}
              <div className="grid grid-cols-7 gap-y-0.5 px-3 pb-3">
                {cells.map((day, i) =>
                  day === null ? (
                    <div key={`empty-${i}`} />
                  ) : (
                    <button
                      key={`day-${day}`}
                      type="button"
                      disabled={isDisabled(day)}
                      onClick={() => selectDay(day)}
                      className={cn(
                        "flex h-8 w-8 items-center justify-center rounded-lg text-sm transition-colors mx-auto",
                        isSelected(day)
                          ? "bg-[#890000] text-white font-semibold"
                          : isToday(day)
                          ? "border border-[#890000]/40 text-[#890000] font-medium hover:bg-[#890000]/8"
                          : isDisabled(day)
                          ? "text-border/40 cursor-not-allowed"
                          : "text-foreground hover:bg-[#890000]/8 hover:text-[#890000] cursor-pointer"
                      )}
                    >
                      {day}
                    </button>
                  )
                )}
              </div>

              {/* Today shortcut */}
              <div className="border-t border-border/20 px-3 py-2">
                <button
                  type="button"
                  onClick={() => {
                    setViewYear(today.getFullYear());
                    setViewMonth(today.getMonth());
                    selectDay(today.getDate());
                  }}
                  className="w-full rounded-lg py-1.5 text-xs font-medium text-[#890000] hover:bg-[#890000]/8 transition-colors"
                >
                  Today
                </button>
              </div>
            </>
          )}
        </div>,
        document.body
      )}
    </div>
  );
}
