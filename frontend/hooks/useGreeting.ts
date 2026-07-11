"use client";

import { useState, useEffect } from "react";

type GreetingPeriod = "Good Morning" | "Good Afternoon" | "Good Evening";

function getGreeting(): GreetingPeriod {
  const hour = new Date().getHours();
  if (hour < 12) return "Good Morning";
  if (hour < 17) return "Good Afternoon";
  return "Good Evening";
}

export function useGreeting() {
  const [greeting, setGreeting] = useState<GreetingPeriod>("Good Morning");

  useEffect(() => {
    setGreeting(getGreeting());

    // Update every minute in case user stays on page across time boundaries
    const interval = setInterval(() => {
      setGreeting(getGreeting());
    }, 60_000);

    return () => clearInterval(interval);
  }, []);

  return greeting;
}
