"use client";

import { Activity } from "lucide-react";

export function TopRegions({ regions = [] }: { regions?: any[] }) {
  return (
    <div className="border border-border rounded-xl bg-card overflow-hidden flex flex-col flex-1 min-h-0">
      <div className="px-4 py-3 border-b border-border shrink-0">
        <h2 className="text-sm font-semibold tracking-tight text-foreground">Top Regions by Latency</h2>
      </div>
      <div className="flex-1 overflow-auto">
        {regions.length === 0 ? (
          <div className="flex flex-col items-center justify-center h-full text-muted-foreground text-xs py-10">
            No region data available
          </div>
        ) : (
          <div className="divide-y divide-border">
            {regions.map((region, i) => (
              <div key={region.name} className="flex justify-between items-center py-2 px-2 hover:bg-muted/30 rounded-md transition-colors">
                <span className="text-muted-foreground">{region.name}</span>
                <span className="font-medium text-foreground">{region.latency} ms</span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
