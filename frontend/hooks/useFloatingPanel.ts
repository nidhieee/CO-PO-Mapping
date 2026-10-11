import { useCallback, useEffect, useRef, useState, type CSSProperties } from "react";

const GAP = 6;
const VIEWPORT_MARGIN = 8;

interface FloatingPanelOptions {
  /** Height the panel needs; used to decide whether to flip upward */
  panelHeight: number;
  /** Fixed panel width in px; defaults to the trigger's width */
  panelWidth?: number;
}

/**
 * Positions a dropdown/calendar panel with `position: fixed` relative to its
 * trigger so it can be portalled to <body> and never be clipped by a scrolling
 * modal body. Flips upward when there is not enough room below.
 */
export function useFloatingPanel<T extends HTMLElement = HTMLButtonElement>({
  panelHeight,
  panelWidth,
}: FloatingPanelOptions) {
  const triggerRef = useRef<T>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const [open, setOpen] = useState(false);
  const [style, setStyle] = useState<CSSProperties>({});

  const close = useCallback(() => setOpen(false), []);

  const openPanel = useCallback(() => {
    const trigger = triggerRef.current;
    if (!trigger) return;
    const rect = trigger.getBoundingClientRect();
    const spaceBelow = window.innerHeight - rect.bottom;
    const spaceAbove = rect.top;
    const openUpward = spaceBelow < panelHeight + GAP && spaceAbove > spaceBelow;

    const width = panelWidth ?? rect.width;
    const left = Math.max(
      VIEWPORT_MARGIN,
      Math.min(rect.left, window.innerWidth - width - VIEWPORT_MARGIN)
    );
    const maxHeight = (openUpward ? spaceAbove : spaceBelow) - GAP - VIEWPORT_MARGIN;

    setStyle({
      position: "fixed",
      left,
      width,
      maxHeight,
      ...(openUpward
        ? { bottom: window.innerHeight - rect.top + GAP }
        : { top: rect.bottom + GAP }),
    });
    setOpen(true);
  }, [panelHeight, panelWidth]);

  const toggle = useCallback(() => {
    if (open) close();
    else openPanel();
  }, [open, close, openPanel]);

  // Close on outside click, or when the trigger moves (scroll / resize)
  useEffect(() => {
    if (!open) return;

    const isInside = (target: EventTarget | null) =>
      target instanceof Node &&
      (triggerRef.current?.contains(target) || panelRef.current?.contains(target));

    const handleMouseDown = (e: MouseEvent) => {
      if (!isInside(e.target)) close();
    };
    const handleScroll = (e: Event) => {
      if (e.target instanceof Node && panelRef.current?.contains(e.target)) return;
      close();
    };

    document.addEventListener("mousedown", handleMouseDown);
    window.addEventListener("scroll", handleScroll, true);
    window.addEventListener("resize", close);
    return () => {
      document.removeEventListener("mousedown", handleMouseDown);
      window.removeEventListener("scroll", handleScroll, true);
      window.removeEventListener("resize", close);
    };
  }, [open, close]);

  return { triggerRef, panelRef, open, style, openPanel, close, toggle };
}
