"use client";

import { useGreeting } from "@/hooks/useGreeting";

interface GreetingProps {
  teacherName: string;
}

export function Greeting({ teacherName }: GreetingProps) {
  const greeting = useGreeting();

  return (
    <section aria-label="Greeting" className="space-y-1">
      <h1 className="text-3xl sm:text-4xl font-heading font-semibold text-foreground uppercase">
        {greeting},{" "}
        <span className="text-2xl sm:text-3xl text-primary font-body font-light normal-case tracking-normal">{teacherName}</span>
      </h1>
      <p className="text-sm text-[#5E5E5E] sm:text-base">
        Here&apos;s an overview of your academic activity.
      </p>
    </section>
  );
}
