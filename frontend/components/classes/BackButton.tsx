"use client";

import Link from "next/link";
import { ArrowLeft } from "lucide-react";

interface BackButtonProps {
  href?: string;
  label?: string;
}

export function BackButton({
  href = "/dashboard",
  label = "Back to Dashboard",
}: BackButtonProps) {
  return (
    <Link
      href={href}
      className="group inline-flex items-center gap-2 rounded-lg px-1 py-1.5 text-sm font-medium text-border transition-colors duration-200 hover:text-primary focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
      aria-label={label}
    >
      <ArrowLeft className="h-4 w-4 transition-transform duration-200 group-hover:-translate-x-0.5" />
      <span>{label}</span>
    </Link>
  );
}
