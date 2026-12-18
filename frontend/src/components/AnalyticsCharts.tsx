"use client";

import React from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

interface TrendPoint {
  label: string;
  pass_rate: number;
  passed: number;
  failed: number;
  bugs: number;
}

export function AnalyticsCharts({
  trendSeries,
  severityBreakdown,
}: {
  trendSeries: TrendPoint[];
  severityBreakdown: Record<string, number>;
}) {
  const pieData = [
    { name: "Critical", value: severityBreakdown.critical || 0, color: "#ef4444" },
    { name: "High", value: severityBreakdown.high || 0, color: "#f97316" },
    { name: "Medium", value: severityBreakdown.medium || 0, color: "#eab308" },
    { name: "Low", value: severityBreakdown.low || 0, color: "#38bdf8" },
  ];

  const hasTrend = trendSeries.length > 0;
  const hasBugs = pieData.some((d) => d.value > 0);

  return (
    <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
      <div className="lg:col-span-2 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/80 p-5">
        <div className="flex items-center justify-between mb-4">
          <div>
            <h3 className="text-sm font-semibold text-slate-900 dark:text-white">
              Execution Pass Rate & Stability Trend
            </h3>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Real-time pass rate (%) across recorded test executions
            </p>
          </div>
        </div>
        {hasTrend ? (
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={trendSeries}>
                <defs>
                  <linearGradient id="passGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#6366f1" stopOpacity={0.45} />
                    <stop offset="95%" stopColor="#6366f1" stopOpacity={0.0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.25} />
                <XAxis dataKey="label" stroke="#94a3b8" fontSize={11} />
                <YAxis stroke="#94a3b8" fontSize={11} domain={[0, 100]} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#0f172a",
                    borderColor: "#334155",
                    borderRadius: "8px",
                    color: "#f8fafc",
                  }}
                />
                <Area
                  type="monotone"
                  dataKey="pass_rate"
                  stroke="#6366f1"
                  strokeWidth={2}
                  fillOpacity={1}
                  fill="url(#passGrad)"
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        ) : (
          <div className="h-64 flex items-center justify-center text-sm text-slate-500">
            Execute a test run to populate real execution trend telemetry.
          </div>
        )}
      </div>

      <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/80 p-5">
        <h3 className="text-sm font-semibold text-slate-900 dark:text-white">
          Bug Severity Distribution
        </h3>
        <p className="text-xs text-slate-500 dark:text-slate-400 mb-4">
          AI-classified defects by severity
        </p>
        {hasBugs ? (
          <div className="h-52 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={pieData}
                  dataKey="value"
                  nameKey="name"
                  innerRadius={45}
                  outerRadius={75}
                  paddingAngle={4}
                >
                  {pieData.map((entry) => (
                    <Cell key={entry.name} fill={entry.color} />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </div>
        ) : (
          <div className="h-52 flex items-center justify-center text-sm text-slate-500">
            No defects detected yet.
          </div>
        )}
        <div className="grid grid-cols-2 gap-2 mt-2">
          {pieData.map((item) => (
            <div key={item.name} className="flex items-center justify-between text-xs px-2 py-1 rounded bg-slate-100 dark:bg-slate-800/70">
              <span className="flex items-center gap-1.5 text-slate-700 dark:text-slate-300">
                <span className="h-2 w-2 rounded-full" style={{ backgroundColor: item.color }} />
                {item.name}
              </span>
              <span className="font-semibold">{item.value}</span>
            </div>
          ))}
        </div>
      </div>

      {hasTrend && (
        <div className="lg:col-span-3 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/80 p-5">
          <h3 className="text-sm font-semibold text-slate-900 dark:text-white mb-3">
            Passed vs Failed Breakdown per Run
          </h3>
          <div className="h-52 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={trendSeries}>
                <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.25} />
                <XAxis dataKey="label" stroke="#94a3b8" fontSize={11} />
                <YAxis stroke="#94a3b8" fontSize={11} />
                <Tooltip />
                <Bar dataKey="passed" fill="#10b981" radius={[4, 4, 0, 0]} />
                <Bar dataKey="failed" fill="#ef4444" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}
    </div>
  );
}
