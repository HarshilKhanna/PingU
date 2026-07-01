"use client";

import { Breadcrumb, BreadcrumbItem, BreadcrumbList, BreadcrumbPage, BreadcrumbLink, BreadcrumbSeparator } from "@/components/ui/breadcrumb";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useCurrentUser } from "@/hooks/useApi";
import { Skeleton } from "@/components/ui/skeleton";
import { useState, useEffect } from "react";
import { api } from "@/lib/api";

export default function ProfileSettingsPage() {
  const { user, isLoading, mutate } = useCurrentUser();
  const [name, setName] = useState("");
  const [isSaving, setIsSaving] = useState(false);

  useEffect(() => {
    if (user?.tenant_name) {
      setName(user.tenant_name);
    }
  }, [user]);

  const handleSave = async () => {
    try {
      setIsSaving(true);
      await api.put("/auth/me", { tenant_name: name });
      await mutate();
    } catch (err) {
      console.error("Failed to update profile", err);
    } finally {
      setIsSaving(false);
    }
  };
  return (
    <div className="space-y-6 max-w-[1000px] mx-auto w-full pb-10">
      <div className="flex items-center justify-between">
        <Breadcrumb>
          <BreadcrumbList>
            <BreadcrumbItem>
              <BreadcrumbLink href="/dashboard" className="text-muted-foreground">Home</BreadcrumbLink>
            </BreadcrumbItem>
            <BreadcrumbSeparator />
            <BreadcrumbItem>
              <BreadcrumbPage className="text-foreground">Profile</BreadcrumbPage>
            </BreadcrumbItem>
          </BreadcrumbList>
        </Breadcrumb>
      </div>

      <div>
        <h1 className="text-2xl font-bold tracking-tight">Profile Settings</h1>
        <p className="text-muted-foreground text-sm mt-1">Manage your account information and preferences.</p>
      </div>

      <Card className="bg-card border-border">
        <CardHeader>
          <CardTitle className="text-base font-semibold">Personal Information</CardTitle>
          <CardDescription>Update your personal details here.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-6">
          <div className="space-y-4 max-w-md">
            <div className="space-y-2">
              <label className="text-xs font-semibold text-foreground">Full Name</label>
              {isLoading ? (
                <Skeleton className="h-10 w-full" />
              ) : (
                <Input 
                  value={name} 
                  onChange={(e) => setName(e.target.value)} 
                  className="bg-background border-border" 
                />
              )}
            </div>
            <div className="space-y-2">
              <label className="text-xs font-semibold text-foreground">Email Address</label>
              {isLoading ? (
                <Skeleton className="h-10 w-full" />
              ) : (
                <Input defaultValue={user?.email || ""} className="bg-background border-border" disabled />
              )}
            </div>
            <div className="space-y-2">
              <label className="text-xs font-semibold text-foreground">Timezone</label>
              <Input defaultValue="UTC (Automatic)" className="bg-background border-border" disabled />
            </div>
          </div>
          
          <div className="pt-4 border-t border-border flex justify-end">
            <Button 
              onClick={handleSave} 
              disabled={isSaving || !name.trim() || name === user?.tenant_name}
              className="rounded-full px-6 font-semibold bg-primary text-primary-foreground hover:bg-primary/90"
            >
              {isSaving ? "Saving..." : "Save Changes"}
            </Button>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
