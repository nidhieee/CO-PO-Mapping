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
  LineChart,
  Line,
  PieChart,
  Pie,
  Cell,
  Legend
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

const studentData = [
  { name: "80-100%", value: 24 },
  { name: "60-79%", value: 28 },
  { name: "40-59%", value: 8 },
  { name: "<40%", value: 2 },
];
const COLORS = ['#10b981', '#3b82f6', '#f59e0b', '#ef4444'];

const trendData = [
  { name: "T1", avg: 65 },
  { name: "T2", avg: 72 },
  { name: "Mid", avg: 68 },
  { name: "T3", avg: 78 },
  { name: "Final", avg: 85 },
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

        {/* Student Distribution */}
        <Card className="p-6">
          <h3 className="text-lg font-semibold text-foreground mb-6">
            Student Distribution
          </h3>
          <div className="h-[300px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={studentData}
                  cx="50%"
                  cy="50%"
                  innerRadius={80}
                  outerRadius={110}
                  paddingAngle={5}
                  dataKey="value"
                >
                  {studentData.map((entry, index) => (
                    <Cell key={`cell-${index}`} fill={COLORS[index % COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip 
                  contentStyle={{ borderRadius: "8px", border: "none", boxShadow: "0 4px 6px -1px rgb(0 0 0 / 0.1)" }}
                />
                <Legend verticalAlign="bottom" height={36}/>
              </PieChart>
            </ResponsiveContainer>
          </div>
        </Card>

        {/* Performance Trend */}
        <Card className="p-6">
          <h3 className="text-lg font-semibold text-foreground mb-6">
            Performance Trend
          </h3>
          <div className="h-[300px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={trendData}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="name" axisLine={false} tickLine={false} />
                <YAxis axisLine={false} tickLine={false} domain={[0, 100]} />
                <Tooltip
                  contentStyle={{ borderRadius: "8px", border: "none", boxShadow: "0 4px 6px -1px rgb(0 0 0 / 0.1)" }}
                />
                <Line 
                  type="monotone" 
                  dataKey="avg" 
                  stroke="#890000" 
                  strokeWidth={3}
                  dot={{ r: 6, fill: "#890000", strokeWidth: 2, stroke: "#fff" }}
                  activeDot={{ r: 8 }}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>
    </div>
  );
}
