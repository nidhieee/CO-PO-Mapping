"use client";

import { Card } from "@/components/shared/Card";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer
} from "recharts";

const coData = [
  { name: "CO1", attainment: 82 },
  { name: "CO2", attainment: 76 },
  { name: "CO3", attainment: 89 },
  { name: "CO4", attainment: 94 },
  { name: "CO5", attainment: 72 },
];

const questionData = [
  { name: "Q1", attainment: 95 },
  { name: "Q2", attainment: 88 },
  { name: "Q3", attainment: 75 },
  { name: "Q4", attainment: 82 },
  { name: "Q5", attainment: 68 },
  { name: "Q6", attainment: 91 },
];

export function WorkspaceChartsSection() {
  return (
    <div className="mt-8">
      <h2 className="text-xl font-bold text-foreground font-heading mb-6">Analytics</h2>
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        
        {/* CO Attainment Bar Chart */}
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

        {/* Question-wise Attainment */}
        <Card className="p-6">
          <h3 className="text-lg font-semibold text-foreground mb-6">
            Question-wise Attainment
          </h3>
          <div className="h-[300px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={questionData}>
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
    </div>
  );
}
