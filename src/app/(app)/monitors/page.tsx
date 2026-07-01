"use client";

import { Breadcrumb, BreadcrumbItem, BreadcrumbList, BreadcrumbPage, BreadcrumbLink, BreadcrumbSeparator } from "@/components/ui/breadcrumb";
import { MonitorsTable } from "@/components/dashboard/monitors-table";
import { useMonitors } from "@/hooks/useApi";
import { MonitorModal } from "@/components/dashboard/monitor-modal";

export default function MonitorsPage() {
  const { monitors, isLoading } = useMonitors();
  
  const displayMonitors = monitors || [];

  return (
    <div className="flex flex-col h-full space-y-6 max-w-[1400px] mx-auto w-full pb-4">
      <div className="flex items-center justify-between shrink-0">
        <Breadcrumb>
          <BreadcrumbList>
            <BreadcrumbItem>
              <BreadcrumbLink href="/dashboard" className="text-muted-foreground">Home</BreadcrumbLink>
            </BreadcrumbItem>
            <BreadcrumbSeparator />
            <BreadcrumbItem>
              <BreadcrumbPage className="text-foreground">Monitors</BreadcrumbPage>
            </BreadcrumbItem>
          </BreadcrumbList>
        </Breadcrumb>
        <div className="flex items-center gap-3">
          <MonitorModal />
        </div>
      </div>

      <div className="flex flex-col flex-1 min-h-0 space-y-4">
        <div className="shrink-0">
          <h1 className="text-2xl font-bold tracking-tight">All Monitors</h1>
          <p className="text-muted-foreground text-sm mt-1">Manage and view status for all active endpoints.</p>
        </div>
        {isLoading ? (
          <div className="h-full border border-border rounded-xl bg-card animate-pulse" />
        ) : (
          <div className="flex-1 min-h-0">
            <MonitorsTable monitors={displayMonitors} />
          </div>
        )}
      </div>
    </div>
  );
}
