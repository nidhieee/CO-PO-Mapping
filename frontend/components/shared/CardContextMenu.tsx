"use client";

import { useState, useRef, useEffect, ReactNode } from "react";
import { cn } from "@/lib/utils";
import { MoreVerticalIcon } from "@/components/icons";

interface CardContextMenuProps {
  children: ReactNode; // The buttons for the menu
}

export function CardContextMenu({ children }: CardContextMenuProps) {
  const [menuOpen, setMenuOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const handleOutsideClick = (event: MouseEvent) => {
      if (menuOpen && menuRef.current && !menuRef.current.contains(event.target as Node)) {
        setMenuOpen(false);
      }
    };

    const handleEscape = (event: KeyboardEvent) => {
      if (menuOpen && event.key === "Escape") {
        setMenuOpen(false);
      }
    };

    document.addEventListener("mousedown", handleOutsideClick);
    document.addEventListener("keydown", handleEscape);

    return () => {
      document.removeEventListener("mousedown", handleOutsideClick);
      document.removeEventListener("keydown", handleEscape);
    };
  }, [menuOpen]);

  const toggleMenu = (e: React.MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setMenuOpen(!menuOpen);
  };

  return (
    <>
      {menuOpen && (
        <div 
          className="absolute inset-0 bg-black/20 z-10 rounded-xl"
          onClick={(e) => {
            e.preventDefault();
            e.stopPropagation();
            setMenuOpen(false);
          }}
        />
      )}
      <div className="relative z-20" ref={menuRef}>
        <button
          onClick={toggleMenu}
          className={cn(
            "p-1.5 rounded-md text-gray-500 hover:text-foreground hover:bg-gray-100 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary cursor-pointer",
            menuOpen ? "bg-gray-100 text-foreground" : ""
          )}
          aria-label="Options"
          aria-expanded={menuOpen}
        >
          <MoreVerticalIcon className="h-4 w-4" />
        </button>
        
        {menuOpen && (
          <div 
            className="absolute right-0 top-8 z-50 w-40 rounded-lg bg-white shadow-xl border border-gray-200 py-1 font-body animate-fade-in" 
            onClick={(e) => {
              e.preventDefault();
              e.stopPropagation();
              setMenuOpen(false);
            }}
          >
            {children}
          </div>
        )}
      </div>
    </>
  );
}
