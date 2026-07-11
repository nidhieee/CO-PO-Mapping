"use client";

import { Card } from "@/components/shared/Card";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from "recharts";

const coData = [
  { name: "CO1", attainment: 85 },
  { name: "CO2", attainment: 78 },
  { name: "CO3", attainment: 92 },
  { name: "CO4", attainment: 88 },
  { name: "CO5", attainment: 76 },
];

const poData = [
  { name: "PO1", attainment: 82 },
  { name: "PO2", attainment: 75 },
  { name: "PO3", attainment: 88 },
  { name: "PO4", attainment: 90 },
  { name: "PO5", attainment: 70 },
  { name: "PO6", attainment: 85 },
];

export function ChartsSection() {
  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
      {/* CO Attainment */}
      <Card className="p-6">
        <h3 className="text-lg font-semibold text-foreground mb-6">
          CO Attainment
        </h3>
        <div className="h-[300px] w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={coData}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="name" axisLine={false} tickLine={false} />
              <YAxis axisLine={false} tickLine={false} domain={[0, 100]} />
              <Tooltip
                cursor={{ fill: "transparent" }}
                contentStyle={{ borderRadius: "8px", border: "none", boxShadow: "0 4px 6px -1px rgb(0 0 0 / 0.1)" }}
              />
              <Bar dataKey="attainment" fill="#890000" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </Card>

      {/* PO Attainment */}
      <Card className="p-6">
        <h3 className="text-lg font-semibold text-foreground mb-6">
          PO Attainment
        </h3>
        <div className="h-[300px] w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={poData}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="name" axisLine={false} tickLine={false} />
              <YAxis axisLine={false} tickLine={false} domain={[0, 100]} />
              <Tooltip
                cursor={{ fill: "transparent" }}
                contentStyle={{ borderRadius: "8px", border: "none", boxShadow: "0 4px 6px -1px rgb(0 0 0 / 0.1)" }}
              />
              <Bar dataKey="attainment" fill="#1e293b" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </Card>
    </div>
  );
}
