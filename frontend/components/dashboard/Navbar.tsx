"use client";

import { useState, useRef, useEffect } from "react";
import Link from "next/link";
import { cn } from "@/lib/utils";
import { Avatar } from "@/components/shared/Avatar";
import { LayoutContainer } from "@/components/shared/LayoutContainer";
import { LogoIcon, MenuIcon, XIcon } from "@/components/icons";
import { NAV_TITLE } from "@/constants/dashboard";
import { useData } from "@/components/providers/DataProvider";

export function Navbar() {
  const { teacherProfile: teacher } = useData();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [dropdownOpen, setDropdownOpen] = useState(false);
  const dropdownRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target as Node)) {
        setDropdownOpen(false);
      }
    }
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  return (
    <nav
      className="sticky top-0 z-30 border-b w-full max-w-none bg-gradient-to-r from-[#650000] via-[#8B0000] to-[#A30000] border-transparent font-body"
      aria-label="Main navigation"
    >
      <LayoutContainer className="flex h-16 items-center justify-between">
        {/* Logo / Brand */}
        <Link
          href="/dashboard"
          className="flex items-center gap-2.5 transition-opacity hover:opacity-80 focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-primary rounded"
          aria-label="Go to dashboard"
        >
          <LogoIcon className="shrink-0" fill="#ffffff" stroke="#890000" />
          <span className="text-lg font-bold hidden sm:inline text-white font-heading">
            {NAV_TITLE}
          </span>
        </Link>

        {/* Desktop actions */}
        <div className="hidden items-center gap-4 md:flex">
          {/* Avatar Dropdown */}
          <div className="relative ml-1 flex items-center gap-3" ref={dropdownRef}>
            <span className="text-sm text-white/90 font-body font-light tracking-wide hidden lg:inline-block">
              {teacher.name}
            </span>
            <button 
              onClick={() => setDropdownOpen(!dropdownOpen)}
              className="flex items-center justify-center rounded-full bg-white p-0.5 shadow-sm hover:shadow-md focus:outline-none focus:ring-2 focus:ring-white/50 focus:ring-offset-2 focus:ring-offset-[#890000] transition-all hover:scale-105 cursor-pointer"
            >
              <Avatar name={teacher.name} size="md" />
            </button>

            {dropdownOpen && (
              <div className="absolute right-0 top-full mt-2 w-48 bg-white rounded-lg shadow-xl border border-gray-100 py-1 font-body animate-fade-in text-gray-800 z-50 origin-top-right">
                <button className="w-full text-left px-4 py-2 text-sm hover:bg-gray-50 transition-colors cursor-pointer">Edit Profile</button>
                <button className="w-full text-left px-4 py-2 text-sm hover:bg-gray-50 transition-colors cursor-pointer">FAQs</button>
                <button className="w-full text-left px-4 py-2 text-sm hover:bg-gray-50 transition-colors cursor-pointer">Raise Query</button>
                <div className="h-px bg-gray-100 my-1"></div>
                <button className="w-full text-left px-4 py-2 text-sm text-[#890000] hover:bg-[#890000]/10 transition-colors cursor-pointer">Logout</button>
              </div>
            )}
          </div>
        </div>

        {/* Mobile menu button */}
        <button
          className="inline-flex h-11 w-11 items-center justify-center rounded-lg transition-colors md:hidden focus-visible:outline-2 focus-visible:outline-primary cursor-pointer text-white hover:bg-white/10"
          onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
          aria-label={mobileMenuOpen ? "Close menu" : "Open menu"}
          aria-expanded={mobileMenuOpen}
        >
          {mobileMenuOpen ? <XIcon /> : <MenuIcon />}
        </button>
      </LayoutContainer>

      {/* Mobile menu panel */}
      <div
        className={cn(
          "overflow-hidden transition-all duration-300 ease-in-out md:hidden w-full bg-[#890000] border-t border-white/20",
          mobileMenuOpen ? "max-h-60 opacity-100" : "max-h-0 opacity-0"
        )}
      >
        <div className="space-y-3 px-4 py-4 sm:px-6">
          <div className="flex items-center gap-3">
            <Avatar name={teacher.name} size="md" />
          </div>
          <div className="h-px bg-white/10 my-2"></div>
          <button className="w-full text-left py-2 text-sm transition-colors cursor-pointer text-white/90 hover:text-white">Edit Profile</button>
          <button className="w-full text-left py-2 text-sm transition-colors cursor-pointer text-white/90 hover:text-white">FAQs</button>
          <button className="w-full text-left py-2 text-sm transition-colors cursor-pointer text-white/90 hover:text-white">Raise Query</button>
          <button className="w-full text-left py-2 text-sm font-medium transition-colors cursor-pointer text-white/90 hover:text-white">Logout</button>
        </div>
      </div>
    </nav>
  );
}
