"use client";

import { useState } from "react";
import Link from "next/link";
import { cn } from "@/lib/utils";
import { Button } from "@/components/shared/Button";
import { Avatar } from "@/components/shared/Avatar";
import { LogoIcon, PlusIcon, MenuIcon, XIcon } from "@/components/icons";
import { NAV_TITLE } from "@/constants/dashboard";
import type { TeacherProfile } from "@/types/dashboard";

interface NavbarProps {
  teacher: TeacherProfile;
}

export function Navbar({ teacher }: NavbarProps) {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  return (
    <nav
      className="sticky top-0 z-50 border-b border-border/30 bg-white/95 backdrop-blur-md"
      aria-label="Main navigation"
    >
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6 lg:px-8">
        {/* Logo / Brand */}
        <Link
          href="/dashboard"
          className="flex items-center gap-2.5 transition-opacity hover:opacity-80 focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-primary rounded"
          aria-label="Go to dashboard"
        >
          <LogoIcon className="shrink-0" />
          <span className="text-lg font-bold text-foreground hidden sm:inline">
            {NAV_TITLE}
          </span>
        </Link>

        {/* Desktop actions */}
        <div className="hidden items-center gap-3 md:flex">
          <Button variant="secondary" size="sm" aria-label="Add a new course">
            <PlusIcon className="h-4 w-4" />
            Add Course
          </Button>
          <div className="ml-1 flex items-center gap-2.5">
            <Avatar name={teacher.name} size="md" />
            <div className="hidden lg:block">
              <p className="text-sm font-medium text-foreground leading-tight">
                {teacher.name}
              </p>
              <p className="text-xs text-border">{teacher.id}</p>
            </div>
          </div>
        </div>

        {/* Mobile menu button */}
        <button
          className="inline-flex h-11 w-11 items-center justify-center rounded-lg text-foreground transition-colors hover:bg-secondary-bg md:hidden focus-visible:outline-2 focus-visible:outline-primary"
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
          "overflow-hidden border-t border-border/20 bg-white transition-all duration-300 ease-in-out md:hidden",
          mobileMenuOpen ? "max-h-60 opacity-100" : "max-h-0 opacity-0"
        )}
      >
        <div className="space-y-3 px-4 py-4 sm:px-6">
          <div className="flex items-center gap-3">
            <Avatar name={teacher.name} size="md" />
            <div>
              <p className="text-sm font-medium text-foreground">
                {teacher.name}
              </p>
              <p className="text-xs text-border">{teacher.id}</p>
            </div>
          </div>
          <Button
            variant="secondary"
            size="sm"
            className="w-full"
            aria-label="Add a new course"
          >
            <PlusIcon className="h-4 w-4" />
            Add Course
          </Button>
        </div>
      </div>
    </nav>
  );
}
