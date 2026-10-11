"use client";

import { useState, useRef, useEffect, type ReactNode } from "react";
import { cn } from "@/lib/utils";
import { Card } from "@/components/shared/Card";

interface StatCardProps {
  title: string;
  value: number | string;
  description: string;
  icon: ReactNode;
  className?: string;
}

export function StatCard({ title, value, description, icon, className }: StatCardProps) {
  const cardRef = useRef<HTMLDivElement>(null);
  const [transform, setTransform] = useState("");
  const [animatedValue, setAnimatedValue] = useState<number>(0);

  const displayValue = typeof value === "string" ? value : animatedValue;

  useEffect(() => {
    if (typeof value !== "number") {
      return;
    }

    let startTimestamp: number | null = null;
    const duration = 1500; // 1.5 seconds
    let rafId: number;

    const step = (timestamp: number) => {
      if (!startTimestamp) startTimestamp = timestamp;
      const progress = Math.min((timestamp - startTimestamp) / duration, 1);
      
      // easeOutExpo
      const easeOut = progress === 1 ? 1 : 1 - Math.pow(2, -10 * progress);
      setAnimatedValue(Math.floor(easeOut * value));
      
      if (progress < 1) {
        rafId = requestAnimationFrame(step);
      }
    };
    
    rafId = requestAnimationFrame(step);
    return () => cancelAnimationFrame(rafId);
  }, [value]);

  const handleMouseMove = (e: React.MouseEvent<HTMLDivElement>) => {
    if (!cardRef.current) return;
    const rect = cardRef.current.getBoundingClientRect();
    const x = e.clientX - rect.left; // x position within the element.
    const y = e.clientY - rect.top;  // y position within the element.
    
    const centerX = rect.width / 2;
    const centerY = rect.height / 2;
    
    const rotateX = ((y - centerY) / centerY) * -5; // max 5 deg rotation
    const rotateY = ((x - centerX) / centerX) * 5;

    setTransform(`perspective(1000px) rotateX(${rotateX}deg) rotateY(${rotateY}deg) scale3d(1.02, 1.02, 1.02)`);
  };

  const handleMouseLeave = () => {
    setTransform("");
  };

  return (
    <div 
      ref={cardRef}
      onMouseMove={handleMouseMove}
      onMouseLeave={handleMouseLeave}
      style={{ transform, transition: transform ? "none" : "transform 0.5s ease-out" }}
      className="will-change-transform"
    >
      <Card 
        hoverable 
        className={cn("p-5 sm:p-6 bg-gradient-to-br from-[#242424] via-[#333333] to-[#464646] border-none shadow-lg hover:shadow-xl rounded-xl h-full font-body", className)}
      >
        <div className="flex items-start gap-4">
          <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-red-500/80 text-white">
            {icon}
          </div>
          <div className="min-w-0 flex-1">
            <p className="text-sm font-medium text-gray-300">{title}</p>
            <p className="mt-1 text-3xl font-bold tracking-tight text-white font-heading">
              {displayValue}
            </p>
            <p className="mt-1 text-xs text-gray-400">{description}</p>
          </div>
        </div>
      </Card>
    </div>
  );
}
