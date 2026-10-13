"use client";

import { useState } from "react";
import Link from "next/link";
import { cn } from "@/lib/utils";
import { Avatar } from "@/components/shared/Avatar";
import { LayoutContainer } from "@/components/shared/LayoutContainer";
import { LogoIcon } from "@/components/icons";
import { Menu, LayoutDashboard, X } from "lucide-react";
import { NAV_TITLE } from "@/constants/dashboard";
import { useAuth } from "@/components/providers/AuthProvider";
import { ADMIN_PATH, PROFILE_PATH } from "@/lib/routes";

export function Navbar() {
  const { user } = useAuth();
  // Shown to admins only (and not while a temporary password must be replaced)
  const showAdminLink = user.role === "ADMIN" && !user.must_change_password;
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  return (
    <nav
      className="sticky top-0 z-30 border-b w-full max-w-none bg-gradient-to-r from-primary-deep via-primary to-primary-bright border-transparent font-body"
      aria-label="Main navigation"
    >
      <LayoutContainer className="flex h-16 items-center justify-between">
        {/* Logo / Brand */}
        <Link
          href="/dashboard"
          className="flex items-center gap-2.5 transition-opacity hover:opacity-80 focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-primary rounded"
          aria-label="Go to dashboard"
        >
          <LogoIcon className="shrink-0" fill="#ffffff" stroke="var(--color-primary)" />
          <span className="text-lg font-bold hidden sm:inline text-white font-heading">
            {NAV_TITLE}
          </span>
        </Link>

        {/* Desktop actions */}
        <div className="hidden items-center gap-4 md:flex">
          {/* Avatar Area: opens the profile page */}
          <div className="relative ml-1 flex items-center gap-3">
            {showAdminLink && (
              <Link
                href={ADMIN_PATH}
                className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-sm text-white/90 transition-colors hover:bg-white/10 hover:text-white focus:outline-none focus:ring-2 focus:ring-white/50"
              >
                <LayoutDashboard className="h-4 w-4" />
                Admin panel
              </Link>
            )}
            <span className="text-sm text-white/90 font-body font-light tracking-wide hidden lg:inline-block">
              {user.full_name}
            </span>
            <Link
              href={PROFILE_PATH}
              aria-label="Open your profile"
              className="flex items-center justify-center rounded-full bg-white p-0.5 shadow-sm hover:shadow-md focus:outline-none focus:ring-2 focus:ring-white/50 focus:ring-offset-2 focus:ring-offset-primary transition-all hover:scale-105 cursor-pointer"
            >
              <Avatar name={user.full_name} size="md" />
            </Link>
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
          "overflow-hidden transition-all duration-300 ease-in-out md:hidden w-full bg-primary border-t border-white/20",
          mobileMenuOpen ? "max-h-60 opacity-100" : "max-h-0 opacity-0"
        )}
      >
        <div className="space-y-3 px-4 py-4 sm:px-6">
          <div className="flex items-center gap-3">
            <Avatar name={user.full_name} size="md" />
            <div className="min-w-0">
              <p className="truncate text-sm font-medium text-white">{user.full_name}</p>
              <p className="truncate text-xs text-white/80">{user.email}</p>
            </div>
          </div>
          <div className="h-px bg-white/10 my-2"></div>
          <Link
            href={PROFILE_PATH}
            onClick={() => setMobileMenuOpen(false)}
            className="block w-full text-left py-2 text-sm transition-colors cursor-pointer text-white/90 hover:text-white"
          >
            Profile
          </Link>
          {showAdminLink && (
            <Link
              href={ADMIN_PATH}
              onClick={() => setMobileMenuOpen(false)}
              className="flex w-full items-center gap-2 py-2 text-left text-sm transition-colors cursor-pointer text-white/90 hover:text-white"
            >
              <LayoutDashboard className="h-4 w-4" />
              Admin panel
            </Link>
          )}
        </div>
      </div>
    </nav>
  );
}
