"use client";

import { useState } from "react";
import { cn } from "@/lib/utils";
import { Bar, BarChart, ResponsiveContainer } from "recharts";
import { useMonitorUptime, useMonitorMetrics } from "@/hooks/useApi";
import { Trash2, PauseCircle, PlayCircle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import { api } from "@/lib/api";
import { useSWRConfig } from "swr";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";

function MonitorTableRow({ monitor }: { monitor: any }) {
  const { uptime } = useMonitorUptime(monitor.id);
  const { metrics } = useMonitorMetrics(monitor.id, "1h");
  const { mutate } = useSWRConfig();
  const [open, setOpen] = useState(false);

  const uptime24h = uptime?.uptime_24h;
  const avgLatency = uptime?.avg_latency_ms;
  const latencyHistory = metrics || [];

  const handleDelete = async () => {
    try {
      await api.delete(`/monitors/${monitor.id}`);
      mutate("/monitors"); // Refresh the monitors list
      setOpen(false);
    } catch (err) {
      alert("Failed to delete monitor");
    }
  };

  const handleTogglePause = async () => {
    try {
      // Optimistically update the local cache if we want, but mutate should be fast enough.
      await api.post(`/monitors/${monitor.id}/pause`, {});
      mutate("/monitors");
    } catch (err) {
      alert("Failed to toggle monitor state");
    }
  };

  return (
    <tr className="hover:bg-muted/10 transition-colors">
      <td className="px-4 py-3">
        <div className="font-medium text-foreground">{monitor.name}</div>
        <div className="text-xs text-muted-foreground">{monitor.url}</div>
      </td>
      <td className="px-4 py-3">
        <div className="flex items-center gap-2">
          {monitor.enabled ? (
            <>
              <span className={cn(
                "w-2 h-2 rounded-full",
                (uptime?.current_status || monitor.status) === "up" ? "bg-success" : 
                (uptime?.current_status || monitor.status) === "down" ? "bg-destructive" : "bg-yellow-500"
              )}></span>
              <span className={cn(
                "capitalize font-medium text-xs",
                (uptime?.current_status || monitor.status) === "up" ? "text-success" : 
                (uptime?.current_status || monitor.status) === "down" ? "text-destructive" : "text-yellow-500"
              )}>{uptime?.current_status || monitor.status}</span>
            </>
          ) : (
            <>
              <span className="w-2 h-2 rounded-full bg-muted-foreground"></span>
              <span className="capitalize font-medium text-xs text-muted-foreground">Paused</span>
            </>
          )}
        </div>
      </td>
      <td className="px-4 py-3">{uptime?.last_check_at && uptime24h != null ? `${uptime24h.toFixed(2)}%` : "—"}</td>
      <td className="px-4 py-3">{uptime?.last_check_at && avgLatency ? `${Math.round(avgLatency)} ms` : "—"}</td>
      <td className="px-4 py-3 text-muted-foreground">
        {uptime?.last_check_at ? new Date(uptime.last_check_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : "Pending"}
      </td>
      <td className="px-4 py-3">
        <div className="flex items-center gap-4">
          <div className="h-8 w-24">
            {latencyHistory.length > 0 ? (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={latencyHistory}>
                  <Bar 
                    dataKey="latency" 
                    fill={(uptime?.current_status || monitor.status) === "up" ? "var(--color-success)" : "var(--color-destructive)"} 
                    radius={[2, 2, 0, 0]} 
                    style={{ fill: (uptime?.current_status || monitor.status) === 'up' ? 'var(--color-success)' : 'var(--color-destructive)' }}
                  />
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <div className="w-full h-full bg-muted/10 rounded border border-border/50"></div>
            )}
          </div>
          <div className="flex items-center gap-2">
            <Switch 
              checked={monitor.enabled} 
              onCheckedChange={handleTogglePause} 
              className="data-[state=checked]:bg-success"
              title={monitor.enabled ? "Pause monitor" : "Resume monitor"}
            />
            <AlertDialog open={open} onOpenChange={setOpen}>
              <AlertDialogTrigger 
                render={
                  <Button 
                    variant="ghost" 
                    size="icon" 
                    className="h-8 w-8 text-muted-foreground hover:text-destructive transition-colors shrink-0" 
                    title="Delete monitor"
                  >
                    <Trash2 className="w-4 h-4" />
                  </Button>
                }
              />
              <AlertDialogContent>
                <AlertDialogHeader>
                  <AlertDialogTitle>Are you absolutely sure?</AlertDialogTitle>
                  <AlertDialogDescription>
                    This will permanently delete the <strong>{monitor.name}</strong> monitor and all of its historical latency data and incidents. This action cannot be undone.
                  </AlertDialogDescription>
                </AlertDialogHeader>
                <AlertDialogFooter>
                  <AlertDialogCancel>Cancel</AlertDialogCancel>
                  <AlertDialogAction onClick={handleDelete} className="bg-destructive hover:bg-destructive/90 text-destructive-foreground">
                    Delete Monitor
                  </AlertDialogAction>
                </AlertDialogFooter>
              </AlertDialogContent>
            </AlertDialog>
          </div>
        </div>
      </td>
    </tr>
  );
}

interface MonitorsTableProps {
  monitors: any[];
}

export function MonitorsTable({ monitors }: MonitorsTableProps) {
  return (
    <div className="bg-card border border-border rounded-xl flex flex-col h-full overflow-hidden min-h-0">
      <div className="px-4 py-3 border-b border-border shrink-0">
        <h2 className="text-sm font-semibold tracking-tight text-foreground">Monitors</h2>
      </div>
      <div className="w-full flex-1 overflow-auto relative">
        <table className="w-full text-sm text-left relative">
          <thead className="text-xs text-muted-foreground uppercase bg-card border-b border-border sticky top-0 z-10">
            <tr>
              <th className="px-4 py-3 font-medium">Name</th>
              <th className="px-4 py-3 font-medium">Status</th>
              <th className="px-4 py-3 font-medium">Uptime (24h)</th>
              <th className="px-4 py-3 font-medium">Latency (Avg)</th>
              <th className="px-4 py-3 font-medium">Last Check</th>
              <th className="px-4 py-3 font-medium">Latency (24h)</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {monitors.map((monitor) => (
              <MonitorTableRow key={monitor.id} monitor={monitor} />
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
