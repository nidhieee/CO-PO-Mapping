"use client";

import { useGreeting } from "@/hooks/useGreeting";

interface GreetingProps {
  teacherName: string;
}

export function Greeting({ teacherName }: GreetingProps) {
  const greeting = useGreeting();

  return (
    <section aria-label="Greeting" className="space-y-1">
      <h1 className="text-2xl font-bold text-foreground sm:text-3xl">
        {greeting},{" "}
        <span className="text-primary">{teacherName}</span>
      </h1>
      <p className="text-sm text-border sm:text-base">
        Here&apos;s an overview of your academic activity.
      </p>
    </section>
  );
}
