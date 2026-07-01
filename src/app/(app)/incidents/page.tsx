"use client";

import { useState, useMemo, useCallback } from "react";
import { useIncidents, useMonitors } from "@/hooks/useApi";
import { api } from "@/lib/api";
import { toast } from "sonner";
import {
  Breadcrumb,
  BreadcrumbItem,
  BreadcrumbLink,
  BreadcrumbList,
  BreadcrumbPage,
  BreadcrumbSeparator,
} from "@/components/ui/breadcrumb";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { DropdownMenu, DropdownMenuTrigger, DropdownMenuContent, DropdownMenuItem } from "@/components/ui/dropdown-menu";
import {
  Download,
  ChevronDown,
  ChevronUp,
  ChevronLeft,
  ChevronRight,
  AlertTriangle,
  CheckCircle2,
  Filter,
  X,
  Search,
  RefreshCw,
  Globe,
  Copy,
} from "lucide-react";
import { cn } from "@/lib/utils";
import Link from "next/link";

// ─── helpers ──────────────────────────────────────────────────────

function formatDuration(startedAt: string, resolvedAt?: string | null): string {
  const start = new Date(startedAt).getTime();
  const end = resolvedAt ? new Date(resolvedAt).getTime() : Date.now();
  const ms = end - start;
  if (ms < 0) return "—";
  const secs = Math.floor(ms / 1000);
  if (secs < 60) return `${secs}s`;
  const mins = Math.floor(secs / 60);
  if (mins < 60) return `${mins}m ${secs % 60}s`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs}h ${mins % 60}m`;
  return `${Math.floor(hrs / 24)}d ${hrs % 24}h`;
}

function formatTs(iso: string): string {
  return new Date(iso).toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function timeAgo(iso: string): string {
  const ms = Date.now() - new Date(iso).getTime();
  const mins = Math.floor(ms / 60000);
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs}h ago`;
  return `${Math.floor(hrs / 24)}d ago`;
}

function severityBadge(severity: string) {
  const map: Record<string, { label: string; cls: string }> = {
    critical: { label: "Downtime",      cls: "border-red-500/30 text-red-500" },
    warning:  { label: "Latency Spike", cls: "border-yellow-500/30 text-yellow-500" },
    info:     { label: "Resolved",      cls: "border-green-500/30 text-green-500" },
  };
  const { label, cls } = map[severity] ?? map.warning;
  return (
    <span className={cn("text-[10px] font-medium px-2.5 py-0.5 rounded-full tracking-wide border bg-transparent", cls)}>
      {label}
    </span>
  );
}

// ─── Excel export ─────────────────────────────────────────────────

async function exportToExcel(incidents: any[]) {
  const XLSX = await import("xlsx");
  const rows = incidents.map((inc) => ({
    "Monitor":       inc.monitor_name || inc.monitor_id,
    "Status":        inc.status,
    "Severity":      inc.severity === "warning" ? "Latency Spike" : inc.severity === "critical" ? "Critical" : inc.severity,
    "Started":       inc.started_at ? new Date(inc.started_at).toLocaleString() : "",
    "Resolved":      inc.resolved_at ? new Date(inc.resolved_at).toLocaleString() : "Ongoing",
    "Duration":      inc.resolved_at
                       ? formatDuration(inc.started_at, inc.resolved_at)
                       : "Ongoing",
    "Region":        inc.region ?? "—",
    "Error Message": inc.error_message ?? "—",
  }));

  const ws = XLSX.utils.json_to_sheet(rows);
  ws["!cols"] = [
    { wch: 22 }, { wch: 10 }, { wch: 10 },
    { wch: 22 }, { wch: 22 }, { wch: 12 },
    { wch: 10 }, { wch: 40 },
  ];
  const wb = XLSX.utils.book_new();
  XLSX.utils.book_append_sheet(wb, ws, "Incidents");
  XLSX.writeFile(wb, `pingu-incidents-${new Date().toISOString().slice(0, 10)}.xlsx`);
}

// ─── SidePanel Component ──────────────────────────────────────────

