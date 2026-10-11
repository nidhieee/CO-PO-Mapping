"use client";

import { useSyncExternalStore } from "react";

type GreetingPeriod = "Good Morning" | "Good Afternoon" | "Good Evening";

function getGreeting(): GreetingPeriod {
  const hour = new Date().getHours();
  if (hour < 12) return "Good Morning";
  if (hour < 17) return "Good Afternoon";
  return "Good Evening";
}

function subscribe(callback: () => void) {
  const interval = setInterval(callback, 60_000);
  return () => clearInterval(interval);
}

function getSnapshot(): GreetingPeriod {
  return getGreeting();
}

function getServerSnapshot(): GreetingPeriod {
  return "Good Morning";
}

export function useGreeting() {
  return useSyncExternalStore(subscribe, getSnapshot, getServerSnapshot);
}

