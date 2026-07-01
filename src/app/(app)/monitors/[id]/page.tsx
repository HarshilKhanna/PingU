"use client";

import { useMonitor, useIncidents, useMonitorMetrics, useMonitorUptime } from "@/hooks/useApi";
import { Breadcrumb, BreadcrumbItem, BreadcrumbLink, BreadcrumbList, BreadcrumbPage, BreadcrumbSeparator } from "@/components/ui/breadcrumb";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { BarChart, Bar, ResponsiveContainer, YAxis, XAxis, Tooltip } from "recharts";
import { MoreHorizontal, Globe } from "lucide-react";
import { useParams } from "next/navigation";
import { cn } from "@/lib/utils";

export default function MonitorDetailPage() {
  const params = useParams();
  const monitorId = params.id as string;
  
  const { monitor, isLoading: isLoadingMonitor } = useMonitor(monitorId);
  const { incidents, isLoading: isLoadingIncidents } = useIncidents();
  const { metrics } = useMonitorMetrics(monitorId, "24h");
  const { uptime } = useMonitorUptime(monitorId);

  if (isLoadingMonitor || !monitor) {
    return (
      <div className="space-y-6 max-w-[1400px] mx-auto w-full pb-10 animate-pulse">
        <div className="h-8 bg-muted/40 rounded w-1/4"></div>
        <div className="h-32 bg-muted/20 rounded"></div>
        <div className="h-64 bg-muted/20 rounded"></div>
      </div>
    );
  }

  const monitorIncidents = (incidents || []).filter((i: any) => i.monitor_id === monitor.id).map((inc: any) => ({
    id: inc.id,
    title: `Issue on ${monitor.name}`,
    status: inc.status === "open" ? "down" : "resolved",
    startedAt: new Date(inc.started_at).toLocaleString(),
    duration: "See details",
    rootCause: "Under investigation",
  }));

  const isUp = monitor.status === "up";
  const isDown = monitor.status === "down";

  return (
    <div className="space-y-6 max-w-[1400px] mx-auto w-full pb-10">
      <div className="flex items-center justify-between">
        <Breadcrumb>
          <BreadcrumbList>
            <BreadcrumbItem>
              <BreadcrumbLink href="/dashboard" className="text-muted-foreground">Home</BreadcrumbLink>
            </BreadcrumbItem>
            <BreadcrumbSeparator />
            <BreadcrumbItem>
              <BreadcrumbLink href="/monitors" className="text-muted-foreground">Monitors</BreadcrumbLink>
            </BreadcrumbItem>
            <BreadcrumbSeparator />
            <BreadcrumbItem>
              <BreadcrumbPage className="text-foreground">{monitor.name}</BreadcrumbPage>
            </BreadcrumbItem>
          </BreadcrumbList>
        </Breadcrumb>
        <div className="flex items-center gap-2">
          <Button variant="outline" className="rounded-full px-4 h-8 text-xs font-semibold bg-transparent border-border">Pause Monitor</Button>
          <Button variant="outline" size="icon" className="h-8 w-8 rounded-full bg-transparent border-border">
            <MoreHorizontal className="w-4 h-4 text-foreground" />
          </Button>
        </div>
      </div>

      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <span className={cn(
            "w-3 h-3 rounded-full",
            isUp ? "bg-success" : isDown ? "bg-destructive" : "bg-yellow-500"
          )}></span>
          <h1 className="text-3xl font-semibold tracking-tight">{monitor.name}</h1>
        </div>
        <div className="flex gap-2 items-center text-xs text-muted-foreground bg-muted/20 px-3 py-1.5 rounded-full border border-border">
          <Globe className="w-3.5 h-3.5" />
          {monitor.regions?.join(", ") || "Global"}
        </div>
      </div>
      <p className="text-success text-sm font-medium">{monitor.url}</p>

      <Card className="bg-card border-border overflow-hidden">
        <CardContent className="p-0">
          <div className="grid grid-cols-2 md:grid-cols-6 divide-y md:divide-y-0 md:divide-x divide-border">
            <div className="p-4 flex flex-col justify-center">
              <span className="text-xs text-muted-foreground mb-1">Status</span>
              <div className="flex items-center gap-2">
                <span className={cn(
                  "w-2 h-2 rounded-full",
                  isUp ? "bg-success" : isDown ? "bg-destructive" : "bg-yellow-500"
                )}></span>
                <span className={cn(
                  "font-semibold text-sm capitalize",
                  isUp ? "text-success" : isDown ? "text-destructive" : "text-yellow-500"
                )}>{monitor.status}</span>
              </div>
            </div>
            <div className="p-4 flex flex-col justify-center">
              <span className="text-xs text-muted-foreground mb-1">Uptime (24h)</span>
              <span className="font-semibold text-sm text-foreground">{uptime?.uptime_24h != null ? `${uptime.uptime_24h.toFixed(2)}%` : "—"}</span>
            </div>
            <div className="p-4 flex flex-col justify-center">
              <span className="text-xs text-muted-foreground mb-1">Uptime (7d)</span>
              <span className="font-semibold text-sm text-foreground">{uptime?.uptime_7d != null ? `${uptime.uptime_7d.toFixed(2)}%` : "—"}</span>
            </div>
            <div className="p-4 flex flex-col justify-center">
              <span className="text-xs text-muted-foreground mb-1">Uptime (30d)</span>
              <span className="font-semibold text-sm text-foreground">{uptime?.uptime_30d != null ? `${uptime.uptime_30d.toFixed(2)}%` : "—"}</span>
            </div>
            <div className="p-4 flex flex-col justify-center">
              <span className="text-xs text-muted-foreground mb-1">Avg Latency</span>
              <span className="font-semibold text-sm text-foreground">{uptime?.avg_latency_ms ? `${Math.round(uptime.avg_latency_ms)} ms` : "—"}</span>
            </div>
            <div className="p-4 flex flex-col justify-center">
              <span className="text-xs text-muted-foreground mb-1">Last Check</span>
              <span className="font-semibold text-sm text-foreground">{uptime?.last_check_at ? new Date(uptime.last_check_at).toLocaleTimeString() : "Pending"}</span>
            </div>
          </div>
        </CardContent>
      </Card>

      <Card className="bg-card border-border">
        <div className="px-6 py-4 border-b border-border flex justify-between items-center">
          <h2 className="text-sm font-semibold tracking-tight">Latency Over Time</h2>
          <Button variant="ghost" size="sm" className="text-xs h-7 font-normal border border-border">Last 24 hours <span className="ml-2 text-[8px]">▼</span></Button>
        </div>
        <CardContent className="h-[240px] w-full p-6 pb-2">
          {metrics && metrics.length > 0 ? (
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={metrics} margin={{ top: 0, right: 0, bottom: 0, left: -20 }}>
                <XAxis dataKey="time" stroke="var(--muted-foreground)" fontSize={10} tickLine={false} axisLine={false} dy={10} />
                <YAxis stroke="var(--muted-foreground)" fontSize={10} tickLine={false} axisLine={false} tickFormatter={(value) => `${value} ms`} />
                <Tooltip 
                  cursor={{ fill: "var(--muted)" }}
                  contentStyle={{ backgroundColor: 'var(--popover)', borderColor: 'var(--border)', borderRadius: '8px' }}
                  itemStyle={{ color: 'var(--foreground)' }}
                />
                <Bar 
                  dataKey="latency" 
                  fill="#ffffff" 
                  radius={[2, 2, 0, 0]} 
                  barSize={4}
                />
              </BarChart>
            </ResponsiveContainer>
          ) : (
            <div className="w-full h-full flex items-center justify-center text-muted-foreground text-xs">
              No latency data available
            </div>
          )}
        </CardContent>
      </Card>

      <div className="space-y-4">
        <h2 className="text-sm font-semibold tracking-tight">Incident History</h2>
        <Card className="bg-card border-border overflow-hidden">
          {isLoadingIncidents ? (
            <div className="p-8 text-center text-muted-foreground text-sm animate-pulse">Loading...</div>
          ) : monitorIncidents.length === 0 ? (
            <div className="p-8 text-center text-muted-foreground text-sm">
              No incidents recorded for this monitor.
            </div>
          ) : (
            <div className="divide-y divide-border">
              {monitorIncidents.map((incident: any) => (
                <div key={incident.id} className="p-4 flex items-center justify-between hover:bg-muted/10 transition-colors">
                  <div className="flex items-center gap-4 min-w-[200px]">
                    <span className={cn(
                      "w-2 h-2 rounded-full",
                      incident.status === "down" ? "bg-destructive" : 
                      incident.status === "resolved" ? "bg-success" : "bg-yellow-500"
                    )}></span>
                    <span className={cn(
                      "text-xs font-semibold uppercase tracking-wider",
                      incident.status === "down" ? "text-destructive" : 
                      incident.status === "resolved" ? "text-success" : "text-yellow-500"
                    )}>{incident.status}</span>
                  </div>
                  <div className="flex-1 text-sm text-foreground truncate pl-4 pr-8">{incident.startedAt}</div>
                  <div className="flex-1 text-sm text-foreground truncate px-4">Duration: {incident.duration}</div>
                  <div className="flex-2 text-sm text-foreground truncate px-4">{incident.rootCause || incident.title}</div>
                  <div className="pl-4">
                    <span className="text-[10px] text-muted-foreground">▼</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
