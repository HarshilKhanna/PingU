"use client";
import { useDashboardSummary, useMonitors, useIncidents, useAnalytics } from "@/hooks/useApi";
import { StatCard } from "@/components/dashboard/stat-card";
import { MonitorsTable } from "@/components/dashboard/monitors-table";
import { ChecksChart } from "@/components/dashboard/checks-chart";
import { TopRegions } from "@/components/dashboard/top-regions";
import { MonitorModal } from "@/components/dashboard/monitor-modal";
import { Breadcrumb, BreadcrumbItem, BreadcrumbList, BreadcrumbPage } from "@/components/ui/breadcrumb";

export default function DashboardPage() {
  const { summary, isLoading: isLoadingSummary } = useDashboardSummary();
  const { monitors, isLoading: isLoadingMonitors } = useMonitors();
  const { incidents, isLoading: isLoadingIncidents } = useIncidents();
  const { analytics } = useAnalytics("24h");

  const displaySummary = summary || {
    overall_uptime_24h: 0,
    total_monitors_seen: 0,
  };

  const displayMonitors = monitors || [];
  
  const activeIncidentsCount = (incidents || []).filter((i: any) => i.status === "open").length;
  
  const regionsSet = new Set<string>();
  displayMonitors.forEach((m: any) => {
    (m.regions || []).forEach((r: string) => regionsSet.add(r));
  });
  const regionsCount = regionsSet.size;

  return (
    <div className="flex flex-col h-full space-y-3 max-w-[1400px] mx-auto w-full pb-1">
      <div className="flex items-center justify-between shrink-0">
        <Breadcrumb>
          <BreadcrumbList>
            <BreadcrumbItem>
              <BreadcrumbPage className="text-muted-foreground">Home &gt; <span className="text-foreground">Dashboard</span></BreadcrumbPage>
            </BreadcrumbItem>
          </BreadcrumbList>
        </Breadcrumb>
      </div>

      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4 shrink-0">
        <StatCard 
          title="Overall Uptime (24h)" 
          value={`${displaySummary.overall_uptime_24h}%`} 
          description={displaySummary.overall_uptime_24h >= 99 ? "Optimal performance" : displaySummary.overall_uptime_24h >= 90 ? "Acceptable performance" : "Needs attention"}
          descriptionColor={displaySummary.overall_uptime_24h >= 99 ? "success" : displaySummary.overall_uptime_24h >= 90 ? "muted" : "destructive"}
          delay={0.1}
          isLoading={isLoadingSummary}
        />
        <StatCard 
          title="Monitors" 
          value={displayMonitors.length} 
          description="Active"
          delay={0.2}
          isLoading={isLoadingMonitors}
        />
        <StatCard 
          title="Incidents" 
          value={activeIncidentsCount} 
          description="Currently open"
          descriptionColor="destructive"
          delay={0.3}
          isLoading={isLoadingIncidents}
        />
        <StatCard 
          title="Regions" 
          value={regionsCount} 
          description="Monitoring active"
          delay={0.4}
          isLoading={isLoadingMonitors}
        />
      </div>

      <div className="grid gap-4 lg:grid-cols-3 flex-1 min-h-0 pb-4">
        <div className="lg:col-span-2 min-h-0 flex flex-col h-full">
          {isLoadingMonitors ? (
            <div className="h-full w-full border border-border rounded-xl bg-card animate-pulse" />
          ) : (
            <MonitorsTable monitors={displayMonitors} />
          )}
        </div>
        <div className="lg:col-span-1 flex flex-col gap-4 min-h-0">
          <ChecksChart data={analytics?.checks_chart || []} />
          <TopRegions regions={analytics?.top_regions_latency || []} />
        </div>
      </div>
    </div>
  );
}
