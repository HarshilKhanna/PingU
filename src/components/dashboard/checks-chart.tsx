"use client";

import { Bar, BarChart, ResponsiveContainer, XAxis, YAxis, Tooltip } from "recharts";

export function ChecksChart({ data = [] }: { data?: any[] }) {
  return (
    <div className="border border-border rounded-xl bg-card overflow-hidden h-[240px] shrink-0 flex flex-col">
      <div className="px-4 py-3 border-b border-border flex justify-between items-center">
        <h2 className="text-sm font-semibold tracking-tight text-foreground">Checks per Hour</h2>
      </div>
      <div className="flex-1 p-4 pb-0">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ top: 0, right: 0, left: -20, bottom: 0 }}>
            <XAxis 
              dataKey="time" 
              axisLine={false} 
              tickLine={false} 
              tick={{ fontSize: 10, fill: "var(--muted-foreground)" }} 
              dy={10}
              tickFormatter={(val) => {
                const d = new Date(val);
                return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
              }}
            />
            <YAxis axisLine={false} tickLine={false} tick={{ fontSize: 10, fill: "var(--muted-foreground)" }} />
            <Tooltip 
              cursor={{ fill: "var(--muted)" }}
              contentStyle={{ backgroundColor: "var(--popover)", border: "1px solid var(--border)", borderRadius: "8px" }}
              itemStyle={{ color: "var(--foreground)" }}
            />
            <Bar dataKey="checks" fill="#ffffff" radius={[2, 2, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
