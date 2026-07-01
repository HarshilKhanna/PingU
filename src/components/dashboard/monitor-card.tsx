"use client";

import { Card, CardContent } from "@/components/ui/card";
import { motion } from "framer-motion";
import { LineChart, Line, ResponsiveContainer, YAxis } from "recharts";
import Link from "next/link";
import { Badge } from "@/components/ui/badge";

export interface Monitor {
  id: string;
  name: string;
  url: string;
  status: string;
  uptime24h: number;
  latencyHistory: { timestamp: string; latency: number }[];
}

interface MonitorCardProps {
  monitor: Monitor;
  delay?: number;
}

export function MonitorCard({ monitor, delay = 0 }: MonitorCardProps) {
  const isUp = monitor.status === "up";
  const isDown = monitor.status === "down";
  
  const statusColor = isUp ? "bg-success text-success-foreground" : isDown ? "bg-destructive text-destructive-foreground" : "bg-muted text-muted-foreground";
  const statusDot = isUp ? "bg-success" : isDown ? "bg-destructive" : "bg-muted-foreground";
  const sparklineColor = isUp ? "oklch(0.65 0.2 145)" : isDown ? "oklch(0.60 0.20 25)" : "oklch(0.708 0 0)";

  return (
    <motion.div
      initial={{ opacity: 0, scale: 0.95 }}
      animate={{ opacity: 1, scale: 1 }}
      transition={{ duration: 0.3, delay, ease: "easeOut" }}
      whileHover={{ scale: 1.02 }}
      className="h-full"
    >
      <Link href={`/monitors/${monitor.id}`}>
        <Card className="h-full bg-card border-border hover:border-border/80 transition-all cursor-pointer overflow-hidden group">
          <CardContent className="p-5 flex flex-col justify-between h-full space-y-4">
            <div className="flex justify-between items-start">
              <div>
                <h3 className="font-semibold text-foreground group-hover:underline underline-offset-4">{monitor.name}</h3>
                <p className="text-xs text-muted-foreground">{monitor.url}</p>
              </div>
              <Badge variant="outline" className={`${statusColor} border-none shadow-none font-medium capitalize flex items-center gap-1.5`}>
                <span className={`w-1.5 h-1.5 rounded-full ${isUp || isDown ? 'animate-pulse' : ''} ${statusDot}`} />
                {monitor.status}
              </Badge>
            </div>
            
            <div className="flex items-end justify-between mt-4">
              <div className="space-y-1">
                <p className="text-2xl font-bold tracking-tight">{monitor.uptime24h}%</p>
                <p className="text-xs text-muted-foreground">24h Uptime</p>
              </div>
              
              <div className="h-12 w-24">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={monitor.latencyHistory.slice(-12)}>
                    <YAxis domain={['dataMin - 10', 'dataMax + 10']} hide />
                    <Line 
                      type="monotone" 
                      dataKey="latency" 
                      stroke={sparklineColor} 
                      strokeWidth={2} 
                      dot={false}
                      isAnimationActive={true}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
          </CardContent>
        </Card>
      </Link>
    </motion.div>
  );
}
