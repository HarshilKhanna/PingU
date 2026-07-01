"use client";

import { useState } from "react";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { ChevronDown, Plus, X, Loader2, Check } from "lucide-react";
import { useSWRConfig } from "swr";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";

const AVAILABLE_REGIONS = [
  { id: "us-east",    label: "US East (N. Virginia)" },
  { id: "us-west",    label: "US West (Oregon)" },
  { id: "eu-central", label: "EU (Frankfurt)" },
  { id: "ap-south",   label: "AP (Singapore)" },
];

export function MonitorModal() {
  const { mutate } = useSWRConfig();
  const [name, setName] = useState("");
  const [url, setUrl] = useState("");
  const [monitorType, setMonitorType] = useState("HTTP(s)");
  const [checkInterval, setCheckInterval] = useState("30 seconds");
  const [alertWhen, setAlertWhen] = useState("Monitor goes down");
  const [selectedRegions, setSelectedRegions] = useState<string[]>(["us-east", "eu-central"]);
  const [open, setOpen] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const toggleRegion = (id: string) => {
    setSelectedRegions(prev =>
      prev.includes(id) ? prev.filter(r => r !== id) : [...prev, id]
    );
  };

  const handleCreate = async () => {
    if (!name || !url) return;
    setIsSubmitting(true);
    try {
      await api.post("/monitors", {
        name,
        url,
        check_type: monitorType === "HTTP(s)" ? "http" : monitorType.toLowerCase(),
        interval_seconds: checkInterval.includes("30") ? 30 : checkInterval.includes("1") ? 60 : 300,
        regions: selectedRegions.length > 0 ? selectedRegions : ["us-east", "eu-central"]
      });
      await mutate("/monitors");
      setOpen(false);
      setName("");
      setUrl("");
      setSelectedRegions(["us-east", "eu-central"]);
    } catch (error) {
      console.error("Failed to create monitor:", error);
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger render={
        <Button className="rounded-full font-semibold shadow-sm text-primary-foreground bg-primary hover:bg-primary/90">
          <Plus className="w-4 h-4 mr-2" />
          Add Monitor
        </Button>
      } />
      <DialogContent className="sm:max-w-md bg-card border-border p-6 gap-6" showCloseButton={false}>
        <DialogHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
          <DialogTitle className="text-base font-semibold">Add New Monitor</DialogTitle>
          <Button variant="ghost" size="icon" className="w-6 h-6 rounded-md text-muted-foreground hover:text-foreground" onClick={() => setOpen(false)}>
            <X className="w-4 h-4" />
          </Button>
        </DialogHeader>

        <div className="space-y-4">
          <div className="space-y-2">
            <label className="text-xs font-semibold text-foreground">Monitor Name</label>
            <Input 
              placeholder="e.g. Production API" 
              className="bg-background border-border text-sm h-9" 
              value={name}
              onChange={(e) => setName(e.target.value)}
              disabled={isSubmitting}
            />
          </div>

          <div className="space-y-2">
            <label className="text-xs font-semibold text-foreground">Target URL</label>
            <Input 
              placeholder="https://" 
              className="bg-background border-border text-sm h-9" 
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              disabled={isSubmitting}
            />
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div className="space-y-2">
              <label className="text-xs font-semibold text-foreground">Monitor Type</label>
              <DropdownMenu>
                <DropdownMenuTrigger render={
                  <Button variant="outline" className="w-full justify-between bg-background border-border hover:bg-muted font-normal h-9 text-sm">
                    {monitorType}
                    <ChevronDown className="w-4 h-4 text-muted-foreground" />
                  </Button>
                } />
                <DropdownMenuContent className="w-[180px] bg-popover border-border">
                  <DropdownMenuItem onClick={() => setMonitorType("HTTP(s)")}>HTTP(s)</DropdownMenuItem>
                  <DropdownMenuItem onClick={() => setMonitorType("TCP Port")}>TCP Port</DropdownMenuItem>
                  <DropdownMenuItem onClick={() => setMonitorType("Ping")}>Ping</DropdownMenuItem>
                </DropdownMenuContent>
              </DropdownMenu>
            </div>
            <div className="space-y-2">
              <label className="text-xs font-semibold text-foreground">Check Interval</label>
              <DropdownMenu>
                <DropdownMenuTrigger render={
                  <Button variant="outline" className="w-full justify-between bg-background border-border hover:bg-muted font-normal h-9 text-sm">
                    {checkInterval}
                    <ChevronDown className="w-4 h-4 text-muted-foreground" />
                  </Button>
                } />
                <DropdownMenuContent className="w-[180px] bg-popover border-border">
                  <DropdownMenuItem onClick={() => setCheckInterval("30 seconds")}>30 seconds</DropdownMenuItem>
                  <DropdownMenuItem onClick={() => setCheckInterval("1 minute")}>1 minute</DropdownMenuItem>
                  <DropdownMenuItem onClick={() => setCheckInterval("5 minutes")}>5 minutes</DropdownMenuItem>
                </DropdownMenuContent>
              </DropdownMenu>
            </div>
          </div>

          <div className="space-y-2">
            <label className="text-xs font-semibold text-foreground">Regions</label>
            <DropdownMenu>
              <DropdownMenuTrigger render={
                <Button variant="outline" className="w-full justify-between bg-background border-border hover:bg-muted font-normal h-9 text-sm">
                  <span className={selectedRegions.length === 0 ? "text-muted-foreground" : "text-foreground"}>
                    {selectedRegions.length === 0 ? "Select regions" : `${selectedRegions.length} region${selectedRegions.length > 1 ? "s" : ""} selected`}
                  </span>
                  <ChevronDown className="w-4 h-4 text-muted-foreground" />
                </Button>
              } />
              <DropdownMenuContent className="w-[240px] bg-popover border-border">
                {AVAILABLE_REGIONS.map(region => (
                  <DropdownMenuItem
                    key={region.id}
                    onClick={() => toggleRegion(region.id)}
                    className="flex items-center gap-2 cursor-pointer"
                  >
                    <div className={cn("w-4 h-4 rounded border border-border flex items-center justify-center", selectedRegions.includes(region.id) && "bg-primary border-primary")}>
                      {selectedRegions.includes(region.id) && <Check className="w-3 h-3 text-primary-foreground" />}
                    </div>
                    {region.label}
                  </DropdownMenuItem>
                ))}
              </DropdownMenuContent>
            </DropdownMenu>
            <p className="text-[11px] text-muted-foreground">US East &amp; EU Central selected by default.</p>
          </div>

          <div className="space-y-2">
            <label className="text-xs font-semibold text-foreground">Alert When</label>
            <DropdownMenu>
              <DropdownMenuTrigger render={
                <Button variant="outline" className="w-full justify-between bg-background border-border hover:bg-muted font-normal h-9 text-sm">
                  {alertWhen}
                  <ChevronDown className="w-4 h-4 text-muted-foreground" />
                </Button>
              } />
              <DropdownMenuContent className="w-full bg-popover border-border">
                <DropdownMenuItem onClick={() => setAlertWhen("Monitor goes down")}>Monitor goes down</DropdownMenuItem>
                <DropdownMenuItem onClick={() => setAlertWhen("Latency > 500ms")}>Latency &gt; 500ms</DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </div>
        </div>

        <div className="flex justify-between items-center pt-2">
          <Button variant="ghost" className="text-sm font-semibold text-foreground hover:bg-muted rounded-full px-6" onClick={() => setOpen(false)} disabled={isSubmitting}>
            Cancel
          </Button>
          <Button 
            className="rounded-full px-6 font-semibold text-primary-foreground bg-primary hover:bg-primary/90" 
            onClick={handleCreate}
            disabled={!name || !url || isSubmitting}
          >
            {isSubmitting ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : null}
            Create Monitor
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
