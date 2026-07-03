"use client";

import { useState, useRef, useEffect } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { cn } from "@/lib/utils";
import { Button } from "@/components/shared/Button";
import { Avatar } from "@/components/shared/Avatar";
import { LogoIcon, PlusCircleIcon, MenuIcon, XIcon } from "@/components/icons";
import { NAV_TITLE } from "@/constants/dashboard";
import type { TeacherProfile } from "@/types/dashboard";

interface NavbarProps {
  teacher: TeacherProfile;
}

export function Navbar({ teacher }: NavbarProps) {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [dropdownOpen, setDropdownOpen] = useState(false);
  const pathname = usePathname();
  const isDashboard = pathname === "/dashboard";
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

  const handleAddCourse = () => {
    if (isDashboard) {
      window.dispatchEvent(new CustomEvent("openAddCourseModal"));
    }
  };

  return (
    <nav
      className={cn(
        "sticky top-0 z-30 border-b w-full max-w-none",
        isDashboard 
          ? "bg-gradient-to-r from-[#650000] via-[#8B0000] to-[#A30000] border-transparent font-body" 
          : "bg-white/95 backdrop-blur-md border-border/30"
      )}
      aria-label="Main navigation"
    >
      <div className={cn(
        "mx-auto flex h-16 max-w-7xl items-center justify-between",
        isDashboard ? "px-3 sm:px-4 lg:px-5" : "px-4 sm:px-6 lg:px-8"
      )}>
        {/* Logo / Brand */}
        <Link
          href="/dashboard"
          className="flex items-center gap-2.5 transition-opacity hover:opacity-80 focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-primary rounded"
          aria-label="Go to dashboard"
        >
          <LogoIcon className="shrink-0" fill={isDashboard ? "#ffffff" : "#890000"} stroke={isDashboard ? "#890000" : "white"} />
          <span className={cn(
            "text-lg font-bold hidden sm:inline",
            isDashboard ? "text-white font-heading" : "text-foreground"
          )}>
            {NAV_TITLE}
          </span>
        </Link>

        {/* Desktop actions */}
        <div className="hidden items-center gap-4 md:flex">
          <Button 
            variant="secondary" 
            size="sm" 
            aria-label="Add a new course"
            onClick={handleAddCourse}
            className={cn(
              "transition-all duration-300 transform hover:-translate-y-0.5 hover:shadow-md",
              isDashboard 
                ? "bg-white text-[#890000] border-transparent hover:bg-gray-100"
                : ""
            )}
          >
            <PlusCircleIcon className="h-4 w-4" />
            Add Course
          </Button>
          
          {/* Avatar Dropdown */}
          <div className="relative ml-1" ref={dropdownRef}>
            <button 
              onClick={() => setDropdownOpen(!dropdownOpen)}
              className="flex items-center justify-center rounded-full bg-white p-0.5 shadow-sm hover:shadow-md focus:outline-none focus:ring-2 focus:ring-white/50 focus:ring-offset-2 focus:ring-offset-[#890000] transition-all hover:scale-105 cursor-pointer"
            >
              <Avatar name={teacher.name} size="md" />
            </button>

            {dropdownOpen && (
              <div className="absolute right-0 mt-2 w-48 bg-white rounded-lg shadow-xl border border-gray-100 py-1 font-body animate-fade-in text-gray-800 z-50">
                <button className="w-full text-left px-4 py-2 text-sm hover:bg-gray-50 transition-colors cursor-pointer">Edit Profile</button>
                <button className="w-full text-left px-4 py-2 text-sm hover:bg-gray-50 transition-colors cursor-pointer">FAQs</button>
                <button className="w-full text-left px-4 py-2 text-sm hover:bg-gray-50 transition-colors cursor-pointer">Raise Query</button>
                <div className="h-px bg-gray-100 my-1"></div>
                <button className="w-full text-left px-4 py-2 text-sm text-red-600 hover:bg-red-50 transition-colors cursor-pointer">Logout</button>
              </div>
            )}
          </div>
        </div>

        {/* Mobile menu button */}
        <button
          className={cn(
            "inline-flex h-11 w-11 items-center justify-center rounded-lg transition-colors md:hidden focus-visible:outline-2 focus-visible:outline-primary cursor-pointer",
            isDashboard 
              ? "text-white hover:bg-white/10" 
              : "text-foreground hover:bg-secondary-bg"
          )}
          onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
          aria-label={mobileMenuOpen ? "Close menu" : "Open menu"}
          aria-expanded={mobileMenuOpen}
        >
          {mobileMenuOpen ? <XIcon /> : <MenuIcon />}
        </button>
      </div>

      {/* Mobile menu panel */}
      <div
        className={cn(
          "overflow-hidden transition-all duration-300 ease-in-out md:hidden w-full",
          isDashboard ? "bg-[#890000] border-t border-white/20" : "bg-white border-t border-border/20",
          mobileMenuOpen ? "max-h-60 opacity-100" : "max-h-0 opacity-0"
        )}
      >
        <div className="space-y-3 px-4 py-4 sm:px-6">
          <div className="flex items-center gap-3">
            <Avatar name={teacher.name} size="md" />
          </div>
          <Button
            variant="secondary"
            size="sm"
            className={cn(
              "w-full transition-all duration-300 transform hover:-translate-y-0.5 hover:shadow-md",
              isDashboard 
                ? "bg-white text-[#890000] border-transparent hover:bg-gray-100"
                : ""
            )}
            aria-label="Add a new course"
            onClick={handleAddCourse}
          >
            <PlusCircleIcon className="h-4 w-4" />
            Add Course
          </Button>
          <div className="h-px bg-white/10 my-2"></div>
          <button className={cn("w-full text-left py-2 text-sm transition-colors cursor-pointer", isDashboard ? "text-white/90 hover:text-white" : "text-gray-700")}>Edit Profile</button>
          <button className={cn("w-full text-left py-2 text-sm transition-colors cursor-pointer", isDashboard ? "text-white/90 hover:text-white" : "text-gray-700")}>FAQs</button>
          <button className={cn("w-full text-left py-2 text-sm transition-colors cursor-pointer", isDashboard ? "text-white/90 hover:text-white" : "text-gray-700")}>Raise Query</button>
          <button className={cn("w-full text-left py-2 text-sm font-medium transition-colors cursor-pointer", isDashboard ? "text-white/90 hover:text-white" : "text-red-600")}>Logout</button>
        </div>
      </div>
    </nav>
  );
}