function SidePanel({ incident, monitorNameMap, monitorUrlMap, onClose, onAcknowledge }: { incident: any; monitorNameMap: Record<string, string>; monitorUrlMap: Record<string, string>; onClose: () => void; onAcknowledge: (id: string) => void }) {
  const monitorName = incident.monitor_name || monitorNameMap[incident.monitor_id] || `Monitor ${incident.monitor_id.slice(0, 8)}`;
  const isOpen = incident.status === "open";
  const duration = formatDuration(incident.started_at, incident.resolved_at);
  const monitorUrl = monitorUrlMap[incident.monitor_id] || "Unknown URL";
  const [acknowledging, setAcknowledging] = useState(false);

  const handleAck = async () => {
    setAcknowledging(true);
    await onAcknowledge(incident.id);
    setAcknowledging(false);
  };

  return (
    <div className="w-[380px] shrink-0 border border-border rounded-xl bg-[#0F0F0F] flex flex-col h-full relative">
      <button onClick={onClose} className="absolute top-4 right-4 text-muted-foreground hover:text-foreground">
        <X className="w-5 h-5" />
      </button>

      <div className="p-6 border-b border-border/50">
        <div className="flex items-center gap-2 mb-4">
          <span className={cn("text-[10px] font-bold px-2 py-0.5 rounded-sm uppercase tracking-wider", isOpen ? "bg-red-500/10 text-red-500 border border-red-500/20" : "bg-green-500/10 text-green-500 border border-green-500/20")}>
            {isOpen ? "OPEN" : "RESOLVED"}
          </span>
          <span className="text-xs text-muted-foreground font-mono">Incident #{incident.id.slice(0, 16).toUpperCase()}</span>
        </div>

        <div className="flex items-center gap-3 mb-2">
          <h2 className="text-2xl font-bold text-foreground">{monitorName}</h2>
          {severityBadge(incident.severity)}
        </div>

        <div className="flex items-center gap-2 text-sm text-muted-foreground">
          <Globe className="w-4 h-4" />
          <span className="truncate">{monitorUrl}</span>
          <Copy
            className="w-4 h-4 cursor-pointer hover:text-foreground transition-colors"
            onClick={() => { navigator.clipboard.writeText(monitorUrl); }}
          />
        </div>
      </div>

      <div className="flex-1 overflow-y-auto p-6 space-y-8">
        <div className="grid grid-cols-2 gap-y-6 gap-x-4">
          <div>
            <p className="text-xs text-muted-foreground mb-1">Status</p>
            <p className={cn("text-sm font-medium", isOpen ? "text-red-500" : "text-green-500")}>
              {isOpen ? "Open" : "Resolved"}
            </p>
          </div>
          <div>
            <p className="text-xs text-muted-foreground mb-1">Severity</p>
            <p className="text-sm font-medium text-foreground">{incident.severity === 'warning' ? 'Latency Spike' : incident.severity === 'critical' ? 'Downtime' : 'Resolved'}</p>
          </div>
          <div>
            <p className="text-xs text-muted-foreground mb-1">Started</p>
            <p className="text-sm font-medium text-foreground">{formatTs(incident.started_at)} ({timeAgo(incident.started_at)})</p>
          </div>
          <div>
            <p className="text-xs text-muted-foreground mb-1">Duration</p>
            <p className="text-sm font-medium text-foreground">{duration}</p>
          </div>
          <div>
            <p className="text-xs text-muted-foreground mb-1">Monitor</p>
            <p className="text-sm font-medium text-foreground">{monitorName}</p>
          </div>
          <div>
            <p className="text-xs text-muted-foreground mb-1">Region</p>
            <p className="text-sm font-medium text-foreground">{incident.region || "—"}</p>
          </div>
        </div>

        {incident.error_message && (
          <div>
            <h4 className="text-sm font-bold text-foreground mb-2">Error Details</h4>
            <p className="text-sm text-muted-foreground leading-relaxed font-mono bg-muted/10 rounded-lg p-3 break-all">
              {incident.error_message}
            </p>
          </div>
        )}

        <div>
          <h4 className="text-sm font-bold text-foreground mb-3">Timeline</h4>
          <div className="relative pl-4 border-l border-border/50 space-y-6">
            {incident.resolved_at && (
              <div className="relative">
                <span className="absolute -left-[21px] top-1.5 w-2 h-2 rounded-full bg-green-500" />
                <div className="flex justify-between items-start mb-1">
                  <span className="text-sm font-medium text-foreground">Incident resolved</span>
                  <span className="text-xs text-muted-foreground">{formatTs(incident.resolved_at)}</span>
                </div>
                <p className="text-xs text-muted-foreground">Duration: {duration}</p>
              </div>
            )}
            <div className="relative">
              <span className="absolute -left-[21px] top-1.5 w-2 h-2 rounded-full bg-red-500" />
              <div className="flex justify-between items-start mb-1">
                <span className="text-sm font-medium text-foreground">Incident opened</span>
                <span className="text-xs text-muted-foreground">{formatTs(incident.started_at)}</span>
              </div>
              <p className="text-xs text-muted-foreground">{incident.error_message || `Severity: ${incident.severity}`}</p>
            </div>
          </div>
        </div>
      </div>

      <div className="p-6 border-t border-border/50 flex items-center gap-3">
        <Link href={`/monitors/${incident.monitor_id}`} className="flex-1">
          <Button variant="default" className="w-full bg-foreground text-background hover:bg-foreground/90 rounded-md font-medium h-10">
            View Monitor
          </Button>
        </Link>
        {isOpen && (
          <Button
            variant="outline"
            className="flex-1 border-border bg-transparent hover:bg-muted/10 rounded-md font-medium h-10"
            onClick={handleAck}
            disabled={acknowledging}
          >
            {acknowledging ? "Resolving…" : "Acknowledge"}
          </Button>
        )}
      </div>
    </div>
  );
}

