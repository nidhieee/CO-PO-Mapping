"use client";

import Link from "next/link";
import { ArrowLeft } from "lucide-react";

interface BackButtonProps {
  href?: string;
  label?: string;
}

export function BackButton({
  href = "/dashboard",
  label = "Back",
}: BackButtonProps) {
  return (
    <Link
      href={href}
      className="inline-flex h-11 w-11 items-center justify-center rounded-full font-medium transition-all duration-300 transform hover:-translate-y-0.5 hover:shadow-md bg-[#890000] text-white shadow-sm focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary cursor-pointer shrink-0"
      aria-label={label}
      title={label}
    >
      <ArrowLeft className="h-5 w-5" />
    </Link>
  );
}
