"use client";

import { usePathname } from "next/navigation";
import { cn } from "@/lib/utils";
import { LogoIcon } from "@/components/icons";
import { APP_NAME, APP_DESCRIPTION } from "@/constants/dashboard";

export function Footer() {
  const year = new Date().getFullYear();
  const pathname = usePathname();
  const isDashboard = pathname === "/dashboard";

  return (
    <footer className={cn(
      "border-t font-body w-full max-w-none",
      isDashboard ? "bg-gradient-to-r from-[#6E0000] via-[#8B0000] to-[#A30000] border-transparent text-white" : "border-border/20 bg-secondary-bg/50"
    )}>
      <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
        <div className="flex flex-col items-center gap-3 text-center sm:flex-row sm:justify-between sm:text-left">
          <div className="flex items-center gap-2">
            <LogoIcon 
              width={24} 
              height={24} 
              fill={isDashboard ? "#ffffff" : "#890000"} 
              stroke={isDashboard ? "#890000" : "white"} 
            />
            <span className={cn(
              "text-sm font-medium",
              isDashboard ? "text-white" : "text-foreground"
            )}>
              {APP_NAME}
            </span>
          </div>
          <p className={cn(
            "text-xs max-w-xs sm:max-w-none",
            isDashboard ? "text-white/80" : "text-border"
          )}>
            {APP_DESCRIPTION}
          </p>
        </div>
        <div className={cn(
          "mt-4 border-t pt-4 text-center",
          isDashboard ? "border-white/20" : "border-border/15"
        )}>
          <p className={cn(
            "text-xs",
            isDashboard ? "text-white/80" : "text-border"
          )}>
            © {year} {APP_NAME}. All rights reserved.
          </p>
        </div>
      </div>
    </footer>
  );
}
