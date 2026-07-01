"use client";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { motion } from "framer-motion";
import { cn } from "@/lib/utils";

interface StatCardProps {
  title: string;
  value: string | number;
  description?: React.ReactNode;
  descriptionColor?: "default" | "success" | "destructive";
  delay?: number;
  isLoading?: boolean;
}

export function StatCard({ title, value, description, descriptionColor = "default", delay = 0, isLoading = false }: StatCardProps) {
  if (isLoading) {
    return (
      <Card className="bg-card border-border h-full flex flex-col animate-pulse">
        <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-1 px-4 pt-4">
          <div className="h-4 bg-muted/40 rounded w-1/3"></div>
        </CardHeader>
        <CardContent className="px-4 pb-3 flex-1 flex flex-col justify-end">
          <div className="h-8 bg-muted/40 rounded w-1/2 mb-1"></div>
          {description && <div className="h-3 bg-muted/40 rounded w-2/3 mt-1"></div>}
        </CardContent>
      </Card>
    );
  }

  return (
    <motion.div
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4, delay, ease: "easeOut" }}
      className="h-full"
    >
      <Card className="bg-card border-border hover:border-border/80 transition-colors h-full flex flex-col">
        <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-1 px-4 pt-4">
          <CardTitle className="text-[10px] font-semibold tracking-wider uppercase text-muted-foreground">
            {title}
          </CardTitle>
        </CardHeader>
        <CardContent className="px-4 pb-3 flex-1 flex flex-col justify-end">
          <div className="text-3xl font-semibold tracking-tight text-foreground">{value}</div>
          {description && (
            <p className={cn(
              "text-xs mt-1 font-medium",
              descriptionColor === "success" && "text-success",
              descriptionColor === "destructive" && "text-destructive",
              descriptionColor === "default" && "text-muted-foreground"
            )}>
              {description}
            </p>
          )}
        </CardContent>
      </Card>
    </motion.div>
  );
}