// ─── Page ─────────────────────────────────────────────────────────

const STATUS_FILTERS = ["all", "open", "resolved"] as const;
type StatusFilter = (typeof STATUS_FILTERS)[number];

const SEVERITY_FILTERS = ["all", "warning", "critical", "info"] as const;

const PAGE_SIZE = 10;

export default function IncidentsPage() {
  const { incidents, isLoading, mutate } = useIncidents();
  const { monitors } = useMonitors();

  const [statusFilter, setStatusFilter] = useState<StatusFilter>("all");
  const [severityFilter, setSeverityFilter] = useState<string>("all");
  const [monitorFilter, setMonitorFilter] = useState<string>("all");
  const [searchQuery, setSearchQuery] = useState("");
  const [page, setPage] = useState(1);
  const [selectedIncidentId, setSelectedIncidentId] = useState<string | null>(null);

  // Build monitor maps from monitors list
  const { monitorNameMap, monitorUrlMap } = useMemo(() => {
    const names: Record<string, string> = {};
    const urls: Record<string, string> = {};
    (monitors || []).forEach((mon: any) => { 
      names[mon.id] = mon.name; 
      urls[mon.id] = mon.url;
    });
    return { monitorNameMap: names, monitorUrlMap: urls };
  }, [monitors]);

  const filtered = useMemo(() => {
    return (incidents || []).filter((inc: any) => {
      if (statusFilter !== "all" && inc.status !== statusFilter) return false;
      if (severityFilter !== "all" && inc.severity !== severityFilter) return false;
      if (monitorFilter !== "all" && inc.monitor_id !== monitorFilter) return false;
      
      if (searchQuery.trim()) {
        const q = searchQuery.toLowerCase();
        const monName = monitorNameMap[inc.monitor_id] || "";
        const idMatch = inc.id?.toLowerCase().includes(q);
        const nameMatch = monName.toLowerCase().includes(q);
        if (!idMatch && !nameMatch) return false;
      }

      return true;
    });
  }, [incidents, statusFilter, severityFilter, monitorFilter, searchQuery, monitorNameMap]);

  // Reset to page 1 whenever filters change
  const prevFilters = useMemo(() => ({ statusFilter, severityFilter, monitorFilter, searchQuery }), [statusFilter, severityFilter, monitorFilter, searchQuery]);
  useMemo(() => { setPage(1); }, [prevFilters]);

  const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const paginated = filtered.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);

  const openCount = (incidents || []).filter((i: any) => i.status === "open").length;
  const resolvedCount = (incidents || []).filter((i: any) => i.status === "resolved").length;
  const totalCount = (incidents || []).length;

  // Compute MTTR from resolved incidents
  const mttr = useMemo(() => {
    const resolved = (incidents || []).filter((i: any) => i.status === "resolved" && i.resolved_at);
    if (!resolved.length) return null;
    const avgMs = resolved.reduce((acc: number, i: any) => {
      return acc + (new Date(i.resolved_at).getTime() - new Date(i.started_at).getTime());
    }, 0) / resolved.length;
    const secs = Math.floor(avgMs / 1000);
    if (secs < 60) return `${secs}s`;
    const mins = Math.floor(secs / 60);
    if (mins < 60) return `${mins}m ${secs % 60}s`;
    return `${Math.floor(mins / 60)}h ${mins % 60}m`;
  }, [incidents]);

  const selectedIncident = useMemo(() => {
    return selectedIncidentId ? incidents?.find((i: any) => i.id === selectedIncidentId) : null;
  }, [selectedIncidentId, incidents]);

  const handleAcknowledge = useCallback(async (incidentId: string) => {
    try {
      await api.post(`/incidents/${incidentId}/resolve`, {});
      await mutate();
      toast.success("Incident resolved");
      setSelectedIncidentId(null);
    } catch {
      toast.error("Failed to resolve incident");
    }
  }, [mutate]);

  return (
    <div className="flex flex-col h-full space-y-3 max-w-[1600px] mx-auto w-full pb-1">
      
      {/* ── Header ── */}
      <div className="flex items-center justify-between">
          <Breadcrumb>
            <BreadcrumbList>
              <BreadcrumbItem>
                <BreadcrumbLink href="/dashboard" className="text-muted-foreground text-sm">Home</BreadcrumbLink>
              </BreadcrumbItem>
              <BreadcrumbSeparator />
              <BreadcrumbItem>
                <BreadcrumbPage className="text-foreground text-sm">Incidents</BreadcrumbPage>
              </BreadcrumbItem>
            </BreadcrumbList>
          </Breadcrumb>

          <div className="flex items-center gap-3">
            <Button
              variant="outline"
              className="h-9 text-xs font-medium px-4 border-border bg-transparent rounded-lg flex items-center gap-2"
              onClick={() => exportToExcel(filtered)}
              disabled={!filtered.length}
            >
              <Download className="w-3.5 h-3.5" />
              Export
            </Button>
            <Button
              variant="outline"
              size="icon"
              className="h-9 w-9 border-border bg-transparent rounded-lg flex items-center justify-center text-muted-foreground"
              onClick={() => mutate()}
            >
              <RefreshCw className="w-4 h-4" />
            </Button>
          </div>
        </div>

        {/* ── Stats strip ── */}
        <div className="grid grid-cols-4 gap-4 shrink-0">
          <div className="border border-border rounded-xl bg-[#0F0F0F] p-4">
            <p className="text-[10px] text-muted-foreground uppercase tracking-widest font-bold mb-1">TOTAL INCIDENTS</p>
            <p className="text-3xl font-bold text-foreground">{totalCount}</p>
            <p className="text-[11px] text-muted-foreground mt-1">Across all monitors</p>
          </div>
          <div className="border border-border rounded-xl bg-[#0F0F0F] p-4">
            <p className="text-[10px] text-muted-foreground uppercase tracking-widest font-bold mb-1">OPEN</p>
            <p className="text-3xl font-bold text-red-500">{openCount}</p>
            <p className="text-[11px] text-muted-foreground mt-1">Currently open</p>
          </div>
          <div className="border border-border rounded-xl bg-[#0F0F0F] p-4">
            <p className="text-[10px] text-muted-foreground uppercase tracking-widest font-bold mb-1">RESOLVED</p>
            <p className="text-3xl font-bold text-foreground">{resolvedCount}</p>
            <p className="text-[11px] text-green-500 mt-1">Resolved total</p>
          </div>
          <div className="border border-border rounded-xl bg-[#0F0F0F] p-4">
            <p className="text-[10px] text-muted-foreground uppercase tracking-widest font-bold mb-1">MTTR</p>
            <p className="text-3xl font-bold text-foreground">{mttr ?? "—"}</p>
            <p className="text-[11px] text-muted-foreground mt-1">Mean time to resolution</p>
          </div>
        </div>

        {/* ── Filter bar ── */}
        <div className="flex items-center gap-3">
          <Filter className="w-4 h-4 text-muted-foreground" />
          
          <DropdownMenu>
            <DropdownMenuTrigger render={<Button variant="outline" className="h-9 px-4 text-xs font-medium bg-transparent border-border rounded-lg justify-between w-[130px]" />}>
              {statusFilter === "all" ? "All Status" : statusFilter === "open" ? "Open" : "Resolved"} <ChevronDown className="w-3.5 h-3.5 text-muted-foreground" />
            </DropdownMenuTrigger>
            <DropdownMenuContent align="start" className="w-[130px]">
              <DropdownMenuItem onClick={() => setStatusFilter("all")}>All Status</DropdownMenuItem>
              <DropdownMenuItem onClick={() => setStatusFilter("open")}>Open</DropdownMenuItem>
              <DropdownMenuItem onClick={() => setStatusFilter("resolved")}>Resolved</DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
          
          <DropdownMenu>
            <DropdownMenuTrigger render={<Button variant="outline" className="h-9 px-4 text-xs font-medium bg-transparent border-border rounded-lg justify-between w-[140px] capitalize" />}>
              {severityFilter === "all" ? "All Severity" : severityFilter === "warning" ? "Latency Spike" : severityFilter === "critical" ? "Downtime" : severityFilter === "info" ? "Resolved" : severityFilter} <ChevronDown className="w-3.5 h-3.5 text-muted-foreground" />
            </DropdownMenuTrigger>
            <DropdownMenuContent align="start" className="w-[150px]">
              <DropdownMenuItem onClick={() => setSeverityFilter("all")}>All Severity</DropdownMenuItem>
              <DropdownMenuItem onClick={() => setSeverityFilter("critical")}>Downtime</DropdownMenuItem>
              <DropdownMenuItem onClick={() => setSeverityFilter("warning")}>Latency Spike</DropdownMenuItem>
              <DropdownMenuItem onClick={() => setSeverityFilter("info")}>Resolved</DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>

          <DropdownMenu>
            <DropdownMenuTrigger render={<Button variant="outline" className="h-9 px-4 text-xs font-medium bg-transparent border-border rounded-lg justify-between w-[150px] truncate" />}>
              <span className="truncate">{monitorFilter === "all" ? "All Monitors" : monitorNameMap[monitorFilter] || "Unknown"}</span>
              <ChevronDown className="w-3.5 h-3.5 text-muted-foreground shrink-0 ml-2" />
            </DropdownMenuTrigger>
            <DropdownMenuContent align="start" className="w-[200px] max-h-[300px] overflow-y-auto">
              <DropdownMenuItem onClick={() => setMonitorFilter("all")}>All Monitors</DropdownMenuItem>
              {(monitors || []).map((mon: any) => (
                <DropdownMenuItem key={mon.id} onClick={() => setMonitorFilter(mon.id)}>
                  {mon.name}
                </DropdownMenuItem>
              ))}
            </DropdownMenuContent>
          </DropdownMenu>

          <div className="ml-auto relative w-[240px]">
            <Search className="w-4 h-4 text-muted-foreground absolute right-3 top-1/2 -translate-y-1/2" />
            <Input 
              placeholder="Search incidents..." 
              className="h-9 bg-transparent border-border rounded-lg text-xs placeholder:text-muted-foreground pr-10"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
            />
          </div>
        </div>

      {/* ── Table & Side Panel Wrapper ── */}
      <div className="flex items-start gap-4 flex-1 min-h-0 pb-4">
        
        {/* ── Incident Table ── */}
        <div className="flex-1 min-w-0 border border-border rounded-xl bg-[#0F0F0F] flex flex-col h-full">
          <div className="grid grid-cols-[120px_2fr_1fr_1.5fr_1fr_40px] gap-4 px-6 py-4 border-b border-border/50 items-center bg-[#0F0F0F] z-10 sticky top-0">
            <span className="text-[10px] font-bold text-muted-foreground uppercase tracking-wider">STATUS</span>
            <span className="text-[10px] font-bold text-muted-foreground uppercase tracking-wider">INCIDENT</span>
            <span className="text-[10px] font-bold text-muted-foreground uppercase tracking-wider">SEVERITY</span>
            <span className="text-[10px] font-bold text-muted-foreground uppercase tracking-wider">STARTED</span>
            <span className="text-[10px] font-bold text-muted-foreground uppercase tracking-wider">DURATION</span>
            <span />
          </div>

          <div className="flex flex-col flex-1 overflow-y-auto">
            {paginated.map((incident: any) => {
              const monitorName = incident.monitor_name || monitorNameMap[incident.monitor_id] || `Monitor ${incident.monitor_id.slice(0, 8)}`;
              const monitorUrl = monitorUrlMap[incident.monitor_id] || "Unknown URL";
              const isOpen = incident.status === "open";
              const duration = formatDuration(incident.started_at, incident.resolved_at);
              const isSelected = selectedIncidentId === incident.id;

              return (
                <button
                  key={incident.id}
                  onClick={() => setSelectedIncidentId(incident.id)}
                  className={cn(
                    "grid grid-cols-[120px_2fr_1fr_1.5fr_1fr_40px] gap-4 px-6 py-5 border-b border-border/30 items-center text-left hover:bg-muted/5 transition-colors last:border-0",
                    isSelected && "bg-muted/10"
                  )}
                >
                  <div className="flex items-center gap-2">
                    <span className={cn("w-2 h-2 rounded-full", isOpen ? "bg-red-500" : "bg-green-500")} />
                    <span className="text-[11px] font-medium tracking-wide uppercase text-muted-foreground">
                      {isOpen ? "OPEN" : "RESOLVED"}
                    </span>
                  </div>

                  <div>
                    <p className="text-sm font-medium text-foreground">{monitorName}</p>
                    <p className="text-xs text-muted-foreground mt-0.5">{monitorUrl}</p>
                  </div>

                  <div>
                    {severityBadge(incident.severity)}
                  </div>

                  <div>
                    <p className="text-sm text-foreground">{formatTs(incident.started_at)}</p>
                    <p className="text-xs text-muted-foreground mt-0.5">{timeAgo(incident.started_at)}</p>
                  </div>

                  <div>
                    <p className="text-sm text-foreground">{duration}</p>
                  </div>

                  <div className="flex justify-end">
                    <ChevronRight className="w-4 h-4 text-muted-foreground" />
                  </div>
                </button>
              );
            })}
          </div>

          {/* Table Footer */}
          <div className="px-6 py-4 border-t border-border/50 flex items-center justify-between bg-card/30">
            <span className="text-xs text-muted-foreground">
              Showing {filtered.length === 0 ? 0 : (page - 1) * PAGE_SIZE + 1} to {Math.min(page * PAGE_SIZE, filtered.length)} of {filtered.length} incidents
            </span>

            <div className="flex items-center gap-1">
              <button
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                disabled={page === 1}
                className="h-8 w-8 flex items-center justify-center rounded-md bg-[#1A1A1A] text-muted-foreground hover:text-foreground transition-colors disabled:opacity-50"
              >
                <ChevronLeft className="w-4 h-4" />
              </button>
              
              {(() => {
                if (totalPages <= 5) {
                  return Array.from({ length: totalPages }, (_, i) => i + 1).map(p => (
                    <button
                      key={p}
                      onClick={() => setPage(p)}
                      className={cn("h-8 w-8 flex items-center justify-center rounded-md text-xs font-medium transition-colors", page === p ? "bg-[#2A2A2A] text-foreground" : "bg-transparent text-muted-foreground hover:bg-[#1A1A1A]")}
                    >
                      {p}
                    </button>
                  ));
                }

                const items = page <= 3 
                  ? [1, 2, 3, 4, "...", totalPages] 
                  : page >= totalPages - 2 
                    ? [1, "...", totalPages - 3, totalPages - 2, totalPages - 1, totalPages] 
                    : [1, "...", page - 1, page, page + 1, "...", totalPages];

                return items.map((item, idx) => {
                  if (item === "...") {
                    return <span key={`ellipsis-${idx}`} className="h-8 w-8 flex items-center justify-center text-xs text-muted-foreground">...</span>;
                  }
                  const p = item as number;
                  return (
                    <button
                      key={p}
                      onClick={() => setPage(p)}
                      className={cn("h-8 w-8 flex items-center justify-center rounded-md text-xs font-medium transition-colors", page === p ? "bg-[#2A2A2A] text-foreground" : "bg-transparent text-muted-foreground hover:bg-[#1A1A1A]")}
                    >
                      {p}
                    </button>
                  );
                });
              })()}

              <button
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                disabled={page === totalPages || totalPages === 0}
                className="h-8 w-8 flex items-center justify-center rounded-md bg-[#1A1A1A] text-muted-foreground hover:text-foreground transition-colors disabled:opacity-50 ml-1"
              >
                <ChevronRight className="w-4 h-4" />
              </button>
            </div>
          </div>
        </div>

        {/* ── Side Panel ── */}
        {selectedIncident && (
          <SidePanel 
            incident={selectedIncident} 
            monitorNameMap={monitorNameMap} 
            monitorUrlMap={monitorUrlMap}
            onClose={() => setSelectedIncidentId(null)}
            onAcknowledge={handleAcknowledge}
          />
        )}
      </div>
    </div>
  );
}
