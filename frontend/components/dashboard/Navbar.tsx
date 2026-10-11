"use client";

import { useState, useRef, useEffect } from "react";
import Link from "next/link";
import { cn } from "@/lib/utils";
import { Avatar } from "@/components/shared/Avatar";
import { LayoutContainer } from "@/components/shared/LayoutContainer";
import { LogoIcon } from "@/components/icons";
import { Menu, X } from "lucide-react";
import { NAV_TITLE } from "@/constants/dashboard";
import { useData } from "@/components/providers/DataProvider";
import { AccountPanel } from "./AccountPanel";

export function Navbar() {
  const { teacherProfile: teacher } = useData();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [isAccountPanelOpen, setIsAccountPanelOpen] = useState(false);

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
          {/* Avatar Area */}
          <div className="relative ml-1 flex items-center gap-3">
            <span className="text-sm text-white/90 font-body font-light tracking-wide hidden lg:inline-block">
              {teacher.name}
            </span>
            <button 
              onClick={() => setIsAccountPanelOpen(true)}
              className="flex items-center justify-center rounded-full bg-white p-0.5 shadow-sm hover:shadow-md focus:outline-none focus:ring-2 focus:ring-white/50 focus:ring-offset-2 focus:ring-offset-[#890000] transition-all hover:scale-105 cursor-pointer"
            >
              <Avatar name={teacher.name} src={teacher.avatar} size="md" />
            </button>
          </div>
        </div>

        {/* Mobile menu button */}
        <button
          className="inline-flex h-11 w-11 items-center justify-center rounded-lg transition-colors md:hidden focus-visible:outline-2 focus-visible:outline-primary cursor-pointer text-white hover:bg-white/10"
          onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
          aria-label={mobileMenuOpen ? "Close menu" : "Open menu"}
          aria-expanded={mobileMenuOpen}
        >
          {mobileMenuOpen ? <X /> : <Menu />}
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
            <Avatar name={teacher.name} src={teacher.avatar} size="md" />
          </div>
          <div className="h-px bg-white/10 my-2"></div>
          <button onClick={() => { setIsAccountPanelOpen(true); setMobileMenuOpen(false); }} className="w-full text-left py-2 text-sm transition-colors cursor-pointer text-white/90 hover:text-white">Account Settings</button>
        </div>
      </div>

      <AccountPanel 
        isOpen={isAccountPanelOpen} 
        onClose={() => setIsAccountPanelOpen(false)} 
      />
    </nav>
  );
}
