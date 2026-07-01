"use client";

import { Button } from "@/components/ui/button";
import { ChevronDown, RefreshCcw, Bell, User, LogOut, Settings } from "lucide-react";
import { useSWRConfig } from "swr";
import { auth } from "@/lib/auth";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuGroup,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { useState } from "react";
import { useRouter } from "next/navigation";

export function TopbarActions() {
  const router = useRouter();
  const { mutate } = useSWRConfig();
  const [timeRange, setTimeRange] = useState("Last 24 hours");
  const [isRefreshing, setIsRefreshing] = useState(false);

  const handleRefresh = async () => {
    setIsRefreshing(true);
    // Revalidate all SWR queries
    await mutate(() => true, undefined, { revalidate: true });
    setTimeout(() => setIsRefreshing(false), 500);
  };

  const handleLogout = () => {
    auth.logout();
  };

  return (
    <div className="flex items-center gap-4">
      <div className="hidden sm:flex items-center gap-2">
        <DropdownMenu>
          <DropdownMenuTrigger 
            render={
              <Button variant="outline" size="sm" className="h-8 text-xs font-normal border-border bg-background">
                {timeRange}
                <ChevronDown className="w-3 h-3 ml-2" />
              </Button>
            }
          />
          <DropdownMenuContent align="end">
            <DropdownMenuItem onClick={() => setTimeRange("Last 1 hour")}>Last 1 hour</DropdownMenuItem>
            <DropdownMenuItem onClick={() => setTimeRange("Last 24 hours")}>Last 24 hours</DropdownMenuItem>
            <DropdownMenuItem onClick={() => setTimeRange("Last 7 days")}>Last 7 days</DropdownMenuItem>
            <DropdownMenuItem onClick={() => setTimeRange("Last 30 days")}>Last 30 days</DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>

        <Button 
          variant="ghost" 
          size="icon" 
          className={`h-8 w-8 ${isRefreshing ? "animate-spin-once" : ""}`}
          onClick={handleRefresh}
          title="Refresh dashboard"
        >
          <RefreshCcw className="w-4 h-4 text-muted-foreground" />
        </Button>

        <DropdownMenu>
          <DropdownMenuTrigger 
            render={
              <Button variant="ghost" size="icon" className="h-8 w-8 relative">
                <Bell className="w-4 h-4 text-muted-foreground" />
                <span className="absolute top-2 right-2 w-1.5 h-1.5 bg-destructive rounded-full"></span>
              </Button>
            }
          />
          <DropdownMenuContent align="end" className="w-64">
            <DropdownMenuGroup>
              <DropdownMenuLabel>Notifications</DropdownMenuLabel>
            </DropdownMenuGroup>
            <DropdownMenuSeparator />
            <div className="p-4 text-sm text-center text-muted-foreground">
              No new notifications
            </div>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>

      <DropdownMenu>
        <DropdownMenuTrigger 
          render={
            <button className="w-8 h-8 rounded-full bg-secondary flex items-center justify-center border border-border hover:bg-secondary/80 transition-colors focus:outline-none focus:ring-2 focus:ring-primary focus:ring-offset-2 focus:ring-offset-background">
              <User className="w-4 h-4 text-muted-foreground" />
            </button>
          }
        />
        <DropdownMenuContent align="end" className="w-56">
          <DropdownMenuGroup>
            <DropdownMenuLabel>My Account</DropdownMenuLabel>
          </DropdownMenuGroup>
          <DropdownMenuSeparator />
          <DropdownMenuItem onClick={() => router.push("/settings/profile")}>
            <User className="mr-2 h-4 w-4" />
            <span>Profile</span>
          </DropdownMenuItem>
          <DropdownMenuItem onClick={() => router.push("/settings")}>
            <Settings className="mr-2 h-4 w-4" />
            <span>Settings</span>
          </DropdownMenuItem>
          <DropdownMenuSeparator />
          <DropdownMenuItem onClick={handleLogout} className="text-destructive focus:text-destructive">
            <LogOut className="mr-2 h-4 w-4" />
            <span>Sign out</span>
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    </div>
  );
}
