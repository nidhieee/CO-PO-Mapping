"use client";

import { useState, useRef, useEffect, useId } from "react";
import { createPortal } from "react-dom";
import { ChevronDown, Check } from "lucide-react";
import { cn } from "@/lib/utils";
import { useFloatingPanel } from "@/hooks/useFloatingPanel";

interface Option {
  label: string;
  value: string;
}

interface CustomSelectProps {
  id?: string;
  name?: string;
  required?: boolean;
  options: Option[];
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  label?: string;
  error?: string;
  className?: string;
  disabled?: boolean;
}

export function CustomSelect({
  id,
  name,
  required,
  options,
  value,
  onChange,
  placeholder = "Select an option...",
  label,
  error,
  className,
  disabled = false,
}: CustomSelectProps) {
  const [focusedIndex, setFocusedIndex] = useState(-1);
  const listRef = useRef<HTMLDivElement>(null);
  // Panel is portalled to <body> with fixed positioning (flips upward when
  // needed), so a scrolling modal body can never clip it
  const {
    triggerRef,
    panelRef,
    open: isOpen,
    style: panelStyle,
    openPanel,
    close,
  } = useFloatingPanel({ panelHeight: Math.min(240, options.length * 40) + 10 });
  const uid = useId();
  const selectId = id ?? uid;

  const selectedOption = options.find((opt) => opt.value === value);

  const toggleDropdown = () => {
    if (disabled) return;
    setFocusedIndex(-1);
    if (isOpen) close();
    else openPanel();
  };

  // Keyboard navigation
  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (disabled) return;
    switch (e.key) {
      case "Enter":
      case " ":
        e.preventDefault();
        if (isOpen && focusedIndex >= 0) {
          onChange(options[focusedIndex].value);
          close();
          setFocusedIndex(-1);
        } else {
          toggleDropdown();
        }
        break;
      case "ArrowDown":
        e.preventDefault();
        if (!isOpen) {
          openPanel();
          setFocusedIndex(0);
        } else {
          setFocusedIndex((prev) => Math.min(prev + 1, options.length - 1));
        }
        break;
      case "ArrowUp":
        e.preventDefault();
        if (!isOpen) {
          openPanel();
          setFocusedIndex(options.length - 1);
        } else {
          setFocusedIndex((prev) => Math.max(prev - 1, 0));
        }
        break;
      case "Escape":
        // Keep Escape from also closing the surrounding modal
        if (isOpen) e.preventDefault();
        close();
        setFocusedIndex(-1);
        break;
      case "Tab":
        close();
        setFocusedIndex(-1);
        break;
    }
  };

  // Scroll focused or selected item into view
  useEffect(() => {
    if (isOpen && listRef.current) {
      if (focusedIndex >= 0) {
        const items = listRef.current.querySelectorAll("[data-option]");
        (items[focusedIndex] as HTMLElement)?.scrollIntoView({ block: "nearest" });
      } else {
        const selectedEl = listRef.current.querySelector("[aria-selected='true']") as HTMLElement | null;
        if (selectedEl) {
          selectedEl.scrollIntoView({ block: "nearest" });
        }
      }
    }
  }, [focusedIndex, isOpen]);

  return (
    <div className={cn("relative w-full", className)}>
      {/* Hidden input for native form submission */}
      <input type="hidden" name={name} value={value} required={required} />

      {label && (
        <label htmlFor={selectId} className="mb-1.5 block text-sm font-medium text-foreground">
          {label}
          {required && <span className="text-[#890000] ml-1 text-[13px] align-top">*</span>}
        </label>
      )}

      {/* Trigger button */}
      <button
        ref={triggerRef}
        id={selectId}
        type="button"
        disabled={disabled}
        onClick={toggleDropdown}
        onKeyDown={handleKeyDown}
        aria-haspopup="listbox"
        aria-expanded={isOpen}
        aria-label={label ?? placeholder}
        className={cn(
          "flex w-full items-center justify-between rounded-lg border bg-white px-3.5 py-2.5 text-sm transition-all duration-200 min-h-[44px] cursor-pointer",
          "focus:outline-none focus-visible:ring-2 focus-visible:ring-primary/20",
          isOpen
            ? "border-primary/50 ring-2 ring-primary/20"
            : "border-border/60 hover:border-border",
          error ? "border-red-400 focus-visible:ring-red-200" : "",
          disabled ? "opacity-50 cursor-not-allowed bg-gray-50" : ""
        )}
      >
        <span className={cn("truncate", selectedOption ? "text-foreground" : "text-border/70")}>
          {selectedOption ? selectedOption.label : placeholder}
        </span>
        <ChevronDown
          className={cn(
            "h-4 w-4 shrink-0 text-border transition-transform duration-200 ml-2 motion-reduce:transition-none",
            isOpen && "rotate-180"
          )}
        />
      </button>

      {/* Error */}
      {error && <p className="mt-1 text-xs text-red-500">{error}</p>}

      {/* Dropdown panel */}
      {isOpen &&
        createPortal(
        <div
          ref={panelRef}
          role="listbox"
          aria-label={label ?? placeholder}
          style={panelStyle}
          className={cn(
            "z-[1100] flex flex-col overflow-hidden rounded-xl border border-border/40 bg-white shadow-xl",
            "animate-[fade-in_0.15s_ease-out_forwards] motion-reduce:animate-none"
          )}
        >
          <div
            ref={listRef}
            className="max-h-[240px] min-h-0 overflow-y-auto overflow-x-hidden custom-scrollbar py-1"
          >
            {options.map((option, idx) => {
              const isSelected = value === option.value;
              const isFocused = focusedIndex === idx;
              return (
                <button
                  key={option.value}
                  data-option
                  type="button"
                  role="option"
                  aria-selected={isSelected}
                  onClick={() => {
                    onChange(option.value);
                    close();
                    setFocusedIndex(-1);
                  }}
                  onMouseEnter={() => setFocusedIndex(idx)}
                  className={cn(
                    "flex w-full items-center justify-between px-4 py-2.5 text-left text-sm transition-colors cursor-pointer",
                    isSelected
                      ? "bg-[#890000] text-white font-medium"
                      : isFocused
                      ? "bg-[#890000]/8 text-[#890000]"
                      : "text-foreground hover:bg-[#890000]/8 hover:text-[#890000]"
                  )}
                >
                  <span>{option.label}</span>
                  {isSelected && <Check className="h-3.5 w-3.5 shrink-0 ml-2" />}
                </button>
              );
            })}
          </div>
        </div>,
        document.body
      )}
    </div>
  );
}
